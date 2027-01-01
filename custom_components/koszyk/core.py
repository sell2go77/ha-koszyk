"""Operations on the shopping list state. Pure functions without Home Assistant dependencies.

Every change can take an `UndoRecorder`, which remembers the "before" state of the touched items
and products and the created trips. `apply_undo` restores that state ("Undo" in the toast).
"""

from __future__ import annotations

import copy
import difflib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

from . import messages
from .categorizer import Categorizer, find_product
from .const import (
    CATEGORY_FALLBACK,
    NAME_MAX_LEN,
    NOTE_MAX_LEN,
    PRICE_HISTORY_MAX,
    QTY_MAX,
    RECEIPT_TRIP_MAX_DAYS,
    RECEIPTS_META_RETENTION_DAYS,
    RENAME_ALIAS_SIMILARITY,
    STATUS_BOUGHT,
    STATUS_TODO,
    STORE_MAX_LEN,
    TRIPS_RETENTION_DAYS,
    UNITS,
)
from .models import Item, Product, State, new_id
from .names import translations
from .normalize import norm_name


class KoszykError(Exception):
    """Operation error shown to the user: a key from messages.py and its parameters."""

    def __init__(self, key: str, **params: Any) -> None:
        super().__init__(messages.text(key, "pl", **params))
        self.key = key
        self.params = params

    def text(self, lang: str) -> str:
        return messages.text(self.key, lang, **self.params)


class ParsedLike(Protocol):
    """Minimal interface of an item from the parser."""

    name: str
    qty: float | int | None
    unit: str | None
    note: str | None
    unit_implicit: bool


# ---------------------------------------------------------------- helpers


def iso(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def days_since(value: str | None, now: datetime) -> int | None:
    dt = parse_dt(value)
    if dt is None:
        return None
    if dt.tzinfo is None and now.tzinfo is not None:
        dt = dt.replace(tzinfo=now.tzinfo)
    return max(0, (now.date() - dt.astimezone(now.tzinfo).date()).days)


def _num(value: float) -> float | int:
    """Cleans up a quantity; the limit protects totals from infinity, which cannot be saved in the file."""
    value = round(min(float(value), QTY_MAX), 3)
    return int(value) if value.is_integer() else value


def get_item(state: State, item_id: str) -> Item | None:
    return next((i for i in state["items"] if i["id"] == item_id), None)


def get_product(state: State, product_id: str | None) -> Product | None:
    if not product_id:
        return None
    return next((p for p in state["products"] if p["id"] == product_id), None)


def category_ids(state: State) -> set[str]:
    return {c["id"] for c in state["categories"]}


def clean_name(value: str) -> str:
    return " ".join(str(value).split())[:NAME_MAX_LEN]


def clean_note(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(str(value).split())[:NOTE_MAX_LEN]
    return value or None


def clean_unit(value: str | None) -> str | None:
    return value if value in UNITS else None


# ---------------------------------------------------------------- undo


class UndoRecorder:
    """Remembers the "before" state of the touched objects (None = object created in this operation)."""

    def __init__(self) -> None:
        self.items: dict[str, Item | None] = {}
        self.products: dict[str, Product | None] = {}
        self.products_after: dict[str, Product] | None = None  # state right after the operation (`seal`)
        self.trips_created: list[str] = []
        self.stores_created: list[str] = []
        self.stock_set: set[str] = set()  # products whose stock was changed by hand in the operation itself
        self.stock_added: dict[str, float] = {}  # how much the finished shopping added to the stock

    def item(self, state: State, item_id: str) -> None:
        if item_id not in self.items:
            found = get_item(state, item_id)
            self.items[item_id] = copy.deepcopy(found) if found else None

    def new_item(self, item_id: str) -> None:
        self.items.setdefault(item_id, None)

    def product(self, state: State, product_id: str) -> None:
        if product_id not in self.products:
            found = get_product(state, product_id)
            self.products[product_id] = copy.deepcopy(found) if found else None

    def new_product(self, product_id: str) -> None:
        self.products.setdefault(product_id, None)

    def seal(self, state: State) -> None:
        """After the operation: remembers its result, so that undo does not overwrite later changes made by others."""
        self.products_after = {p["id"]: copy.deepcopy(p) for p in state["products"] if p["id"] in self.products}

    @property
    def empty(self) -> bool:
        return not (self.items or self.products or self.trips_created)


# Fields that depend on each other are undone together or not at all.
_PRODUCT_GROUPS = (
    ("name", "name_norm", "aliases"),
    ("category_id", "category_source", "category_locked"),
    ("prices", "last_price"),
    ("default_unit",),
    ("receipt_aliases",),
    ("stats",),
)


def _same(a: Product, b: Product, keys: Iterable[str]) -> bool:
    return all(a.get(k) == b.get(k) for k in keys)


def _undo_product(before: Product, after: Product, current: Product) -> Product:
    """State from before the operation, but with the fields that someone changed after it."""
    restored = copy.deepcopy(before)
    for keys in _PRODUCT_GROUPS:
        if _same(before, after, keys) or not _same(after, current, keys):
            for key in keys:
                if key in current:
                    restored[key] = copy.deepcopy(current[key])
                else:
                    restored.pop(key, None)
    return restored


def _undo_stock(rec: UndoRecorder, before: Product, current: Product) -> None:
    """Undoing another operation must not remove later stock changes (e.g. −1 made by another person)."""
    pid = before["id"]
    if pid in rec.stock_set:
        return
    old, now = before.pop("stock", None), current.get("stock")
    if not now:
        return
    stock = dict(now)
    if old and pid in rec.stock_added and stock["unit"] == old["unit"]:
        stock["qty"] = _num(max(0, stock["qty"] - rec.stock_added[pid]))
        if "check" not in old:
            stock.pop("check", None)
    before["stock"] = stock


def apply_undo(state: State, rec: UndoRecorder) -> list[str]:
    """Restores the state from before the operation. Returns the ids of restored/removed items."""
    touched: list[str] = []
    for item_id, before in rec.items.items():
        idx = next((n for n, i in enumerate(state["items"]) if i["id"] == item_id), None)
        if before is None:
            if idx is not None:
                del state["items"][idx]
        elif idx is not None:
            state["items"][idx] = copy.deepcopy(before)
        else:
            state["items"].append(copy.deepcopy(before))
        touched.append(item_id)
    referenced = {i.get("product_id") for i in state["items"]}
    for product_id, before in rec.products.items():
        idx = next((n for n, p in enumerate(state["products"]) if p["id"] == product_id), None)
        after = rec.products_after.get(product_id) if rec.products_after is not None else None
        if before is None:
            # product created in the undone operation: remove it if nothing uses it (typos do not stay in the catalog)
            # and nobody changed it later (a category from AI alone does not count)
            untouched = idx is None or after is None or _same(
                after, state["products"][idx], ("name", "category_locked", "last_price", "default_unit", "stock")
            )
            if idx is not None and product_id not in referenced and untouched:
                if not state["products"][idx].get("stats", {}).get("times_bought"):
                    del state["products"][idx]
        elif idx is not None:
            current = state["products"][idx]
            restored = _undo_product(before, after or current, current)
            _undo_stock(rec, restored, current)
            state["products"][idx] = restored
        elif after is None:  # it was removed by the undone operation, not by someone else after it
            state["products"].append(copy.deepcopy(before))
    if rec.trips_created:
        state["trips"] = [t for t in state["trips"] if t["id"] not in rec.trips_created]
    if rec.stores_created:
        state["stores"] = [s for s in state["stores"] if s not in rec.stores_created]
    return touched


# ---------------------------------------------------------------- adding


@dataclass
class AddOutcome:
    status: str  # added | merged | exists | in_cart
    item: Item


@dataclass
class AddResult:
    outcomes: list[AddOutcome] = field(default_factory=list)
    rec: UndoRecorder = field(default_factory=UndoRecorder)

    @property
    def items(self) -> list[Item]:
        return [o.item for o in self.outcomes]

    @property
    def ai_pending_ids(self) -> list[str]:
        return [o.item["id"] for o in self.outcomes if o.status == "added" and o.item.get("ai_pending")]


def _find_open(state: State, product: Product | None, norm: str, status: str) -> Item | None:
    for item in state["items"]:
        if item["status"] != status:
            continue
        if (product and item.get("product_id") == product["id"]) or norm_name(item["name"]) == norm:
            return item
    return None


def find_todo(state: State, name: str) -> str | None:
    """Id of an item to buy with this name (also in English); for the mark_bought service."""
    norm = norm_name(name)
    exact = next((i for i in state["items"] if i["status"] == STATUS_TODO and norm_name(i["name"]) == norm), None)
    item = exact or _find_open(state, find_product(state["products"], name), norm, STATUS_TODO)
    return item["id"] if item else None


def _create_product(state: State, name: str, category_id: str, source: str, unit: str | None) -> Product:
    product: Product = {
        "id": new_id("p"),
        "name": name,
        "name_norm": norm_name(name),
        "aliases": [],
        "receipt_aliases": [],
        "category_id": category_id,
        "category_source": "keywords" if source == "catalog" else source,
        "category_locked": source == "user",
        "default_unit": unit,
        "stats": {"times_bought": 0, "last_bought_at": None, "avg_interval_days": None},
        "prices": [],
        "last_price": None,
    }
    state["products"].append(product)
    return product


def add_items(
    state: State,
    parsed: Sequence[ParsedLike],
    categorizer: Categorizer,
    *,
    added_by: str | None,
    now: datetime,
    force: bool = False,
    categories: Sequence[tuple[str, str] | None] | None = None,
    from_catalog: bool = False,
    ai_enabled: bool = False,
    rec: UndoRecorder | None = None,
) -> AddResult:
    """Adds items with duplicate rules, a category and a price from the history.

    `categories[k]` = (category_id, source) set by the user/AI (e.g. from the import preview);
    source "user" teaches the catalog.
    """
    result = AddResult(rec=rec or UndoRecorder())
    rec = result.rec
    valid = category_ids(state)
    base_key = int(now.timestamp() * 1000)
    for k, p in enumerate(parsed):
        name = clean_name(p.name)
        if not name:
            continue
        norm = norm_name(name)
        product = find_product(state["products"], name)
        if product and norm not in {norm_name(n) for n in (product["name"], *(product.get("aliases") or []))}:
            name = product["name"]  # recognised by translation ("milk"): the list keeps the name from the catalog
            norm = norm_name(name)

        existing = _find_open(state, product, norm, STATUS_TODO)
        if existing is not None:
            if existing.get("auto_stock"):  # someone asks for it: the entry no longer depends on the stock level
                rec.item(state, existing["id"])
                del existing["auto_stock"]
            same_unit = (p.unit or "szt") == (existing.get("unit") or "szt")
            if p.qty is not None and existing.get("qty") is not None and same_unit:
                rec.item(state, existing["id"])
                existing["qty"] = _num(existing["qty"] + p.qty)
                existing["unit"] = existing.get("unit") or p.unit
                result.outcomes.append(AddOutcome("merged", existing))
            else:
                result.outcomes.append(AddOutcome("exists", existing))
            continue
        in_cart = _find_open(state, product, norm, STATUS_BOUGHT)
        if in_cart is not None and not force:
            result.outcomes.append(AddOutcome("in_cart", in_cart))
            continue

        forced = categories[k] if categories and k < len(categories) else None
        ai_pending = False
        if forced and forced[0] in valid:
            category_id, source = forced
        else:
            res = categorizer.categorize(name, state["products"])
            if res:
                category_id, source = res.category_id, res.source
            else:
                category_id, source, ai_pending = CATEGORY_FALLBACK, "default", ai_enabled

        explicit_unit = clean_unit(p.unit) if not p.unit_implicit else None
        if product is None:
            product = _create_product(state, name, category_id, source, explicit_unit)
            rec.new_product(product["id"])
        else:
            rec.product(state, product["id"])
            if source == "user":
                product.update(category_id=category_id, category_source="user", category_locked=True)
            elif product.get("category_source") == "default" and source in ("keywords", "ai"):
                product.update(category_id=category_id, category_source=source)
            if explicit_unit:
                product["default_unit"] = explicit_unit

        unit = clean_unit(p.unit)
        if from_catalog and p.unit_implicit and product.get("default_unit"):
            unit = product["default_unit"]  # chosen from the suggestions without a unit: use the default unit of the product
        last_price = product.get("last_price")
        item: Item = {
            "id": new_id("i"),
            "product_id": product["id"],
            "name": name,
            "qty": _num(p.qty) if p.qty is not None else None,
            "unit": unit if p.qty is not None else None,
            "note": clean_note(p.note),
            "category_id": category_id,
            "category_source": source,
            "status": STATUS_TODO,
            "price_unit": last_price,
            "price_source": "history" if last_price is not None else None,
            "added_at": iso(now),
            "added_by": added_by,
            "bought_at": None,
            "bought_by": None,
            "ai_pending": ai_pending,
            "sort_key": base_key + k,
        }
        state["items"].append(item)
        rec.new_item(item["id"])
        result.outcomes.append(AddOutcome("added", item))
    return result


# ---------------------------------------------------------------- status, editing, removing


def set_status(
    state: State, item_id: str, bought: bool, *, by: str | None, now: datetime, rec: UndoRecorder | None = None
) -> Item | None:
    item = get_item(state, item_id)
    if item is None:
        return None
    if rec:
        rec.item(state, item_id)
    if bought:
        item.update(status=STATUS_BOUGHT, bought_at=iso(now), bought_by=by)
    else:
        item.update(status=STATUS_TODO, bought_at=None, bought_by=None)
    return item


def toggle(
    state: State, item_id: str, *, by: str | None, now: datetime, rec: UndoRecorder | None = None
) -> Item | None:
    item = get_item(state, item_id)
    if item is None:
        return None
    return set_status(state, item_id, item["status"] != STATUS_BOUGHT, by=by, now=now, rec=rec)


def _learn_category(state: State, item: Item, category_id: str, rec: UndoRecorder | None) -> None:
    item.update(category_id=category_id, category_source="user", ai_pending=False)
    product = get_product(state, item.get("product_id"))
    if product:
        if rec:
            rec.product(state, product["id"])
        product.update(category_id=category_id, category_source="user", category_locked=True)


def _rename(state: State, item: Item, new_name: str, rec: UndoRecorder | None, *, can_edit_products: bool) -> None:
    """Links the item to the catalog again; a corrected typo becomes an alias."""
    old_name = item["name"]
    item["name"] = new_name
    if norm_name(old_name) == norm_name(new_name):
        return
    target = find_product(state["products"], new_name)
    old_product = get_product(state, item.get("product_id"))
    if target:
        item["product_id"] = target["id"]
        if item.get("category_source") != "user":
            item.update(category_id=target["category_id"], category_source="catalog")
        return
    ratio = difflib.SequenceMatcher(None, norm_name(old_name), norm_name(new_name)).ratio()
    # Changing an item on the list corrects a typo in a new product. A product in use can be renamed only by a permitted person,
    # and a product tracked in stock by nobody here: the stock of "mleko 2" must not move to "mleko 3".
    fresh = old_product and not (old_product.get("stats", {}).get("times_bought") or old_product.get("prices"))
    renamable = old_product and not old_product.get("stock") and (fresh or can_edit_products)
    if renamable and ratio >= RENAME_ALIAS_SIMILARITY:
        if rec:
            rec.product(state, old_product["id"])
        aliases = old_product.setdefault("aliases", [])
        if old_product["name"] not in aliases:
            aliases.append(old_product["name"])
        old_product.update(name=new_name, name_norm=norm_name(new_name))
        return
    source = item.get("category_source") or "default"
    product = _create_product(state, new_name, item["category_id"], source, item.get("unit"))
    if rec:
        rec.new_product(product["id"])
    item["product_id"] = product["id"]


def update_item(
    state: State, item_id: str, changes: dict[str, Any], *, now: datetime, rec: UndoRecorder | None = None,
    can_edit_products: bool = False,
) -> Item | None:
    """Edits an item. Keys: name, qty, unit, note, category_id, price_unit."""
    item = get_item(state, item_id)
    if item is None:
        return None
    if rec:
        rec.item(state, item_id)
    item.pop("auto_stock", None)  # changed by hand: the stock no longer touches it
    if "name" in changes:
        new_name = clean_name(changes["name"])
        if new_name:
            _rename(state, item, new_name, rec, can_edit_products=can_edit_products)
    if "qty" in changes:
        qty = changes["qty"]
        item["qty"] = _num(qty) if qty not in (None, "") and float(qty) > 0 else None
    if "unit" in changes:
        item["unit"] = clean_unit(changes["unit"])
    if item.get("qty") is None:
        item["unit"] = None
    if "note" in changes:
        item["note"] = clean_note(changes["note"])
    if "category_id" in changes and changes["category_id"] in category_ids(state):
        if changes["category_id"] != item["category_id"] or item.get("category_source") != "user":
            _learn_category(state, item, changes["category_id"], rec)
    if "price_unit" in changes:
        price = changes["price_unit"]
        if price in (None, ""):
            item.update(price_unit=None, price_source=None)
        else:
            item.update(price_unit=round(float(price), 2), price_source="manual")
    return item


def delete_item(state: State, item_id: str, rec: UndoRecorder | None = None) -> bool:
    item = get_item(state, item_id)
    if item is None:
        return False
    if rec:
        rec.item(state, item_id)
    state["items"].remove(item)
    return True


# ---------------------------------------------------------------- finishing shopping


def _add_price(product: Product, entry: dict[str, Any]) -> None:
    prices = product.setdefault("prices", [])
    prices.append(entry)
    del prices[:-PRICE_HISTORY_MAX]
    product["last_price"] = entry["price_unit"]


def item_value(item: Item) -> float | None:
    """Value of an item or None. Prices are per piece, kg or litre, so g, dag and ml cannot be multiplied by them."""
    price = item.get("price_unit")
    if price is None or price <= 0 or item.get("unit") in ("g", "dag", "ml"):
        return None
    return float(price) * float(item.get("qty") or 1)


def receipt_distance(receipt: dict[str, Any], finished_at: str | None) -> int | None:
    """Number of days between the receipt and the trip; None = no date."""
    day, trip_day = parse_dt((receipt.get("date") or "")[:10]), parse_dt((finished_at or "")[:10])
    return abs((day - trip_day).days) if day and trip_day else None


def receipt_fits(receipt: dict[str, Any], finished_at: str | None) -> bool:
    days = receipt_distance(receipt, finished_at)
    return days is not None and days <= RECEIPT_TRIP_MAX_DAYS


def _pending_receipt(state: State, now: datetime) -> dict[str, Any] | None:
    linked = {t.get("receipt_id") for t in state["trips"]}
    confirmed = [
        r for r in state["receipts"]
        if r.get("status") == "confirmed" and r["id"] not in linked and receipt_fits(r, iso(now))
    ]
    return confirmed[-1] if confirmed else None


def finish_shopping(
    state: State, *, store: str | None, now: datetime, rec: UndoRecorder | None = None
) -> dict[str, Any] | None:
    """Saves the trip to the history, updates the catalog and removes bought items from the list."""
    bought = [i for i in state["items"] if i["status"] == STATUS_BOUGHT]
    if not bought:
        return None
    rec = rec or UndoRecorder()
    store = (" ".join((store or "").split())[:STORE_MAX_LEN]) or None
    prefix = f"t_{now:%Y%m%d}_"
    trip_id = prefix + str(1 + sum(1 for t in state["trips"] if t["id"].startswith(prefix)))
    lines = []
    total = 0.0
    for item in bought:
        product = get_product(state, item.get("product_id")) or find_product(state["products"], item["name"])
        if product is None:
            product = _create_product(state, item["name"], item["category_id"], item.get("category_source") or "default", item.get("unit"))
            rec.new_product(product["id"])
        else:
            rec.product(state, product["id"])
        stats = product.setdefault("stats", {"times_bought": 0, "last_bought_at": None, "avg_interval_days": None})
        last = parse_dt(stats.get("last_bought_at"))
        times = int(stats.get("times_bought") or 0)
        if last is not None:
            interval = max(0.0, (now - last).total_seconds() / 86400)
            prev_avg = stats.get("avg_interval_days")
            stats["avg_interval_days"] = round(
                interval if prev_avg is None or times < 2 else (prev_avg * (times - 1) + interval) / times, 2
            )
        stats["times_bought"] = times + 1
        stats["last_bought_at"] = iso(now)
        if item.get("unit"):
            product["default_unit"] = item["unit"]
        if item.get("price_unit") is not None and item.get("price_source") == "manual":
            _add_price(product, {
                "date": now.date().isoformat(), "price_unit": item["price_unit"], "unit": item.get("unit"),
                "store": store, "source": "manual", "receipt_id": None,
            })
        value = item_value(item)
        if value is not None:
            total += value
        lines.append({
            "product_id": product["id"], "name": item["name"], "qty": item.get("qty"),
            "unit": item.get("unit"), "price_unit": item.get("price_unit"),
        })
        rec.item(state, item["id"])
    trip: dict[str, Any] = {
        "id": trip_id, "finished_at": iso(now), "store": store, "lines": lines,
        "total_estimated": round(total, 2), "total_receipt": None, "receipt_id": None,
    }
    receipt = _pending_receipt(state, now)
    if receipt:
        trip.update(receipt_id=receipt["id"], total_receipt=receipt.get("total"))
    bought_ids = {i["id"] for i in bought}
    state["items"] = [i for i in state["items"] if i["id"] not in bought_ids]
    state["trips"].append(trip)
    rec.trips_created.append(trip_id)
    if store and store not in state["stores"]:
        state["stores"].append(store)
        rec.stores_created.append(store)
    prune_history(state, now)
    return trip


def prune_history(state: State, now: datetime) -> None:
    """Retention: trips and receipt metadata older than 365 days."""
    trip_limit = now - timedelta(days=TRIPS_RETENTION_DAYS)
    state["trips"] = [t for t in state["trips"] if (parse_dt(t.get("finished_at")) or now) >= trip_limit]
    rec_limit = (now - timedelta(days=RECEIPTS_META_RETENTION_DAYS)).date().isoformat()
    state["receipts"] = [r for r in state["receipts"] if (r.get("date") or r.get("created_at", "9999"))[:10] >= rec_limit]


# ---------------------------------------------------------------- categories


def recategorize(state: State, categorizer: Categorizer, *, include_ai: bool = True) -> int:
    """Recalculates products and items with source keywords/default(/ai); never `user`."""
    sources = {"keywords", "default"} | ({"ai"} if include_ai else set())
    changed = 0
    for product in state["products"]:
        if product.get("category_locked") or product.get("category_source") not in sources:
            continue
        res = categorizer.keyword_only(product["name"])
        if res is None:
            if product["category_source"] == "ai":
                continue  # no better local answer: keep the AI result
            new = (CATEGORY_FALLBACK, "default")
        else:
            new = (res.category_id, res.source)
        if (product["category_id"], product["category_source"]) != new:
            product["category_id"], product["category_source"] = new
            changed += 1
    for item in state["items"]:
        source = item.get("category_source")
        if source == "user":
            continue
        product = get_product(state, item.get("product_id"))
        if product and product.get("category_source") == "user":
            new = (product["category_id"], "catalog")
        elif source in sources or source == "catalog":
            res = categorizer.keyword_only(item["name"])
            if res is None:
                if source == "ai":
                    continue
                new = (CATEGORY_FALLBACK, "default")
            else:
                new = (res.category_id, res.source)
        else:
            continue
        if (item["category_id"], item["category_source"]) != new:
            item["category_id"], item["category_source"] = new
            item["ai_pending"] = False
            changed += 1
    return changed


def apply_ai_categories(state: State, results: dict[str, str]) -> list[str]:
    """AI result (name -> category_id) for `ai_pending` items and for the catalog (source `ai`)."""
    valid = category_ids(state)
    by_norm = {norm_name(k): (v if v in valid else CATEGORY_FALLBACK) for k, v in results.items()}
    changed: list[str] = []
    for item in state["items"]:
        if not item.get("ai_pending"):
            continue
        cid = by_norm.get(norm_name(item["name"]))
        if cid is None:
            continue
        item["ai_pending"] = False
        if item.get("category_source") in ("default", "ai"):
            item.update(category_id=cid, category_source="ai" if cid != CATEGORY_FALLBACK else "default")
        product = get_product(state, item.get("product_id"))
        if product and not product.get("category_locked") and product.get("category_source") in ("default", "ai"):
            product.update(category_id=cid, category_source="ai")
        changed.append(item["id"])
    return changed


def clear_ai_pending(state: State, names: Iterable[str]) -> list[str]:
    keys = {norm_name(n) for n in names}
    cleared = []
    for item in state["items"]:
        if item.get("ai_pending") and norm_name(item["name"]) in keys:
            item["ai_pending"] = False
            cleared.append(item["id"])
    return cleared


# ---------------------------------------------------------------- counters and search


def totals(state: State) -> dict[str, Any]:
    todo = [i for i in state["items"] if i["status"] == STATUS_TODO]
    bought = [i for i in state["items"] if i["status"] == STATUS_BOUGHT]
    cart_vals = [v for v in (item_value(i) for i in bought) if v is not None]
    all_vals = [v for v in (item_value(i) for i in todo + bought) if v is not None]
    return {
        "todo": len(todo),
        "bought": len(bought),
        "total": len(todo) + len(bought),
        "cart_total": round(sum(cart_vals), 2),
        "cart_priced": len(cart_vals),
        "estimate_total": round(sum(all_vals), 2),
        "estimate_priced": len(all_vals),
    }


def _word_prefix(text: str, query: str) -> bool:
    if text.startswith(query):
        return True
    return any(text[i + 1:].startswith(query) for i, ch in enumerate(text) if ch == " ")


def search_products(state: State, query: str, limit: int = 5) -> list[Product]:
    """From the 2nd character, ignoring case and Polish diacritics, by the beginning of any word."""
    q = norm_name(query)
    if len(q) < 2:
        return []
    scored = []
    for product in state["products"]:
        names = [norm_name(n) for n in (product["name"], *(product.get("aliases") or []), *translations(product["name"]).values())]
        if not any(_word_prefix(n, q) for n in names):
            continue
        starts = any(n.startswith(q) for n in names)
        stats = product.get("stats") or {}
        last = parse_dt(stats.get("last_bought_at"))
        scored.append(((0 if starts else 1, -(stats.get("times_bought") or 0), -(last.timestamp() if last else 0)), product))
    scored.sort(key=lambda x: x[0])
    return [p for _, p in scored[:limit]]


# ---------------------------------------------------------------- import (preview)


def preview_rows(
    state: State,
    parsed: Sequence[ParsedLike],
    categorizer: Categorizer,
    *,
    now: datetime,
    ai_categories: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Items for the preview: merged duplicates, category, flags."""
    rows: list[dict[str, Any]] = []
    by_norm: dict[str, dict[str, Any]] = {}
    valid = category_ids(state)
    for p in parsed:
        name = clean_name(p.name)
        if not name:
            continue
        norm = norm_name(name)
        if norm in by_norm:
            row = by_norm[norm]
            if p.qty is not None and row["qty"] is not None and (p.unit or "szt") == (row["unit"] or "szt"):
                row["qty"] = _num(row["qty"] + p.qty)
            continue
        ai_cat = (ai_categories or {}).get(norm)
        res = categorizer.categorize(name, state["products"])
        if res and res.source == "catalog":
            category_id, source = res.category_id, "catalog"
        elif ai_cat in valid:
            category_id, source = ai_cat, "ai"
        elif res:
            category_id, source = res.category_id, res.source
        else:
            category_id, source = CATEGORY_FALLBACK, "default"
        product = find_product(state["products"], name)
        on_list = _find_open(state, product, norm, STATUS_TODO) is not None
        in_cart = _find_open(state, product, norm, STATUS_BOUGHT) is not None
        row = {
            "name": name,
            "tr": translations(name),
            "qty": _num(p.qty) if p.qty is not None else None,
            "unit": clean_unit(p.unit) if p.qty is not None else None,
            "note": clean_note(p.note),
            "category_id": category_id,
            "category_source": source,
            "include": not on_list,
            "on_list": on_list,
            "in_cart": in_cart,
            "bought_days_ago": days_since((product or {}).get("stats", {}).get("last_bought_at"), now),
            "needs_review": bool(getattr(p, "needs_review", False)),
            "source_text": getattr(p, "source_text", "") or name,
        }
        by_norm[norm] = row
        rows.append(row)
    return rows

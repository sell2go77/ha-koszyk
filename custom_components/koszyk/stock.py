"""Home stock: level, minimum and adding missing products to the list. Pure functions (without Home Assistant).

The stock is part of the product: `product["stock"] = {"qty", "unit", "min"}` (+ `check: True` when shopping could not be added).
An item added automatically has `auto_stock: True`; changing the item by hand removes this flag (core.py).
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from . import core
from .categorizer import Categorizer, find_product
from .const import STATUS_BOUGHT, STATUS_TODO
from .core import KoszykError, UndoRecorder
from .models import Product, State
from .normalize import norm_name
from .parser import ParsedItem

COUNTED_UNITS = ("szt", "opak")
_BASE = {"g": ("g", 1), "dag": ("g", 10), "kg": ("g", 1000), "ml": ("ml", 1), "l": ("ml", 1000)}


def convert(qty: float, unit_from: str, unit_to: str) -> float | None:
    """Converts a quantity; None = the units cannot be compared (e.g. kg and szt)."""
    if unit_from == unit_to:
        return qty
    a, b = _BASE.get(unit_from), _BASE.get(unit_to)
    if a is None or b is None or a[0] != b[0]:
        return None
    return qty * a[1] / b[1]


def missing(stock: dict[str, Any] | None) -> float:
    """How much is missing to the minimum (0 = enough). Pieces and packs are not bought in fractions."""
    if not stock:
        return 0
    lack = max(0, round(stock["min"] - stock["qty"], 3))
    return math.ceil(lack) if stock["unit"] in COUNTED_UNITS else lack


def _resolve(state: State, product_id: str | None, name: str | None) -> Product | None:
    return core.get_product(state, product_id) or (find_product(state["products"], name) if name else None)


def _with_stock(state: State, product_id: str | None, name: str | None) -> Product:
    product = _resolve(state, product_id, name)
    if product is None or not product.get("stock"):
        raise KoszykError("stock_gone")
    return product


def sync_list(state: State, product: Product, categorizer: Categorizer, *, now: datetime, rec: UndoRecorder) -> None:
    """Matches the shopping list with the stock of one product. Does not touch items added or changed by hand."""
    lack = missing(product.get("stock"))
    norm = norm_name(product["name"])
    on_list = core._find_open(state, product, norm, STATUS_TODO)
    if on_list is not None:
        if not on_list.get("auto_stock"):
            return
        rec.item(state, on_list["id"])
        if lack:
            on_list.update(qty=core._num(lack), unit=product["stock"]["unit"])
        else:
            state["items"].remove(on_list)
        return
    if not lack or core._find_open(state, product, norm, STATUS_BOUGHT) is not None:
        return
    row = ParsedItem(name=product["name"], qty=lack, unit=product["stock"]["unit"], unit_implicit=True)
    result = core.add_items(
        state, [row], categorizer, added_by=None, now=now, categories=[(product["category_id"], "catalog")], rec=rec
    )
    result.items[0].update(product_id=product["id"], auto_stock=True)


def set_stock(
    state: State, categorizer: Categorizer, *, product_id: str | None, name: str | None,
    qty: float | None = None, unit: str | None = None, minimum: float | None = None, now: datetime, rec: UndoRecorder,
) -> Product:
    """Sets the given fields (None = no change). An unknown name creates a product."""
    product = _resolve(state, product_id, name)
    if product is None:
        clean = core.clean_name(name or "")
        if not clean:
            raise KoszykError("product_gone" if product_id else "name_required")
        res = categorizer.categorize_or_default(clean, state["products"])
        product = core._create_product(state, clean, res.category_id, res.source, unit)
        rec.new_product(product["id"])
    else:
        rec.product(state, product["id"])
    rec.stock_set.add(product["id"])
    stock = {"qty": 0, "unit": "szt", "min": 0, **(product.get("stock") or {})}
    if qty is not None:
        stock["qty"] = core._num(qty)
        stock.pop("check", None)
    if unit is not None:
        stock["unit"] = unit
    if minimum is not None:
        stock["min"] = core._num(minimum)
    product["stock"] = stock
    sync_list(state, product, categorizer, now=now, rec=rec)
    return product


def adjust_stock(
    state: State, categorizer: Categorizer, *, product_id: str | None, name: str | None,
    delta: float, now: datetime, rec: UndoRecorder,
) -> Product:
    """Change by a difference (−/+), so that the changes of two people add up. The level never drops below zero."""
    product = _with_stock(state, product_id, name)
    rec.product(state, product["id"])
    rec.stock_set.add(product["id"])
    stock = product["stock"]
    stock["qty"] = core._num(max(0, stock["qty"] + delta))
    stock.pop("check", None)
    sync_list(state, product, categorizer, now=now, rec=rec)
    return product


def remove_stock(
    state: State, categorizer: Categorizer, *, product_id: str | None, name: str | None, now: datetime, rec: UndoRecorder
) -> Product:
    """Stops tracking the stock; the product stays in the product list."""
    product = _with_stock(state, product_id, name)
    rec.product(state, product["id"])
    rec.stock_set.add(product["id"])
    del product["stock"]
    sync_list(state, product, categorizer, now=now, rec=rec)
    return product


def after_unbuy(state: State, item_id: str, categorizer: Categorizer, *, now: datetime, rec: UndoRecorder) -> None:
    """An automatic entry came back from the basket: the stock may have been refilled in the meantime."""
    item = core.get_item(state, item_id)
    product = core.get_product(state, item.get("product_id")) if item else None
    if product and item.get("auto_stock") and item["status"] == STATUS_TODO:
        sync_list(state, product, categorizer, now=now, rec=rec)


def receive_trip(
    state: State, trip: dict[str, Any], categorizer: Categorizer, *, now: datetime, rec: UndoRecorder
) -> list[str]:
    """Adds the finished shopping to the stock. Returns the names of products that could not be added."""
    skipped: list[str] = []
    touched: dict[str, Product] = {}
    for line in trip["lines"]:
        product = core.get_product(state, line["product_id"])
        if product is None or not product.get("stock"):
            continue
        rec.product(state, product["id"])
        touched[product["id"]] = product
        stock = product["stock"]
        if line.get("qty") is None:
            added = 1 if stock["unit"] in COUNTED_UNITS else None
        else:
            added = convert(line["qty"], line.get("unit") or "szt", stock["unit"])
        if added is None:
            stock["check"] = True
            skipped.append(product["name"])
        else:
            old_qty = stock["qty"]
            stock["qty"] = core._num(old_qty + added)
            rec.stock_added[product["id"]] = rec.stock_added.get(product["id"], 0) + stock["qty"] - old_qty
    for product in touched.values():
        if not product["stock"].get("check"):  # an uncertain level should not add more shopping right away
            sync_list(state, product, categorizer, now=now, rec=rec)
    return skipped

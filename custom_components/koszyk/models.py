"""Data model of koszyk.json: types, default state, filling in missing keys.

The state is kept as plain dictionaries that match the JSON schema 1:1 (simple (de)serialisation,
files that can be edited by hand). The types are described with TypedDict.
"""

from __future__ import annotations

import copy
import math
import secrets
import string
from typing import Any, TypedDict

from .categories_default import DEFAULT_CATEGORIES
from .const import CATEGORY_FALLBACK, CATEGORY_STYLES, DEFAULT_SETTINGS, PRODUCT_EDITORS_MAX, SCHEMA_VERSION, SETTINGS_TYPES, UNITS
from .normalize import norm_name


class Category(TypedDict, total=False):
    id: str
    name: str
    icon: str
    order: int
    hidden: bool
    builtin: bool
    keywords_user: list[str]


class Item(TypedDict, total=False):
    id: str
    product_id: str | None
    name: str
    qty: float | int | None
    unit: str | None
    note: str | None
    category_id: str
    category_source: str
    status: str
    price_unit: float | None
    price_source: str | None
    added_at: str
    added_by: str | None
    bought_at: str | None
    bought_by: str | None
    ai_pending: bool
    sort_key: int
    auto_stock: bool


class PriceEntry(TypedDict, total=False):
    date: str
    price_unit: float
    unit: str | None
    store: str | None
    source: str
    receipt_id: str | None


class Product(TypedDict, total=False):
    id: str
    name: str
    name_norm: str
    aliases: list[str]
    receipt_aliases: list[str]
    category_id: str
    category_source: str
    category_locked: bool
    default_unit: str | None
    stats: dict[str, Any]
    prices: list[PriceEntry]
    last_price: float | None
    stock: dict[str, Any]


State = dict[str, Any]

_ALPHABET = string.ascii_lowercase + string.digits


def new_id(prefix: str) -> str:
    """Random identifier, e.g. i_8f3k2a."""
    return prefix + "_" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def default_categories() -> list[Category]:
    return [
        Category(id=cid, name=name, icon=icon, order=order, hidden=False, builtin=True, keywords_user=[])
        for order, cid, name, icon in DEFAULT_CATEGORIES
    ]


def default_state() -> State:
    return {
        "schema_version": SCHEMA_VERSION,
        "updated_at": None,
        "settings": dict(DEFAULT_SETTINGS),
        "categories": default_categories(),
        "items": [],
        "products": [],
        "trips": [],
        "receipts": [],
        "stores": [],
        "lists": [{"id": "default", "name": "Zakupy"}],
    }


def clean_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """Keeps known keys with correct types; the rest goes back to the default values."""
    result = dict(DEFAULT_SETTINGS)
    for key, value in (raw or {}).items():
        types = SETTINGS_TYPES.get(key)
        if types is None:
            continue
        if isinstance(value, bool) and bool not in types:
            continue  # bool is a subclass of int: do not accept True as a number
        if isinstance(value, types):
            result[key] = value
    if result["sort_within_category"] not in ("alpha", "added"):
        result["sort_within_category"] = "alpha"
    if result["category_style"] not in CATEGORY_STYLES:
        result["category_style"] = DEFAULT_SETTINGS["category_style"]
    for key in ("ai_timeout_s", "recent_badge_days", "auto_finish_hours", "receipt_retention_days", "backup_keep"):
        result[key] = max(0, int(result[key]))
    editors = [e for e in result["product_editors"] if isinstance(e, str) and 0 < len(e) <= 64]
    result["product_editors"] = list(dict.fromkeys(editors))[:PRODUCT_EDITORS_MAX]
    result["ai_timeout_s"] = max(5, result["ai_timeout_s"])
    result["backup_keep"] = max(1, result["backup_keep"])
    return result


def _valid_stock(stock: Any) -> bool:
    if not isinstance(stock, dict) or stock.get("unit") not in UNITS:
        return False
    return all(
        isinstance(stock.get(k), (int, float)) and not isinstance(stock[k], bool) and math.isfinite(stock[k]) and stock[k] >= 0
        for k in ("qty", "min")
    )


def ensure_defaults(state: State) -> State:
    """Fills in missing keys (e.g. after the file was edited by hand). Modifies and returns `state`."""
    base = default_state()
    for key, value in base.items():
        if key not in state or state[key] is None and key != "updated_at":
            state[key] = copy.deepcopy(value)
    state["settings"] = clean_settings(state.get("settings") or {})
    known = {c.get("id") for c in state["categories"]}
    for cat in base["categories"]:
        if cat["id"] not in known:
            state["categories"].append(cat)
    for cat in state["categories"]:
        cat.setdefault("hidden", False)
        cat.setdefault("builtin", False)
        cat.setdefault("keywords_user", [])
        cat.setdefault("icon", "mdi:tag-outline")
        cat.setdefault("order", 500)
        if cat["id"] == CATEGORY_FALLBACK:
            cat["hidden"] = False  # "Inne" cannot be removed and is always visible
    valid = {c["id"] for c in state["categories"]}
    for item in state["items"]:
        for key, value in (
            ("product_id", None), ("qty", None), ("unit", None), ("note", None),
            ("category_source", "default"), ("status", "todo"), ("price_unit", None),
            ("price_source", None), ("added_by", None), ("bought_at", None), ("bought_by", None),
            ("ai_pending", False), ("sort_key", 0),
        ):
            item.setdefault(key, value)
        if item.get("category_id") not in valid:
            item["category_id"] = CATEGORY_FALLBACK
    for product in state["products"]:
        product.setdefault("name_norm", norm_name(product.get("name", "")))
        product.setdefault("aliases", [])
        product.setdefault("receipt_aliases", [])
        product.setdefault("category_locked", False)
        product.setdefault("category_source", "default")
        product.setdefault("default_unit", None)
        product.setdefault("prices", [])
        product.setdefault("last_price", None)
        if "stock" in product and not _valid_stock(product["stock"]):
            del product["stock"]  # e.g. a typo from editing the file by hand
        stats = product.setdefault("stats", {})
        stats.setdefault("times_bought", 0)
        stats.setdefault("last_bought_at", None)
        stats.setdefault("avg_interval_days", None)
        if product.get("category_id") not in valid:
            product["category_id"] = CATEGORY_FALLBACK
            product["category_source"] = "default"
    return state

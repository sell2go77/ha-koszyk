"""Editing the product list: add, change, remove. Pure functions (without Home Assistant).

Every function checks the data before the first change, so an error never leaves the state half changed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from . import core
from .categorizer import Categorizer, find_product
from .core import KoszykError, UndoRecorder
from .models import Product, State
from .normalize import norm_name


def _checked_name(state: State, raw: str, own_id: str | None = None) -> str:
    name = core.clean_name(raw)
    if not norm_name(name):
        raise KoszykError("name_required")
    others = [p for p in state["products"] if p["id"] != own_id]
    taken = find_product(others, name)
    if taken:
        raise KoszykError("product_exists", name=taken["name"])
    return name


def _checked_category(state: State, category_id: str) -> str:
    if category_id not in core.category_ids(state):
        raise KoszykError("no_category")
    return category_id


def _set_price(product: Product, price: float | None, now: datetime) -> None:
    if price is None:
        product["last_price"] = None
        return
    core._add_price(product, {
        "date": now.date().isoformat(), "price_unit": round(float(price), 2), "unit": product.get("default_unit"),
        "store": None, "source": "manual", "receipt_id": None,
    })


def add_product(
    state: State, categorizer: Categorizer, fields: dict[str, Any], *, now: datetime, rec: UndoRecorder
) -> Product:
    """Fields: name, category_id, unit, price (without a category: from the dictionary)."""
    name = _checked_name(state, fields["name"])
    if fields.get("category_id"):
        category_id, source = _checked_category(state, fields["category_id"]), "user"
    else:
        res = categorizer.categorize_or_default(name, state["products"])
        category_id, source = res.category_id, res.source
    product = core._create_product(state, name, category_id, source, core.clean_unit(fields.get("unit")))
    rec.new_product(product["id"])
    if fields.get("price") is not None:
        _set_price(product, fields["price"], now)
    return product


def update_product(
    state: State, product_id: str, changes: dict[str, Any], *, now: datetime, rec: UndoRecorder
) -> Product:
    """Changes the given fields: name, category_id, unit, price. Items on the list get the same changes."""
    product = core.get_product(state, product_id)
    if product is None:
        raise KoszykError("product_gone")
    name = _checked_name(state, changes["name"], product_id) if "name" in changes else None
    category_id = _checked_category(state, changes["category_id"]) if "category_id" in changes else None

    rec.product(state, product_id)
    items = [i for i in state["items"] if i.get("product_id") == product_id]
    for item in items:
        rec.item(state, item["id"])
    if name is not None:
        key, old = norm_name(name), product["name"]
        aliases = [a for a in product.get("aliases") or [] if norm_name(a) != key]
        if norm_name(old) != key and old not in aliases:
            aliases.append(old)
        product.update(name=name, name_norm=key, aliases=aliases)
        for item in items:
            item["name"] = name
    if category_id is not None:
        product.update(category_id=category_id, category_source="user", category_locked=True)
        for item in items:
            item.update(category_id=category_id, category_source="user", ai_pending=False)
    if "unit" in changes:
        product["default_unit"] = core.clean_unit(changes["unit"])
    if "price" in changes:
        _set_price(product, changes["price"], now)
        for item in items:
            if item.get("price_source") not in ("manual", "receipt"):
                price = product["last_price"]
                item.update(price_unit=price, price_source=None if price is None else "history")
    return product


def delete_product(state: State, product_id: str, rec: UndoRecorder) -> Product:
    product = core.get_product(state, product_id)
    if product is None:
        raise KoszykError("product_gone")
    if any(i.get("product_id") == product_id for i in state["items"]):
        raise KoszykError("product_on_list")
    if product.get("stock"):
        raise KoszykError("product_in_stock")
    rec.product(state, product_id)
    state["products"].remove(product)
    return product

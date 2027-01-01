"""WebSocket API of the card. Every change accepts a `client_op_id` (idempotency)."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import core
from . import history
from . import messages
from .const import DOMAIN, IMPORT_MAX_ROWS, IMPORT_TEXT_MAX_LEN, NAME_MAX_LEN, NOTE_MAX_LEN, QTY_MAX, UNITS
from .coordinator import KoszykCoordinator, KoszykError
from .names import LANGUAGES

OP = vol.Optional("client_op_id")


def _finite(value: Any) -> float:
    """A finite number; `float` also accepts "nan" and "inf", which would break totals and saving the file."""
    number = vol.Coerce(float)(value)
    if not math.isfinite(number):
        raise vol.Invalid("oczekiwano liczby")
    return number


_QTY = vol.Any(None, vol.All(_finite, vol.Range(min=0, max=QTY_MAX)))
_PRICE = vol.Any(None, vol.All(_finite, vol.Range(min=0, max=100000)))
_STOCK_QTY = vol.All(_finite, vol.Range(min=0, max=QTY_MAX))
_NAME = vol.All(str, vol.Length(min=1, max=NAME_MAX_LEN))
_ID = vol.All(str, vol.Length(min=1, max=40))


def async_register_websocket(hass: HomeAssistant) -> None:
    for handler in (
        ws_subscribe, ws_item_add, ws_item_update, ws_item_toggle, ws_item_set_status, ws_item_delete, ws_products_search,
        ws_import_preview, ws_import_commit, ws_finish, ws_undo, ws_categories_update, ws_recategorize,
        ws_settings_get, ws_settings_update, ws_receipt_status, ws_receipt_commit, ws_receipt_discard,
        ws_stock_set, ws_stock_adjust, ws_stock_remove, ws_product_add, ws_product_update, ws_product_delete, ws_product_prices,
        ws_trips, ws_trip, ws_users_list,
    ):
        websocket_api.async_register_command(hass, handler)


def _send_error(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg_id: int, code: str, key: str, **params: Any
) -> None:
    """Error with a key and parameters, because the card can use another language than Home Assistant."""
    connection.send_error(
        msg_id, code, messages.text(key, messages.language(hass.config.language), **params),
        translation_key=key, translation_domain=DOMAIN, translation_placeholders=params,
    )


def _get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> KoszykCoordinator | None:
    coordinator = hass.data.get(DOMAIN, {}).get("coordinator")
    if coordinator is None:
        _send_error(hass, connection, msg["id"], "not_loaded", "not_configured")
    return coordinator


def _user(connection: websocket_api.ActiveConnection) -> str | None:
    return connection.user.name if connection.user else None


def _admin_ok(
    hass: HomeAssistant, coordinator: KoszykCoordinator, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> bool:
    """Settings and categories only for administrators (when enabled)."""
    if coordinator.settings.get("settings_admin_only") and not connection.user.is_admin:
        _send_error(hass, connection, msg["id"], "unauthorized", "admin_settings")
        return False
    return True


def _is_admin(connection: websocket_api.ActiveConnection) -> bool:
    return bool(connection.user and connection.user.is_admin)


def _can_edit_products(coordinator: KoszykCoordinator, connection: websocket_api.ActiveConnection) -> bool:
    """Product list: always the administrator, others only when chosen in the settings."""
    if _is_admin(connection):
        return True
    return bool(connection.user) and connection.user.id in coordinator.settings.get("product_editors", [])


def _editor_ok(
    hass: HomeAssistant, coordinator: KoszykCoordinator, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> bool:
    if _can_edit_products(coordinator, connection):
        return True
    _send_error(hass, connection, msg["id"], "unauthorized", "no_product_permission")
    return False


def _visible_settings(settings: dict[str, Any], connection: websocket_api.ActiveConnection) -> dict[str, Any]:
    """Only an administrator sees the list of permitted accounts."""
    if _is_admin(connection):
        return settings
    return {k: v for k, v in settings.items() if k != "product_editors"}


async def _run(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    coordinator: KoszykCoordinator,
    factory: Callable[[], Awaitable[Any]],
) -> None:
    try:
        result = await coordinator.async_once(msg.get("client_op_id"), factory)
    except KoszykError as err:
        _send_error(hass, connection, msg["id"], "koszyk_error", err.key, **err.params)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "koszyk/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Full snapshot on subscription and after every change."""
    coordinator = _get(hass, connection, msg)
    if coordinator is None:
        return

    @callback
    def push() -> None:
        snapshot = coordinator.snapshot()
        snapshot["settings"] = _visible_settings(snapshot["settings"], connection)
        snapshot["can_edit_products"] = _can_edit_products(coordinator, connection)
        connection.send_message(websocket_api.event_message(msg["id"], snapshot))

    connection.subscriptions[msg["id"]] = coordinator.async_add_listener(push)
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/item/add",
    vol.Required("text"): vol.All(str, vol.Length(min=1, max=IMPORT_TEXT_MAX_LEN)),
    vol.Optional("force", default=False): bool,
    vol.Optional("from_catalog", default=False): bool,
    OP: str,
})
@websocket_api.async_response
async def ws_item_add(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_add_text(
        msg["text"], added_by=_user(connection), force=msg["force"], from_catalog=msg["from_catalog"]
    ))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/item/update",
    vol.Required("item_id"): str,
    vol.Optional("name"): vol.All(str, vol.Length(min=1, max=NAME_MAX_LEN)),
    vol.Optional("qty"): _QTY,
    vol.Optional("unit"): vol.Any(None, vol.In(UNITS)),
    vol.Optional("note"): vol.Any(None, vol.All(str, vol.Length(max=NOTE_MAX_LEN))),
    vol.Optional("category_id"): str,
    vol.Optional("price_unit"): _PRICE,
    OP: str,
})
@websocket_api.async_response
async def ws_item_update(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    changes = {k: msg[k] for k in ("name", "qty", "unit", "note", "category_id", "price_unit") if k in msg}
    await _run(hass, connection, msg, c, lambda: c.async_update(
        msg["item_id"], changes, can_edit_products=_can_edit_products(c, connection)
    ))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/item/toggle", vol.Required("item_id"): str, OP: str})
@websocket_api.async_response
async def ws_item_toggle(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_toggle(msg["item_id"], by=_user(connection)))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/item/set_status",
    vol.Required("item_id"): str,
    vol.Required("bought"): bool,
    OP: str,
})
@websocket_api.async_response
async def ws_item_set_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_set_status(msg["item_id"], msg["bought"], by=_user(connection)))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/item/delete", vol.Required("item_id"): str, OP: str})
@websocket_api.async_response
async def ws_item_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_delete(msg["item_id"]))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/products/search",
    vol.Required("query"): str,
    vol.Optional("limit", default=5): vol.All(int, vol.Range(min=1, max=20)),
})
@callback
def ws_products_search(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    found = core.search_products(c.state, msg["query"], msg["limit"])
    connection.send_result(msg["id"], {"products": [{"id": p["id"], "name": p["name"], "category_id": p["category_id"], "last_price": p.get("last_price")} for p in found]})


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/import/preview",
    vol.Required("text"): vol.All(str, vol.Length(max=IMPORT_TEXT_MAX_LEN)),
    vol.Optional("product_ids"): vol.All([_ID], vol.Length(max=50)),
    vol.Optional("use_ai"): vol.Any(None, bool),
    vol.Optional("language"): vol.In(LANGUAGES),
})
@websocket_api.async_response
async def ws_import_preview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_preview(msg["text"], msg.get("use_ai"), msg.get("product_ids"), msg.get("language")))


_ROW = vol.Schema({
    vol.Required("name"): vol.All(str, vol.Length(min=1, max=NAME_MAX_LEN)),
    vol.Optional("qty"): _QTY,
    vol.Optional("unit"): vol.Any(None, vol.In(UNITS)),
    vol.Optional("note"): vol.Any(None, vol.All(str, vol.Length(max=NOTE_MAX_LEN))),
    vol.Optional("category_id"): vol.Any(None, str),
    vol.Optional("category_source"): vol.Any(None, str),
    vol.Optional("category_changed", default=False): bool,
}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/import/commit",
    vol.Required("rows"): vol.All([_ROW], vol.Length(max=IMPORT_MAX_ROWS)),
    vol.Optional("added_by"): vol.Any(None, vol.All(str, vol.Length(max=60))),
    OP: str,
})
@websocket_api.async_response
async def ws_import_commit(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    added_by = msg.get("added_by") or _user(connection)
    await _run(hass, connection, msg, c, lambda: c.async_import_commit(msg["rows"], added_by=added_by))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/finish",
    vol.Optional("store"): vol.Any(None, vol.All(str, vol.Length(max=60))),
    OP: str,
})
@websocket_api.async_response
async def ws_finish(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_finish(msg.get("store")))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/undo", vol.Required("token"): str, OP: str})
@websocket_api.async_response
async def ws_undo(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return

    async def factory() -> dict[str, Any]:
        return {"item_ids": await c.async_undo(msg["token"])}

    await _run(hass, connection, msg, c, factory)


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/categories/update",
    vol.Required("categories"): vol.All([dict], vol.Length(max=100)),
})
@websocket_api.async_response
async def ws_categories_update(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _admin_ok(hass, c, connection, msg):
        return
    await c.async_update_categories(msg["categories"])
    connection.send_result(msg["id"], {"categories": c.state["categories"]})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/recategorize", vol.Optional("include_ai", default=True): bool})
@websocket_api.async_response
async def ws_recategorize(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _admin_ok(hass, c, connection, msg):
        return
    connection.send_result(msg["id"], {"changed": await c.async_recategorize(msg["include_ai"])})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/settings/get"})
@callback
def ws_settings_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"settings": _visible_settings(c.settings, connection), "ai": c.ai_status()})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/settings/update", vol.Required("settings"): dict})
@websocket_api.async_response
async def ws_settings_update(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _admin_ok(hass, c, connection, msg):
        return
    if "product_editors" in msg["settings"] and not _is_admin(connection):
        # separate from _admin_ok: that one lets everyone through when "Settings only for administrators" is off
        _send_error(hass, connection, msg["id"], "unauthorized", "admin_permissions")
        return
    settings = await c.async_update_settings(msg["settings"])
    connection.send_result(msg["id"], {"settings": _visible_settings(settings, connection)})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/receipt/status", vol.Optional("receipt_id"): str})
@callback
def ws_receipt_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    receipts = c.snapshot()["receipts"]
    if msg.get("receipt_id"):
        receipts = [r for r in receipts if r["id"] == msg["receipt_id"]]
    connection.send_result(msg["id"], {"receipts": receipts})


_DECISION = vol.Schema({
    vol.Required("index"): int,
    vol.Optional("product_id"): vol.Any(None, str),
    vol.Optional("new_name"): vol.Any(None, vol.All(str, vol.Length(max=NAME_MAX_LEN))),
    vol.Optional("skip", default=False): bool,
    vol.Optional("unit_price"): vol.Any(None, vol.All(_finite, vol.Range(min=-100000, max=100000))),
}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/receipt/commit",
    vol.Required("receipt_id"): str,
    vol.Required("decisions"): vol.All([_DECISION], vol.Length(max=300)),
    OP: str,
})
@websocket_api.async_response
async def ws_receipt_commit(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_receipt_commit(msg["receipt_id"], msg["decisions"]))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/receipt/discard", vol.Required("receipt_id"): str})
@websocket_api.async_response
async def ws_receipt_discard(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await c.async_receipt_discard(msg["receipt_id"])
    connection.send_result(msg["id"])


# ---------------------------------------------------------------- home stock (everyone in the household)

# A product is given by `product_id`, and stock added offline (without an id yet) by `name`.
_REF = {vol.Optional("product_id"): _ID, vol.Optional("name"): _NAME}


def _ref(msg: dict[str, Any]) -> dict[str, Any]:
    return {"product_id": msg.get("product_id"), "name": msg.get("name")}


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/stock/set",
    **_REF,
    vol.Optional("qty"): _STOCK_QTY,
    vol.Optional("unit"): vol.In(UNITS),
    vol.Optional("min"): _STOCK_QTY,
    OP: str,
})
@websocket_api.async_response
async def ws_stock_set(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_stock_set(
        **_ref(msg), qty=msg.get("qty"), unit=msg.get("unit"), minimum=msg.get("min")
    ))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/stock/adjust",
    **_REF,
    vol.Required("delta"): vol.All(_finite, vol.Range(min=-QTY_MAX, max=QTY_MAX)),
    OP: str,
})
@websocket_api.async_response
async def ws_stock_adjust(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_stock_adjust(**_ref(msg), delta=msg["delta"]))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/stock/remove", **_REF, OP: str})
@websocket_api.async_response
async def ws_stock_remove(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    await _run(hass, connection, msg, c, lambda: c.async_stock_remove(**_ref(msg)))


# ---------------------------------------------------------------- product list (administrator and chosen people)

_PRODUCT_FIELDS = {
    vol.Optional("category_id"): _ID,
    vol.Optional("unit"): vol.Any(None, vol.In(UNITS)),
    vol.Optional("price"): _PRICE,
}


def _fields(msg: dict[str, Any]) -> dict[str, Any]:
    return {k: msg[k] for k in ("name", "category_id", "unit", "price") if k in msg}


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/product/add", vol.Required("name"): _NAME, **_PRODUCT_FIELDS, OP: str,
})
@websocket_api.async_response
async def ws_product_add(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _editor_ok(hass, c, connection, msg):
        return
    await _run(hass, connection, msg, c, lambda: c.async_product_add(_fields(msg)))


@websocket_api.websocket_command({
    vol.Required("type"): "koszyk/product/update", vol.Required("product_id"): _ID, vol.Optional("name"): _NAME,
    **_PRODUCT_FIELDS, OP: str,
})
@websocket_api.async_response
async def ws_product_update(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _editor_ok(hass, c, connection, msg):
        return
    await _run(hass, connection, msg, c, lambda: c.async_product_update(msg["product_id"], _fields(msg)))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/product/delete", vol.Required("product_id"): _ID, OP: str})
@websocket_api.async_response
async def ws_product_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None or not _editor_ok(hass, c, connection, msg):
        return
    await _run(hass, connection, msg, c, lambda: c.async_product_delete(msg["product_id"]))


@websocket_api.websocket_command({vol.Required("type"): "koszyk/product/prices", vol.Required("product_id"): _ID})
@callback
def ws_product_prices(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    product = core.get_product(c.state, msg["product_id"])
    prices = [{k: p.get(k) for k in ("date", "price_unit", "unit", "store")} for p in (product or {}).get("prices", [])]
    connection.send_result(msg["id"], {"prices": prices[::-1]})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/trips"})
@callback
def ws_trips(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Shopping history: visible to everyone in the household, like the list."""
    if (c := _get(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], {"trips": history.list_trips(c.state)})


@websocket_api.websocket_command({vol.Required("type"): "koszyk/trip", vol.Required("trip_id"): _ID})
@callback
def ws_trip(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (c := _get(hass, connection, msg)) is None:
        return
    try:
        connection.send_result(msg["id"], {"trip": history.get_trip(c.state, msg["trip_id"])})
    except KoszykError as err:
        _send_error(hass, connection, msg["id"], "koszyk_error", err.key, **err.params)


@websocket_api.websocket_command({vol.Required("type"): "koszyk/users/list"})
@websocket_api.async_response
async def ws_users_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Accounts to choose from in the permission settings; administrator only."""
    if not _is_admin(connection):
        _send_error(hass, connection, msg["id"], "unauthorized", "admin_permissions")
        return
    users = [
        {"id": u.id, "name": u.name, "is_admin": u.is_admin}
        for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated
    ]
    connection.send_result(msg["id"], {"users": users})

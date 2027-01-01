"""Permissions and validation of WebSocket commands (fake Home Assistant; schemas are checked when voluptuous is installed)."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from conftest import PKG_DIR
from koszyk_pure import core

ADMIN = SimpleNamespace(id="u_admin", name="Admin", is_admin=True)
EDITOR = SimpleNamespace(id="u_editor", name="Edytor", is_admin=False)
OTHER = SimpleNamespace(id="u_other", name="Inny", is_admin=False)


def _load(monkeypatch, vol):
    for name in ("homeassistant", "homeassistant.components", "homeassistant.core"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    monkeypatch.setitem(sys.modules, "voluptuous", vol)
    sys.modules["homeassistant.core"].callback = lambda f: f

    def command(schema):
        def wrap(func):
            func.schema = schema
            return func
        return wrap

    api = sys.modules["homeassistant.components"].websocket_api
    api.websocket_command = command
    api.async_response = lambda f: f
    api.event_message = lambda _id, event: event
    stub = ModuleType("koszyk_pure.coordinator")
    stub.KoszykCoordinator, stub.KoszykError = object, core.KoszykError
    monkeypatch.setitem(sys.modules, stub.__name__, stub)
    spec = importlib.util.spec_from_file_location("koszyk_pure.ws_test", PKG_DIR / "websocket_api.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def ws(monkeypatch):
    return _load(monkeypatch, MagicMock())


def _env(user, admin_only=True):
    ops = {n: AsyncMock(return_value={"ok": n}) for n in (
        "async_product_add", "async_product_update", "async_product_delete",
        "async_stock_set", "async_stock_adjust", "async_stock_remove")}

    async def once(_op_id, factory):
        return await factory()

    coord = SimpleNamespace(
        settings={"settings_admin_only": admin_only, "product_editors": ["u_editor"], "currency": "PLN"}, state={"products": []},
        async_once=once, async_update_settings=AsyncMock(side_effect=lambda ch: {"product_editors": ["u_editor"], "currency": "PLN"}),
        ai_status=lambda: {}, async_add_listener=lambda f: None, **ops)
    coord.snapshot = lambda: {"settings": coord.settings}
    hass = MagicMock()
    hass.config.language = "pl"
    hass.data = {"koszyk": {"coordinator": coord}}
    hass.auth.async_get_users = AsyncMock(return_value=[
        SimpleNamespace(id="1", name="A", is_admin=True, is_active=True, system_generated=False),
        SimpleNamespace(id="2", name="Supervisor", is_admin=True, is_active=True, system_generated=True),
        SimpleNamespace(id="3", name="Stary", is_admin=False, is_active=False, system_generated=False)])
    conn = MagicMock()
    conn.user, conn.subscriptions = user, {}
    return hass, conn, coord


def _run(handler, hass, conn, **msg):
    result = handler(hass, conn, {"id": 7, **msg})
    if asyncio.iscoroutine(result):
        asyncio.run(result)


PRODUCT_OPS = [("ws_product_add", {"name": "x"}), ("ws_product_update", {"product_id": "p", "price": 1}), ("ws_product_delete", {"product_id": "p"})]
STOCK_OPS = [("ws_stock_set", {"name": "x", "qty": 1, "unit": "szt", "min": 1}), ("ws_stock_adjust", {"product_id": "p", "delta": -1}), ("ws_stock_remove", {"product_id": "p"})]


@pytest.mark.parametrize("admin_only", [True, False])
@pytest.mark.parametrize("user,allowed", [(ADMIN, True), (EDITOR, True), (OTHER, False), (None, False)])
@pytest.mark.parametrize("name,msg", PRODUCT_OPS)
def test_product_ops_only_for_editors(ws, name, msg, user, allowed, admin_only):
    hass, conn, coord = _env(user, admin_only)
    _run(getattr(ws, name), hass, conn, **msg)
    assert getattr(coord, name.replace("ws_", "async_")).await_count == int(allowed)
    if allowed:
        conn.send_result.assert_called_once()
    else:
        assert conn.send_error.call_args.args[1] == "unauthorized"


@pytest.mark.parametrize("user", [ADMIN, EDITOR, OTHER])
@pytest.mark.parametrize("name,msg", STOCK_OPS)
def test_stock_open_for_everyone(ws, name, msg, user):
    hass, conn, coord = _env(user)
    _run(getattr(ws, name), hass, conn, **msg)
    getattr(coord, name.replace("ws_", "async_")).assert_awaited_once()


@pytest.mark.parametrize("admin_only", [True, False])
@pytest.mark.parametrize("user", [EDITOR, OTHER])
def test_only_admin_grants_permissions(ws, user, admin_only):
    hass, conn, coord = _env(user, admin_only)
    _run(ws.ws_settings_update, hass, conn, settings={"product_editors": [user.id]})
    coord.async_update_settings.assert_not_awaited()
    assert conn.send_error.call_args.args[1] == "unauthorized"
    _run(ws.ws_users_list, hass, conn)
    conn.send_result.assert_not_called()
    hass.auth.async_get_users.assert_not_awaited()


def test_admin_grants_and_lists_real_accounts_only(ws):
    hass, conn, coord = _env(ADMIN)
    _run(ws.ws_settings_update, hass, conn, settings={"product_editors": ["u_other"]})
    coord.async_update_settings.assert_awaited_once()
    _run(ws.ws_users_list, hass, conn)
    assert conn.send_result.call_args.args[1] == {"users": [{"id": "1", "name": "A", "is_admin": True}]}


@pytest.mark.parametrize("user,sees,can", [(ADMIN, True, True), (EDITOR, False, True), (OTHER, False, False)])
def test_editor_list_hidden_from_regular_users(ws, user, sees, can):
    hass, conn, coord = _env(user, admin_only=False)
    _run(ws.ws_subscribe, hass, conn)
    snap = conn.send_message.call_args.args[0]
    assert ("product_editors" in snap["settings"]) is sees and snap["can_edit_products"] is can
    _run(ws.ws_settings_get, hass, conn)
    assert ("product_editors" in conn.send_result.call_args.args[1]["settings"]) is sees
    _run(ws.ws_settings_update, hass, conn, settings={"currency": "EUR"})
    assert ("product_editors" in conn.send_result.call_args.args[1]["settings"]) is sees
    assert "product_editors" in coord.settings  # hiding does not change the real settings


def test_koszyk_error_is_reported(ws):
    hass, conn, coord = _env(ADMIN)
    coord.async_product_add.side_effect = core.KoszykError("product_exists", name="ser")
    _run(ws.ws_product_add, hass, conn, name="ser")
    call = conn.send_error.call_args
    assert call.args[1:] == ("koszyk_error", "Taki produkt już istnieje: ser")
    assert call.kwargs["translation_key"] == "product_exists" and call.kwargs["translation_placeholders"] == {"name": "ser"}
    hass.config.language = "de"
    _run(ws.ws_product_add, hass, conn, name="ser")
    assert conn.send_error.call_args.args[2] == "This product already exists: ser"


def test_schemas_reject_bad_numbers(monkeypatch):
    vol = pytest.importorskip("voluptuous")
    ws = _load(monkeypatch, vol)
    stock = vol.Schema(ws.ws_stock_set.schema)
    good = {"type": "koszyk/stock/set", "name": "x", "qty": 1, "unit": "szt", "min": 0}
    stock(good)
    for bad in ({"qty": "nan"}, {"qty": float("inf")}, {"qty": -1}, {"min": 1e9}, {"unit": "wiadro"}, {"unit": None}, {"name": "x" * 101}, {"obce": 1}):
        with pytest.raises(vol.Invalid):
            stock({**good, **bad})
    product = vol.Schema(ws.ws_product_update.schema)
    ok = {"type": "koszyk/product/update", "product_id": "p"}
    assert product({**ok, "price": "3.5"})["price"] == 3.5 and product({**ok, "price": None})["price"] is None
    for bad in ({"price": "nan"}, {"price": -1}, {"name": ""}, {"product_id": 5}, {"stock": {}}):
        with pytest.raises(vol.Invalid):
            product({**ok, **bad})
    item = vol.Schema(ws.ws_item_update.schema)
    with pytest.raises(vol.Invalid):
        item({"type": "koszyk/item/update", "item_id": "i", "price_unit": "nan"})
    with pytest.raises(vol.Invalid):
        vol.Schema(ws.ws_stock_adjust.schema)({"type": "koszyk/stock/adjust", "product_id": "p", "delta": "-inf"})

    for bad in (1e308, -1, "nan"):
        with pytest.raises(vol.Invalid):
            item({"type": "koszyk/item/update", "item_id": "i", "qty": bad})
        with pytest.raises(vol.Invalid):
            ws._ROW({"name": "x", "qty": bad})
    assert item({"type": "koszyk/item/update", "item_id": "i", "qty": None})["qty"] is None
    with pytest.raises(vol.Invalid):
        ws._DECISION({"index": 0, "unit_price": 1e308})


@pytest.mark.parametrize("user", [ADMIN, EDITOR, OTHER])
def test_history_is_open_for_everyone_and_reports_missing_trip(ws, user):
    hass, conn, coord = _env(user)
    coord.state.update(receipts=[], trips=[{"id": "t1", "finished_at": "2027-01-01T10:00:00+01:00", "store": "Lidl", "lines": []}])
    _run(ws.ws_trips, hass, conn)
    assert [t["id"] for t in conn.send_result.call_args.args[1]["trips"]] == ["t1"]
    _run(ws.ws_trip, hass, conn, trip_id="t1")
    assert conn.send_result.call_args.args[1]["trip"]["store"] == "Lidl"
    conn.send_result.reset_mock()
    _run(ws.ws_trip, hass, conn, trip_id="brak")
    conn.send_result.assert_not_called()
    assert conn.send_error.call_args.kwargs["translation_key"] == "trip_gone"

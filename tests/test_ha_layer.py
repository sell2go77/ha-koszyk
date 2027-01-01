"""Home Assistant layer (services, coordinator) on fake Home Assistant modules."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from datetime import datetime
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from conftest import PKG_DIR


class HomeAssistantError(Exception):
    pass


class Unauthorized(HomeAssistantError):
    def __init__(self, context=None):
        super().__init__("Unauthorized")


@pytest.fixture
def ha(monkeypatch):
    """Returns (the __init__ module, the coordinator module) loaded from the real files."""
    for name in ("voluptuous", "homeassistant", "homeassistant.components", "homeassistant.components.frontend",
                 "homeassistant.components.http", "homeassistant.components.panel_custom", "homeassistant.config_entries", "homeassistant.const",
                 "homeassistant.core", "homeassistant.exceptions", "homeassistant.helpers",
                 "homeassistant.helpers.event", "homeassistant.util"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    sys.modules["homeassistant.core"].callback = lambda f: f
    sys.modules["homeassistant.exceptions"].HomeAssistantError = HomeAssistantError
    sys.modules["homeassistant.exceptions"].Unauthorized = Unauthorized
    for name in ("http", "websocket_api"):
        stub = ModuleType(f"koszyk_pure.{name}")
        stub.ReceiptUploadView = stub.async_register_websocket = MagicMock()
        monkeypatch.setitem(sys.modules, stub.__name__, stub)

    def load(file, name):
        spec = importlib.util.spec_from_file_location(f"koszyk_pure.{name}", PKG_DIR / file)
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        return module

    coordinator = load("coordinator.py", "coordinator")
    return load("__init__.py", "ha_init"), coordinator


def _call_service(init, service, *, user_id, is_admin=False, admin_only=True):
    coord = SimpleNamespace(settings={"settings_admin_only": admin_only},
                            async_recategorize=AsyncMock(return_value=3), async_reload=AsyncMock())
    hass = MagicMock()
    hass.data = {"koszyk": {"coordinator": coord}}
    hass.auth.async_get_user = AsyncMock(return_value=SimpleNamespace(is_admin=is_admin, name="x"))
    init._register_services(hass)
    handlers = {c.args[1]: c.args[2] for c in hass.services.async_register.call_args_list}
    call = SimpleNamespace(data={"include_ai": False}, context=SimpleNamespace(user_id=user_id))
    target = getattr(coord, f"async_{service}")
    return lambda: asyncio.run(handlers[service](call)), target


@pytest.mark.parametrize("service", ["recategorize", "reload"])
def test_admin_services_reject_regular_user(ha, service):
    run, target = _call_service(ha[0], service, user_id="u1")
    with pytest.raises(Unauthorized):
        run()
    target.assert_not_awaited()


@pytest.mark.parametrize("service", ["recategorize", "reload"])
@pytest.mark.parametrize("who", [{"user_id": "u1", "is_admin": True}, {"user_id": None}])
def test_admin_services_allow_admin_and_automation(ha, service, who):
    run, target = _call_service(ha[0], service, **who)
    run()
    target.assert_awaited_once()


def test_recategorize_open_when_admin_only_off(ha):
    run, target = _call_service(ha[0], "recategorize", user_id="u1", admin_only=False)
    run()
    target.assert_awaited_once()


def test_simultaneous_receipts_keep_both_files(ha, tmp_path):
    _, mod = ha
    mod.dt_util.now = lambda: datetime(2026, 12, 30, 12, 0)

    async def scenario():
        async def executor(func, *args):
            await asyncio.sleep(0)  # the second upload comes in before the first one is saved in the state
            return func(*args)

        c = SimpleNamespace(state={"receipts": []}, receipts_dir=tmp_path,
                            hass=SimpleNamespace(async_add_executor_job=executor), _async_start_receipt=AsyncMock())
        upload = mod.KoszykCoordinator.async_receipt_uploaded
        return await asyncio.gather(upload(c, b"A", "jpg", "image/jpeg"), upload(c, b"B", "jpg", "image/jpeg"))

    ids = asyncio.run(scenario())
    assert ids[0] != ids[1]
    assert sorted(p.read_bytes() for p in tmp_path.iterdir()) == [b"A", b"B"]


def test_row_limit_on_add_and_preview(ha):
    _, mod = ha
    text = ",".join(f"rzecz{i}" for i in range(501))
    c = SimpleNamespace(lang="pl", async_mutate=AsyncMock(), ai_status=lambda: {"paste": False, "available": False})
    cls = mod.KoszykCoordinator
    c._async_add_parsed = lambda *a, **k: cls._async_add_parsed(c, *a, **k)
    with pytest.raises(mod.KoszykError, match="501"):
        asyncio.run(cls.async_add_text(c, text, added_by=None))
    c.async_mutate.assert_not_awaited()
    with pytest.raises(mod.KoszykError, match="501"):
        asyncio.run(cls.async_preview(c, text.replace(",", "\n"), False))
    mod._check_row_limit([None] * 500)


def test_same_client_op_runs_once_even_when_concurrent(ha):
    _, mod = ha
    from collections import OrderedDict
    c, calls = SimpleNamespace(_client_ops=OrderedDict()), []

    async def factory():
        calls.append(1)
        await asyncio.sleep(0.01)
        if len(calls) == 1:
            raise mod.KoszykError("undo_expired")
        return {"n": len(calls)}

    async def scenario():
        once = lambda: mod.KoszykCoordinator.async_once(c, "op1", factory)  # noqa: E731
        failed = await asyncio.gather(once(), once(), return_exceptions=True)
        return failed, await asyncio.gather(once(), once()), await once()

    failed, ok, later = asyncio.run(scenario())
    assert all(isinstance(f, mod.KoszykError) for f in failed)  # an error does not block a retry
    assert ok == [{"n": 2}, {"n": 2}] and later == {"n": 2} and len(calls) == 2


def test_picked_product_name_is_not_parsed(ha):
    _, mod = ha
    products = [{"id": "p1", "name": n, "name_norm": mod.norm_name(n)} for n in ("woda 1,5 l", "ser żółty, plastry", "7 days croissant")]
    c = SimpleNamespace(state={"products": products}, _async_add_parsed=AsyncMock(side_effect=lambda parsed, **k: parsed))
    add = mod.KoszykCoordinator.async_add_text
    for p in products:
        rows = asyncio.run(add(c, p["name"], added_by=None, from_catalog=True))
        assert [(r.name, r.qty) for r in rows] == [(p["name"], None)]
    assert asyncio.run(add(c, "woda 1,5 l", added_by=None))[0].qty == 1.5  # typed by hand: as before


@pytest.mark.parametrize(("created", "expected"), [(True, "EUR"), (False, "PLN")])
def test_currency_comes_from_ha_only_on_a_new_install(ha, created, expected):
    async def executor(func, *args):
        return func(*args)

    _, mod = ha
    result = SimpleNamespace(state={"settings": {"currency": "PLN"}, "categories": []}, created=created, corrupt_file=None, migrated_from=None, recovered_from=None)
    hass = SimpleNamespace(async_add_executor_job=executor, config=SimpleNamespace(currency="EUR", language="en"))
    c = MagicMock(hass=hass, store=SimpleNamespace(load=lambda now: result, save=lambda *a: None))
    try:
        asyncio.run(mod.KoszykCoordinator.async_load(c))
    except TypeError:
        pass  # the rest of the startup (background tasks) is not needed here
    assert c.state["settings"]["currency"] == expected


def test_sidebar_page_added_once_hidden_and_shown_again(ha):
    init, _ = ha
    init.async_register_panel = AsyncMock()
    init.async_panel_exists, init.async_remove_panel = MagicMock(return_value=False), MagicMock()
    hass = SimpleNamespace(data={"koszyk": {"card_url": "/card.js?v=1"}}, config=SimpleNamespace(language="pl"))
    sync = lambda show: asyncio.run(init._async_sync_panel(hass, show))  # noqa: E731

    sync(False)
    init.async_remove_panel.assert_not_called()
    sync(True), sync(True)
    init.async_register_panel.assert_awaited_once()
    args, kwargs = init.async_register_panel.await_args
    assert args[1:] == ("koszyk", "koszyk-panel") and (kwargs["sidebar_title"], kwargs["module_url"]) == ("Zakupy", "/card.js?v=1")
    sync(False)
    init.async_remove_panel.assert_called_once_with(hass, "koszyk")
    hass.config.language = "de"
    sync(True)
    assert init.async_register_panel.await_args.kwargs["sidebar_title"] == "Shopping"


def test_sidebar_page_does_not_replace_a_foreign_one(ha):
    init, _ = ha
    init.async_register_panel = AsyncMock()
    init.async_panel_exists, init.async_remove_panel = MagicMock(return_value=True), MagicMock()
    hass = SimpleNamespace(data={"koszyk": {"card_url": "x"}}, config=SimpleNamespace(language="en"))
    asyncio.run(init._async_sync_panel(hass, True))
    asyncio.run(init._async_sync_panel(hass, False))
    init.async_register_panel.assert_not_awaited()
    init.async_remove_panel.assert_not_called()

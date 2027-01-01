"""Koszyk: a shopping list with categories, product memory and prices (Home Assistant integration)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv

from . import core, messages
from .const import CARD_FILENAME, DOMAIN, QTY_MAX, STATIC_URL, UNITS, VERSION
from .coordinator import KoszykCoordinator, KoszykError
from .http import ReceiptUploadView
from .parser import ParsedItem
from .websocket_api import async_register_websocket

_LOGGER = logging.getLogger("custom_components.koszyk")

PLATFORMS: list[Platform] = [Platform.TODO, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_SCHEMAS: dict[str, vol.Schema] = {
    "add_item": vol.Schema({
        vol.Required("name"): vol.All(cv.string, vol.Length(min=1, max=100)),
        vol.Optional("qty"): vol.All(vol.Coerce(float), vol.Range(min=0.001, max=QTY_MAX)),
        vol.Optional("unit"): vol.In(UNITS),
        vol.Optional("note"): vol.All(cv.string, vol.Length(max=200)),
        vol.Optional("category_id"): cv.string,
        vol.Optional("added_by"): cv.string,
    }),
    "import_text": vol.Schema({
        vol.Required("text"): vol.All(cv.string, vol.Length(min=1, max=20000)),
        vol.Optional("use_ai"): cv.boolean,
        vol.Optional("added_by"): cv.string,
    }),
    "mark_bought": vol.Schema({vol.Optional("name"): cv.string, vol.Optional("item_id"): cv.string}),
    "finish_shopping": vol.Schema({vol.Optional("store"): cv.string}),
    "recategorize": vol.Schema({vol.Optional("include_ai", default=True): cv.boolean}),
    "reload": vol.Schema({}),
    "import_receipt": vol.Schema({vol.Required("media_content_id"): vol.All(cv.string, vol.Match(r"^media-source://"))}),
}


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """One-time registrations: the card file, websocket commands and the receipt upload."""
    hass.data.setdefault(DOMAIN, {})
    card = Path(__file__).parent / "frontend" / CARD_FILENAME
    url = f"{STATIC_URL}/{CARD_FILENAME}"
    app_dir = Path(__file__).parent / "frontend" / "app"  # "Koszyk offline" (PWA); files only, no data
    await hass.http.async_register_static_paths([
        StaticPathConfig(url, str(card), cache_headers=False),
        StaticPathConfig(f"{STATIC_URL}/app", str(app_dir), cache_headers=False),
    ])
    mtime = int(await hass.async_add_executor_job(lambda: card.stat().st_mtime))
    add_extra_js_url(hass, f"{url}?v={VERSION}-{mtime}")
    async_register_websocket(hass)
    hass.http.register_view(ReceiptUploadView())
    return True


async def _user_name(hass: HomeAssistant, call: ServiceCall) -> str | None:
    if call.data.get("added_by"):
        return str(call.data["added_by"])
    if call.context.user_id:
        user = await hass.auth.async_get_user(call.context.user_id)
        return user.name if user else None
    return None


async def _require_admin(hass: HomeAssistant, call: ServiceCall) -> None:
    """Calls without a user (automations) are allowed, as in Home Assistant admin services."""
    if call.context.user_id is None:
        return
    user = await hass.auth.async_get_user(call.context.user_id)
    if user is None or not user.is_admin:
        raise Unauthorized(context=call.context)


def _text(hass: HomeAssistant, key: str) -> str:
    return messages.text(key, messages.language(hass.config.language))


def _coordinator(hass: HomeAssistant) -> KoszykCoordinator:
    coordinator = hass.data.get(DOMAIN, {}).get("coordinator")
    if coordinator is None:
        raise HomeAssistantError(_text(hass, "not_configured"))
    return coordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = KoszykCoordinator(hass, entry)
    await coordinator.async_load()
    hass.data[DOMAIN]["coordinator"] = coordinator

    async def _on_stop(_event: Event) -> None:
        await coordinator.async_flush()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services(hass)

    source = entry.data.get("import_from")
    if source and not entry.data.get("imported"):
        try:
            count = await coordinator.async_import_from_todo(source)
            _LOGGER.info("Imported %s items from %s", count, source)
        except (HomeAssistantError, KoszykError) as err:
            _LOGGER.warning("Import from %s failed: %s", source, err)
        hass.config_entries.async_update_entry(entry, data={**entry.data, "imported": True})
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator: KoszykCoordinator = hass.data[DOMAIN].pop("coordinator")
        await coordinator.async_unload()
        for service in SERVICE_SCHEMAS:
            hass.services.async_remove(DOMAIN, service)
    return unloaded


def _register_services(hass: HomeAssistant) -> None:
    async def add_item(call: ServiceCall) -> ServiceResponse:
        c = _coordinator(hass)
        parsed = ParsedItem(name=call.data["name"], qty=call.data.get("qty"), unit=call.data.get("unit"), note=call.data.get("note"))
        if parsed.qty is not None and parsed.unit is None:
            parsed.unit, parsed.unit_implicit = "szt", True
        cats = [(call.data["category_id"], "user")] if call.data.get("category_id") else None
        result = await c._async_add_parsed([parsed], added_by=await _user_name(hass, call), categories=cats)
        return {"outcomes": result["outcomes"]}

    async def import_text(call: ServiceCall) -> ServiceResponse:
        try:
            result = await _coordinator(hass).async_import_text_service(
                call.data["text"], use_ai=call.data.get("use_ai"), added_by=await _user_name(hass, call)
            )
        except KoszykError as err:
            raise HomeAssistantError(err.text(messages.language(hass.config.language))) from err
        return {"outcomes": result["outcomes"], "mode": result["mode"]}

    async def mark_bought(call: ServiceCall) -> ServiceResponse:
        c = _coordinator(hass)
        item_id = call.data.get("item_id")
        if not item_id and call.data.get("name"):
            item_id = core.find_todo(c.state, call.data["name"])
        if not item_id:
            raise HomeAssistantError(_text(hass, "not_on_list"))
        await c.async_set_bought(item_id, True, by=await _user_name(hass, call))
        return {"item_id": item_id}

    async def finish_shopping(call: ServiceCall) -> ServiceResponse:
        try:
            return await _coordinator(hass).async_finish(call.data.get("store"))
        except KoszykError as err:
            raise HomeAssistantError(err.text(messages.language(hass.config.language))) from err

    async def recategorize(call: ServiceCall) -> ServiceResponse:
        c = _coordinator(hass)
        if c.settings.get("settings_admin_only"):
            await _require_admin(hass, call)
        return {"changed": await c.async_recategorize(call.data["include_ai"])}

    async def reload(call: ServiceCall) -> None:
        await _require_admin(hass, call)
        await _coordinator(hass).async_reload()

    async def import_receipt(call: ServiceCall) -> ServiceResponse:
        c = _coordinator(hass)
        if not c.ai_status()["receipt"]:
            raise HomeAssistantError(_text(hass, "no_ai_entity"))
        return {"receipt_id": await c.async_receipt_from_media(call.data["media_content_id"])}

    handlers = {
        "add_item": (add_item, SupportsResponse.OPTIONAL),
        "import_text": (import_text, SupportsResponse.OPTIONAL),
        "mark_bought": (mark_bought, SupportsResponse.OPTIONAL),
        "finish_shopping": (finish_shopping, SupportsResponse.OPTIONAL),
        "recategorize": (recategorize, SupportsResponse.OPTIONAL),
        "reload": (reload, SupportsResponse.NONE),
        "import_receipt": (import_receipt, SupportsResponse.OPTIONAL),
    }
    for name, (handler, supports) in handlers.items():
        hass.services.async_register(DOMAIN, name, handler, schema=SERVICE_SCHEMAS[name], supports_response=supports)

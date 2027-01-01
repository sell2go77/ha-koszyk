"""Setup in the UI: one instance, optional import from another list, settings."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN

_INT_FIELDS = {
    "ai_timeout_s": (5, 120),
    "recent_badge_days": (0, 60),
    "auto_finish_hours": (0, 72),
    "receipt_retention_days": (0, 365),
    "backup_keep": (1, 60),
}
_BOOL_FIELDS = ("sidebar_panel", "ai_enabled", "ai_paste_mode", "show_prices", "ask_price_on_buy", "settings_admin_only")
_ENTITY_FIELDS = ("ai_task_entity", "ai_receipt_entity")


class KoszykConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adding the Koszyk integration."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Koszyk", data={"import_from": user_input.get("import_from")})
        schema = vol.Schema({
            vol.Optional("import_from"): selector.EntitySelector(selector.EntitySelectorConfig(domain="todo")),
        })
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KoszykOptionsFlow()


class KoszykOptionsFlow(OptionsFlow):
    """Settings, stored in koszyk.json and not in the entry options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        coordinator = self.hass.data.get(DOMAIN, {}).get("coordinator")
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        current = coordinator.settings
        if user_input is not None:
            changes: dict[str, Any] = {k: bool(user_input.get(k, current[k])) for k in _BOOL_FIELDS}
            for key in _INT_FIELDS:
                changes[key] = int(user_input.get(key, current[key]))
            for key in _ENTITY_FIELDS:
                changes[key] = user_input.get(key) or None
            changes["sort_within_category"] = user_input.get("sort_within_category", current["sort_within_category"])
            changes["currency"] = str(user_input.get("currency") or "PLN").strip()[:5] or "PLN"
            await coordinator.async_update_settings(changes)
            return self.async_create_entry(data={})

        def number(key: str) -> selector.NumberSelector:
            low, high = _INT_FIELDS[key]
            return selector.NumberSelector(
                selector.NumberSelectorConfig(min=low, max=high, step=1, mode=selector.NumberSelectorMode.BOX)
            )

        ai_entity = selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
        schema = vol.Schema({
            vol.Required("sidebar_panel", default=current["sidebar_panel"]): bool,
            vol.Required("ai_enabled", default=current["ai_enabled"]): bool,
            vol.Optional("ai_task_entity", description={"suggested_value": current["ai_task_entity"]}): ai_entity,
            vol.Optional("ai_receipt_entity", description={"suggested_value": current["ai_receipt_entity"]}): ai_entity,
            vol.Required("ai_timeout_s", default=current["ai_timeout_s"]): number("ai_timeout_s"),
            vol.Required("ai_paste_mode", default=current["ai_paste_mode"]): bool,
            vol.Required("recent_badge_days", default=current["recent_badge_days"]): number("recent_badge_days"),
            vol.Required("sort_within_category", default=current["sort_within_category"]): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["alpha", "added"], translation_key="sort_within_category")
            ),
            vol.Required("show_prices", default=current["show_prices"]): bool,
            vol.Required("ask_price_on_buy", default=current["ask_price_on_buy"]): bool,
            vol.Required("auto_finish_hours", default=current["auto_finish_hours"]): number("auto_finish_hours"),
            vol.Required("currency", default=current["currency"]): str,
            vol.Required("receipt_retention_days", default=current["receipt_retention_days"]): number("receipt_retention_days"),
            vol.Required("backup_keep", default=current["backup_keep"]): number("backup_keep"),
            vol.Required("settings_admin_only", default=current["settings_admin_only"]): bool,
        })
        return self.async_show_form(step_id="init", data_schema=schema)

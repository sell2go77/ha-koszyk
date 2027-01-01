"""The todo.koszyk entity: Assist, automations and the mobile app see the list as a regular to-do list."""

from __future__ import annotations

import re

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import core
from .const import DOMAIN, NAME_MAX_LEN, STATUS_BOUGHT
from .coordinator import KoszykCoordinator
from .parser import ParsedItem, parse_item

_SUMMARY_RE = re.compile(r"^(.*\S)\s*\(([^()]+)\)$")


def item_summary(item: dict, lang: str = "pl") -> str:
    """"name (quantity unit)"."""
    if item.get("qty") is None:
        return item["name"]
    qty, unit = str(item["qty"]), item.get("unit") or "szt"
    if lang == "pl":
        qty = qty.replace(".", ",")
    else:
        unit = {"szt": "pcs", "opak": "pack"}.get(unit, unit)
    return f"{item['name']} ({qty} {unit})"


def parse_summary(text: str) -> ParsedItem | None:
    """Reverse of `item_summary`: "mleko (3 szt)" is a quantity, and "mleko (bez laktozy)" stays a note."""
    if match := _SUMMARY_RE.match(text.strip()):
        amount = parse_item(f"{match[2]} produkt")
        if amount and amount.name == "produkt" and amount.qty is not None:
            amount.name, amount.source_text = match[1][:NAME_MAX_LEN], text
            return amount
    return parse_item(text)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([KoszykTodoList(hass.data[DOMAIN]["coordinator"], entry)])


class KoszykTodoList(TodoListEntity):
    _attr_has_entity_name = False
    _attr_name = "Koszyk"
    _attr_icon = "mdi:cart"
    _attr_should_poll = False
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, coordinator: KoszykCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_todo"
        self._attr_todo_items = self._build_items()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.coordinator.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self._attr_todo_items = self._build_items()
        self.async_write_ha_state()

    def _build_items(self) -> list[TodoItem]:
        order = {c["id"]: c.get("order", 999) for c in self.coordinator.state["categories"]}
        items = sorted(
            self.coordinator.state["items"],
            key=lambda i: (i["status"] == STATUS_BOUGHT, order.get(i["category_id"], 999), i["name"].lower()),
        )
        return [
            TodoItem(
                summary=item_summary(i, self.coordinator.lang),
                uid=i["id"],
                status=TodoItemStatus.COMPLETED if i["status"] == STATUS_BOUGHT else TodoItemStatus.NEEDS_ACTION,
                description=i.get("note"),
            )
            for i in items
        ]

    async def _user(self) -> str | None:
        if self._context and self._context.user_id:
            user = await self.hass.auth.async_get_user(self._context.user_id)
            return user.name if user else None
        return None

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Assist ("add milk to the Koszyk list") -> parser + categorisation."""
        parsed = parse_summary(item.summary or "")
        if parsed is None:
            return
        if item.description and not parsed.note:
            parsed.note = item.description
        result = await self.coordinator._async_add_parsed([parsed], added_by=await self._user())
        if item.status == TodoItemStatus.COMPLETED:
            for outcome in result["outcomes"]:
                await self.coordinator.async_set_bought(outcome["item_id"], True, by=await self._user())

    async def async_update_todo_item(self, item: TodoItem) -> None:
        current = core.get_item(self.coordinator.state, item.uid or "")
        if current is None:
            return
        changes: dict = {}
        if item.summary is not None and item.summary != item_summary(current, self.coordinator.lang):
            parsed = parse_summary(item.summary)
            if parsed:
                changes.update(name=parsed.name, qty=parsed.qty, unit=parsed.unit)
        if item.description != current.get("note"):
            changes["note"] = item.description
        if changes:
            await self.coordinator.async_update(current["id"], changes)
        want_bought = item.status == TodoItemStatus.COMPLETED
        if item.status is not None and want_bought != (current["status"] == STATUS_BOUGHT):
            await self.coordinator.async_set_bought(current["id"], want_bought, by=await self._user())

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        for uid in uids:
            if core.get_item(self.coordinator.state, uid):
                await self.coordinator.async_delete(uid)

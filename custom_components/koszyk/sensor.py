"""Sensor: number of products to buy."""

from __future__ import annotations

from collections import Counter
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .categories_default import category_translations
from .const import DOMAIN, STATUS_TODO
from .coordinator import KoszykCoordinator

NAMES_IN_ATTRIBUTE_MAX = 100


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: KoszykCoordinator = hass.data[DOMAIN]["coordinator"]
    async_add_entities([ToBuySensor(coordinator, entry)])


class _Base(SensorEntity):
    _attr_has_entity_name = False
    _attr_should_poll = False
    key = ""

    def __init__(self, coordinator: KoszykCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_{self.key}"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.coordinator.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class ToBuySensor(_Base):
    key = "do_kupienia"
    _attr_icon = "mdi:cart-outline"

    def __init__(self, coordinator: KoszykCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        polish = coordinator.lang == "pl"
        self._attr_name = "Koszyk do kupienia" if polish else "Koszyk to buy"
        self._attr_native_unit_of_measurement = "szt." if polish else "pcs"

    @property
    def native_value(self) -> int:
        return sum(1 for i in self.coordinator.state["items"] if i["status"] == STATUS_TODO)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        todo = [i for i in self.coordinator.state["items"] if i["status"] == STATUS_TODO]
        polish = self.coordinator.lang == "pl"
        names = {c["id"]: c["name"] if polish else category_translations(c).get("en", c["name"]) for c in self.coordinator.state["categories"]}
        per_category = Counter(names.get(i["category_id"], i["category_id"]) for i in todo)
        return {
            "kategorie" if polish else "categories": dict(per_category),
            "produkty" if polish else "products": [i["name"] for i in todo][:NAMES_IN_ATTRIBUTE_MAX],
        }

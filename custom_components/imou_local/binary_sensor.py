"""Six event-driven detection sensors."""
from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [DetectionSensor(entry, kind, lens)
         for kind in ("human", "vehicle") for lens in ("fixed", "pt", "all")] + [ConnectionSensor(entry)]
    )


class DetectionSensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, kind, lens):
        self.runtime = entry.runtime_data
        self.kind = kind
        self.lens = lens
        self._attr_unique_id = f"{entry.entry_id}_{kind}_{lens}"
        self._attr_name = f"{'Human' if kind == 'human' else 'Vehicle'} detected ({ {'fixed':'Fixed','pt':'PT','all':'Both lenses'}[lens] })"
        self._attr_device_class = BinarySensorDeviceClass.OCCUPANCY if kind == "human" else BinarySensorDeviceClass.MOTION
        self._attr_icon = "mdi:account" if kind == "human" else "mdi:car"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Imou Cruiser Dual (Local)",
            manufacturer="Imou", model="Cruiser Dual 6MP"
        )

    @property
    def available(self):
        return self.runtime.state.connected

    @property
    def is_on(self):
        return self.runtime.state.get(self.kind, self.lens)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.runtime.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.runtime.listeners.discard(self.async_write_ha_state))


class ConnectionSensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Event connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry):
        self.runtime = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_event_connection"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Imou Cruiser Dual (Local)",
            manufacturer="Imou", model="Cruiser Dual 6MP"
        )

    @property
    def is_on(self):
        return self.runtime.state.connected

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.runtime.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.runtime.listeners.discard(self.async_write_ha_state))

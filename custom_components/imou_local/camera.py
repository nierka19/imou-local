"""Separate on-demand RTSP camera entities."""
from urllib.parse import quote

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([LensCamera(entry, "pt", 1), LensCamera(entry, "fixed", 2)])


class LensCamera(Camera):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, entry, lens, channel):
        super().__init__()
        self.entry = entry
        self.channel = channel
        self.lens = lens
        self._attr_name = "PT lens" if lens == "pt" else "Fixed lens"
        self._attr_unique_id = f"{entry.entry_id}_camera_{lens}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Imou Cruiser Dual (Local)",
            manufacturer="Imou", model="Cruiser Dual 6MP"
        )

    @property
    def use_stream_for_stills(self):
        return True

    async def stream_source(self):
        host = self.entry.data[CONF_HOST]
        password = quote(self.entry.data[CONF_PASSWORD], safe="")
        quality = self.entry.options.get(f"{self.lens}_stream", "sub")
        subtype = 0 if quality == "main" else 1
        return f"rtsp://admin:{password}@{host}:554/cam/realmonitor?channel={self.channel}&subtype={subtype}"

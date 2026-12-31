"""Imou camera one-shot control buttons."""
from homeassistant.components.button import ButtonEntity
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .controls import perform
from .protocol import ProtocolError

ACTIONS = (
    ("led_on", "Spotlight on", "mdi:lightbulb-on"),
    ("led_off", "Spotlight off", "mdi:lightbulb-off"),
    ("siren_pulse", "Siren test (1.5 s)", "mdi:bullhorn"),
    ("siren_off", "Siren stop", "mdi:bullhorn-outline"),
    ("Left", "PTZ left", "mdi:arrow-left"),
    ("Right", "PTZ right", "mdi:arrow-right"),
    ("Up", "PTZ up", "mdi:arrow-up"),
    ("Down", "PTZ down", "mdi:arrow-down"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(ControlButton(entry, *action) for action in ACTIONS)


class ControlButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry, action, name, icon):
        self.entry = entry
        self.action = action
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_control_{action.lower()}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Imou Cruiser Dual (Local)",
            manufacturer="Imou", model="Cruiser Dual 6MP"
        )

    async def async_press(self):
        try:
            await perform(self.entry.runtime_data, self.action,
                          self.entry.data[CONF_HOST], self.entry.data[CONF_PASSWORD])
        except ProtocolError as exc:
            raise HomeAssistantError(str(exc)) from None
        except Exception:
            raise HomeAssistantError("Camera control failed; check camera in Imou Life") from None

"""Local push detection for Imou Cruiser Dual."""
import asyncio
import logging

from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry

from .protocol import Client, AuthError
from .state import DetectionState

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.CAMERA]


class Runtime:
    def __init__(self, entry):
        self.entry = entry
        self.state = DetectionState()
        self.listeners = set()
        self.control_lock = asyncio.Lock()
        self.task = None

    def notify(self):
        for callback in tuple(self.listeners):
            callback()

    def on_event(self, event):
        if self.state.event(event):
            self.notify()

    async def run(self):
        delay = 5
        while True:
            client = Client(self.entry.data[CONF_HOST], self.entry.data[CONF_PASSWORD], self.on_event)
            try:
                await client.connect()
                self.state.reset(False)
                await client.subscribe()
                self.state.connected = True
                self.notify()
                delay = 5
                await client.wait()
            except AuthError:
                _LOGGER.warning("Imou Local camera authentication failed; reconfigure credentials")
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _LOGGER.debug("Imou Local connection ended (%s); reconnecting", type(exc).__name__)
            finally:
                self.state.reset(False)
                self.notify()
                await client.close()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    runtime = Runtime(entry)
    entry.runtime_data = runtime
    entry.async_on_unload(entry.add_update_listener(async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    runtime.task = entry.async_create_background_task(hass, runtime.run(), "imou_local_stream")
    return True


async def async_options_updated(hass: HomeAssistant, entry: ConfigEntry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    task = entry.runtime_data.task
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return True


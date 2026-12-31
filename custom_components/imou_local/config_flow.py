"""UI configuration; credentials never leave the local HA instance."""
import ipaddress
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers import selector

from .const import DOMAIN
from .protocol import AuthError, Client

NETWORKS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


class ImouConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry):
        return ImouOptionsFlow()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                address = ipaddress.IPv4Address(user_input[CONF_HOST].strip())
                if not any(address in n for n in NETWORKS):
                    raise ValueError
                host = str(address)
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                client = Client(host, user_input[CONF_PASSWORD])
                try:
                    await client.connect()
                    await client.subscribe()
                except AuthError:
                    errors["base"] = "invalid_auth"
                except Exception:
                    errors["base"] = "cannot_connect"
                finally:
                    await client.close(graceful=True)
                if not errors:
                    return self.async_create_entry(
                        title="Imou Cruiser Dual", data={CONF_HOST: host, CONF_PASSWORD: user_input[CONF_PASSWORD]})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PASSWORD): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
            }), errors=errors)



class ImouOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required("pt_stream", default=options.get("pt_stream", "sub")): vol.In(["main", "sub"]),
                vol.Required("fixed_stream", default=options.get("fixed_stream", "sub")): vol.In(["main", "sub"]),
            }),
        )

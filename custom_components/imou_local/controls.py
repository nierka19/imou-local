"""Explicit bounded camera controls, no state or automatic activation."""
import asyncio
import logging

_LOGGER = logging.getLogger(__name__)

from .protocol import Client, ProtocolError


def coax_params(kind, on):
    return {"channel": 0, "info": [{"Type": kind, "IO": 1 if on else 2, "TriggerMode": 2}]}


async def checked(client, method, params, object_id=None):
    response = await client.rpc(method, params, object_id=object_id, timeout=3)
    if response.get("result") is not True:
        raise ProtocolError("Camera rejected command")
    return response


async def pulse(client, method, start, stop, duration, object_id=None, stop_method=None):
    # Always send stop even when the start response was lost.
    try:
        await checked(client, method, start, object_id)
        if duration == 30:
            _LOGGER.warning("Siren diagnostic: ON acknowledged; waiting 30s")
        await asyncio.sleep(duration)
    finally:
        try:
            await checked(client, stop_method or method, stop, object_id)
            if duration == 30:
                _LOGGER.warning("Siren diagnostic: OFF acknowledged")
        except Exception:
            raise ProtocolError("Stop not acknowledged; use Imou Life to stop manually") from None


async def perform(runtime, action, host, password):
    if action == "siren_off":
        client = Client(host, password)
        try:
            await client.connect()
            await checked(client, "CoaxialControlIO.control", coax_params(2, False))
        finally:
            await client.close(graceful=True)
        return
    if runtime.control_lock.locked():
        raise ProtocolError("Another control is in progress; wait and try again")
    async with runtime.control_lock:
        client = Client(host, password)
        try:
            await client.connect()
            if action == "led_on":
                await checked(client, "CoaxialControlIO.control", coax_params(1, True))
            elif action == "led_off":
                await checked(client, "CoaxialControlIO.control", coax_params(1, False))
            elif action == "siren_off":
                await checked(client, "CoaxialControlIO.control", coax_params(2, False))
            elif action == "siren_pulse":
                _LOGGER.warning("Siren diagnostic: sending OFF preflight")
                await checked(client, "CoaxialControlIO.control", coax_params(2, False))
                _LOGGER.warning("Siren diagnostic: OFF preflight acknowledged; sending ON")
                await pulse(client, "CoaxialControlIO.control", coax_params(2, True),
                            coax_params(2, False), 30)
            elif action in ("Left", "Right", "Up", "Down"):
                r = await client.rpc("ptz.factory.instance", {"channel": 0}, timeout=3)
                handle = r.get("result")
                if type(handle) is not int or handle < 0:
                    raise ProtocolError("Invalid PTZ handle")
                params = {"code": action, "arg1": 0, "arg2": 1, "arg3": 0}
                await pulse(client, "ptz.start", params, params, 0.35, handle, "ptz.stop")
            else:
                raise ProtocolError("Unknown action")
        finally:
            await client.close(graceful=True)

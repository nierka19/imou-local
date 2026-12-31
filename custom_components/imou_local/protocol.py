"""Minimal event-stream and restricted control client for the tested Imou dual camera."""
import asyncio
import hashlib
import json
import logging
import re
import struct

from .const import PORT

_LOG = logging.getLogger(__name__)
MAX_FRAME = 4 * 1024 * 1024
MAX_PENDING = 8
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
ALLOWED = {"eventManager.attach", "eventManager.detach", "global.keepAlive", "global.logout"}


class ProtocolError(Exception):
    pass


class AuthError(ProtocolError):
    pass


def digest(user, realm, random, password):
    def md5_hex(s):
        return hashlib.md5(s.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
    a = md5_hex(f"{user}:{realm}:{password}")
    d = hashlib.md5(password.encode("utf-8"), usedforsecurity=False).digest()
    short = "".join(ALPHABET[(d[i] + d[i+1]) % 62] for i in range(0, 16, 2))
    return md5_hex(f"{user}:{random}:{a}") + md5_hex(f"{user}:{random}:{short}")


def login_frame(body, second=False):
    h = bytearray(32)
    h[:4] = bytes([0xa0, 5, 0, 0x60])
    struct.pack_into("<I", h, 4, len(body))
    h[24:32] = bytes([1, 2, 0, 8, 0, 0, 0xa1, 0xaa] if second else
                     [1, 2, 0, 1, 0x3c, 0, 0xa1, 0xaa])
    return bytes(h) + body


def allowed_command(method, params, object_id):
    if method in ALLOWED:
        return object_id is None
    if method == "CoaxialControlIO.control":
        return object_id is None and any(
            params == {"channel": 0, "info": [{"Type": kind, "IO": io, "TriggerMode": 2}]}
            for kind in (1, 2) for io in (1, 2)
        )
    if method == "ptz.factory.instance":
        return object_id is None and params == {"channel": 0}
    if method in ("ptz.start", "ptz.stop"):
        return type(object_id) is int and object_id >= 0 and any(
            params == {"code": direction, "arg1": 0, "arg2": 1, "arg3": 0}
            for direction in ("Left", "Right", "Up", "Down")
        )
    return False


def rpc_frame(method, params, request, session, object_id=None):
    if not allowed_command(method, params, object_id):
        raise ProtocolError("Method or parameters not allowed")
    payload = {"method": method, "params": params, "id": request, "session": session}
    if object_id is not None:
        payload["object"] = object_id
    body = json.dumps(payload, separators=(",", ":")).encode() + b"\n\0"
    h = bytearray(32)
    h[0] = 0xf6
    for offset, value in ((4, len(body)), (8, request << 8), (16, len(body)), (24, session)):
        struct.pack_into("<I", h, offset, value)
    return bytes(h) + body


class Client:
    def __init__(self, host, password, on_event=lambda _: None):
        self.host = host
        self.password = password
        self.on_event = on_event
        self.reader = self.writer = self.task = None
        self.session = self.seq = 0
        self.sid = None
        self.futures = {}
        self.fragments = {}

    async def _send(self, frame):
        self.writer.write(frame)
        await asyncio.wait_for(self.writer.drain(), 5)

    async def _frame(self):
        h = await self.reader.readexactly(32)
        size = struct.unpack_from("<I", h, 4)[0]
        if size > MAX_FRAME:
            raise ProtocolError("Oversize response")
        return h, await self.reader.readexactly(size)

    async def connect(self):
        self.reader, self.writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, PORT), 5)
        await self._send(login_frame(b""))
        h, body = await asyncio.wait_for(self._frame(), 12)
        if h[0] != 0xb0 or h[8:10] != bytes([1, 14]):
            raise ProtocolError("Unexpected camera challenge")
        t = body.decode("utf-8", "replace")
        realm = re.search(r"(?m)^Realm:([^\r\n]+)", t)
        nonce = re.search(r"(?m)^Random:([^\r\n]+)", t)
        if not realm or not nonce:
            raise ProtocolError("Invalid camera challenge")
        response = digest("admin", realm[1], nonce[1], self.password)
        await self._send(login_frame(("admin&&" + response).encode(), True))
        h, _ = await asyncio.wait_for(self._frame(), 12)
        if h[0] != 0xb0 or h[8] != 0:
            raise AuthError("Camera rejected credentials")
        self.session = struct.unpack_from("<I", h, 16)[0]
        if not self.session:
            raise ProtocolError("No session")
        self.task = asyncio.create_task(self._read_loop())

    async def _read_loop(self):
        try:
            while True:
                h, data = await self._frame()
                if h[0] != 0xf6:
                    continue
                key = struct.unpack_from("<I", h, 8)[0]
                total = max(struct.unpack_from("<I", h, 16)[0], len(data))
                if total > MAX_FRAME:
                    raise ProtocolError("Oversize message")
                if key not in self.fragments:
                    if len(self.fragments) >= MAX_PENDING:
                        raise ProtocolError("Too many incomplete messages")
                    self.fragments[key] = (bytearray(), total)
                buf, expected = self.fragments[key]
                buf.extend(data)
                if len(buf) > MAX_FRAME:
                    raise ProtocolError("Oversize buffered message")
                if len(buf) < expected:
                    continue
                del self.fragments[key]
                msg = json.loads(bytes(buf).rstrip(b"\0\r\n"))
                if not isinstance(msg, dict):
                    continue
                if msg.get("method") == "client.notifyEventStream":
                    params = msg.get("params")
                    if isinstance(params, dict):
                        for event in params.get("eventList") or []:
                            if isinstance(event, dict):
                                self.on_event(event)
                    continue
                ident = msg.get("id")
                if isinstance(ident, int):
                    future = self.futures.get(ident)
                    if future is not None and not future.done():
                        future.set_result(msg)
        finally:
            for future in self.futures.values():
                if not future.done():
                    future.set_exception(ProtocolError("Event connection closed"))

    async def rpc(self, method, params=None, object_id=None, timeout=12):
        self.seq = (self.seq % 0xfffffe) + 1
        ident = self.seq
        f = asyncio.get_running_loop().create_future()
        self.futures[ident] = f
        try:
            await self._send(rpc_frame(method, params, ident, self.session, object_id))
            return await asyncio.wait_for(f, timeout)
        finally:
            self.futures.pop(ident, None)
            if not f.done():
                f.cancel()
            elif not f.cancelled():
                f.exception()

    async def subscribe(self):
        r = await self.rpc("eventManager.attach", {"codes": ["All"]})
        if r.get("result") is not True:
            raise ProtocolError("Subscription rejected")
        self.sid = (r.get("params") or {}).get("SID")

    async def keepalive(self):
        r = await self.rpc("global.keepAlive", {"timeout": 60, "active": True})
        if r.get("result") is not True:
            raise ProtocolError("Heartbeat rejected")

    async def wait(self):
        while True:
            done, _ = await asyncio.wait({self.task}, timeout=20)
            if done:
                await self.task
                raise ProtocolError("Stream closed")
            await self.keepalive()

    async def close(self, graceful=False):
        if graceful and self.task is not None and not self.task.done():
            try:
                if self.sid is not None:
                    await asyncio.wait_for(self.rpc("eventManager.detach", {"SID": self.sid}), 2)
                await asyncio.wait_for(self.rpc("global.logout"), 2)
            except Exception:
                pass
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self.writer is not None:
            self.writer.close()
            try:
                await asyncio.wait_for(self.writer.wait_closed(), 2)
            except Exception:
                pass


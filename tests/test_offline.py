"""Test protocol frames and detection without HA or a camera."""
import json
from unittest.mock import AsyncMock
import pathlib
import struct
import sys
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "imou_local"
pkg = types.ModuleType("imou_local")
pkg.__path__ = [str(ROOT)]
sys.modules["imou_local"] = pkg
from imou_local.state import DetectionState
from imou_local.protocol import digest, login_frame, rpc_frame, ProtocolError
from imou_local.controls import coax_params, pulse

class TestDetection(unittest.TestCase):
    def setUp(self):
        self.s = DetectionState()
        self.s.reset(True)

    def event(self, code, index, action):
        return self.s.event({"Code": "Intelligent", "Action": action, "Index": index,
                             "Data": {"event": code, "outputData": {}}})

    def test_human_dual(self):
        self.assertIsNone(self.s.get("human", "all"))
        self.assertTrue(self.event("336700", 1, "Start"))
        self.assertTrue(self.s.get("human", "fixed"))
        self.assertTrue(self.s.get("human", "all"))
        self.assertFalse(self.event("336700", 1, "Start"))
        self.assertTrue(self.event("336700", 0, "Start"))
        self.assertTrue(self.event("336700", 0, "Stop"))
        self.assertTrue(self.s.get("human", "all"))
        self.assertTrue(self.event("336700", 1, "Stop"))
        self.assertFalse(self.s.get("human", "all"))

    def test_vehicle_independent(self):
        self.event("336900", 1, "Start")
        self.event("336700", 0, "Start")
        self.event("336900", 0, "Start")
        self.event("336900", 0, "Stop")
        self.event("336900", 1, "Stop")
        self.assertFalse(self.s.get("vehicle", "all"))
        self.assertTrue(self.s.get("human", "all"))
        self.s.reset(False)
        self.assertIsNone(self.s.get("human", "all"))
        self.assertFalse(self.s.connected)

    def test_unknown_ignored(self):
        for code, index, action in [("1", 0, "Start"), ("336700", 2, "Start"), ("336700", 0, "Pulse")]:
            self.assertFalse(self.event(code, index, action))

    def test_read_only_frames(self):
        self.assertEqual(login_frame(b"")[:4], bytes([0xa0, 5, 0, 0x60]))
        self.assertEqual(len(login_frame(b"")), 32)
        packet = rpc_frame("global.keepAlive", {"timeout": 60}, 1, 123)
        self.assertEqual(packet[0], 0xf6)
        self.assertEqual(struct.unpack_from("<I", packet, 8)[0], 256)
        self.assertEqual(struct.unpack_from("<I", packet, 24)[0], 123)
        self.assertEqual(len(digest("test", "realm", "123", "test")), 64)
        with self.assertRaises(ProtocolError):
            rpc_frame("CoaxialControlIO.control", {}, 1, 123)

class TestControls(unittest.IsolatedAsyncioTestCase):
    def test_restricted_frames(self):
        for kind in (1, 2):
            for on in (True, False):
                packet = rpc_frame("CoaxialControlIO.control", coax_params(kind, on), 1, 123)
                self.assertEqual(json.loads(packet[32:].rstrip(b"\n\0"))["params"], coax_params(kind, on))
        params = {"code": "Left", "arg1": 0, "arg2": 1, "arg3": 0}
        packet = rpc_frame("ptz.start", params, 1, 123, 42)
        self.assertEqual(json.loads(packet[32:].rstrip(b"\n\0"))["object"], 42)
        with self.assertRaises(ProtocolError):
            rpc_frame("ptz.start", params, 1, 123)
        with self.assertRaises(ProtocolError):
            rpc_frame("ptz.start", dict(params, arg2=99), 1, 123, 42)
        with self.assertRaises(ProtocolError):
            rpc_frame("CoaxialControlIO.control", dict(coax_params(2, True), channel=1), 1, 123)

    async def test_stop_on_start_error(self):
        client = types.SimpleNamespace(rpc=AsyncMock(side_effect=[TimeoutError(), {"result": True}]))
        with self.assertRaises(TimeoutError):
            await pulse(client, "CoaxialControlIO.control", coax_params(2, True), coax_params(2, False), 0)
        self.assertEqual(client.rpc.await_count, 2)
        self.assertEqual(client.rpc.await_args.args[1], coax_params(2, False))

    async def test_stop_after_success(self):
        client = types.SimpleNamespace(rpc=AsyncMock(return_value={"result": True}))
        await pulse(client, "CoaxialControlIO.control", coax_params(2, True), coax_params(2, False), 0)
        self.assertEqual(client.rpc.await_count, 2)
        self.assertEqual(client.rpc.await_args.args[1], coax_params(2, False))

if __name__ == "__main__":
    unittest.main()

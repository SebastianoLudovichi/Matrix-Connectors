import asyncio
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from matrix_connectors.legacy import LegacyError, register_legacy
from matrix_connectors.protocol import LIMIT

DATA = {"name": "Test camera", "rtsp_url": "rtsp://127.0.0.1:8554/test"}


class Echo(asyncio.Protocol):
    def __init__(self, received, reply):
        self.received = received
        self.reply = reply
        self.buffer = bytearray()

    def connection_made(self, transport):
        self.transport = transport

    def data_received(self, data):
        self.buffer.extend(data)
        if b"\n" not in self.buffer:
            return
        if not self.received.done():
            self.received.set_result(bytes(self.buffer))
        if self.reply is not None:
            self.transport.write(self.reply)


class LegacyRegistration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.endpoint = (
            rf"\\.\pipe\matrix-community-test-{uuid.uuid4().hex}"
            if os.name == "nt"
            else str(Path(self.directory.name) / "api.sock")
        )
        self.loop = asyncio.get_running_loop()
        self.received = self.loop.create_future()

    async def listen(self, reply):
        def factory():
            return Echo(self.received, reply)

        if os.name == "nt":
            [server] = await self.loop.start_serving_pipe(factory, self.endpoint)
            self.addCleanup(server.close)
        else:
            server = await self.loop.create_unix_server(factory, self.endpoint)
            os.chmod(self.endpoint, 0o600)
            self.addAsyncCleanup(server.wait_closed)
            self.addCleanup(server.close)

    async def send(self):
        return await asyncio.to_thread(register_legacy, self.endpoint, DATA)

    async def test_private_round_trip(self):
        await self.listen(b'{"ok":true,"data":{"id":"fixture-1"}}\n')
        self.assertEqual(await self.send(), {"id": "fixture-1"})
        raw = await self.received
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(json.loads(raw), {"op": "camera-add", "data": DATA})

    async def test_remote_error_is_redacted(self):
        await self.listen(b'{"ok":false,"error":{"message":"sensitive example"}}\n')
        with self.assertRaises(LegacyError) as caught:
            await self.send()
        self.assertNotIn("sensitive", str(caught.exception))

    async def test_oversized_reply_rejected(self):
        await self.listen(b" " * LIMIT + b"\n")
        with self.assertRaises(LegacyError):
            await self.send()

    async def test_unresponsive_peer_times_out(self):
        await self.listen(None)
        with (
            patch("matrix_connectors.legacy.TIMEOUT", 0.25),
            self.assertRaises(LegacyError),
        ):
            await asyncio.wait_for(self.send(), 5)

    async def test_foreign_endpoint_rejected(self):
        with self.assertRaises(LegacyError):
            await asyncio.to_thread(
                register_legacy, r"\\example.invalid\pipe\fixture", DATA
            )

    @unittest.skipIf(os.name == "nt", "Unix file permissions")
    async def test_shared_directory_rejected_before_write(self):
        await self.listen(b'{"ok":true,"data":{}}\n')
        os.chmod(self.directory.name, 0o755)
        with self.assertRaises(LegacyError):
            await self.send()
        self.assertFalse(self.received.done())

    @unittest.skipIf(os.name == "nt", "Unix file permissions")
    async def test_shared_socket_rejected_before_write(self):
        await self.listen(b'{"ok":true,"data":{}}\n')
        os.chmod(self.endpoint, 0o666)
        with self.assertRaises(LegacyError):
            await self.send()
        self.assertFalse(self.received.done())

    @unittest.skipUnless(os.name == "nt", "Windows server token")
    async def test_unverified_windows_server_gets_no_request(self):
        await self.listen(b'{"ok":true,"data":{}}\n')
        with (
            patch(
                "matrix_connectors.legacy._check_windows_peer",
                side_effect=PermissionError,
            ),
            self.assertRaises(LegacyError),
        ):
            await self.send()
        self.assertFalse(self.received.done())


if __name__ == "__main__":
    unittest.main()

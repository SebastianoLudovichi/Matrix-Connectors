"""Bounded multipart parsing and optional real RTSP/JPEG loopback decode."""

import contextlib
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from connectors.mjpeg import MAX_FRAME, Source, handle, multipart_frames
from connectors.mjpeg_relay import load_gst
from matrix_connectors import ConnectorError

CONFIG = {"host": "127.0.0.1", "https": False, "path": "/frames"}


def part(frame, *, length=True):
    header = b"Content-Type: image/jpeg\r\n"
    if length:
        header += f"Content-Length: {len(frame)}\r\n".encode()
    return b"--fixture\r\n" + header + b"\r\n" + frame + b"\r\n"


class MultipartTests(unittest.TestCase):
    def test_frames_with_and_without_length_and_binary_payload(self):
        synthetic = b"\xff\xd8\n\x00\xff\xd9"
        stream = part(synthetic) + part(synthetic, length=False) + b"--fixture--\r\n"
        self.assertEqual(
            list(multipart_frames(io.BytesIO(stream), b"fixture")), [synthetic] * 2
        )

    def test_truncated_large_wrong_type_and_incorrect_length(self):
        valid = part(b"\xff\xd8\xff\xd9") + b"--fixture--\r\n"
        inputs = [
            valid[:-15],
            valid.replace(b"image/jpeg", b"text/plain"),
            valid.replace(b"Length: 4", b"Length: 5"),
            part(b"x" * (MAX_FRAME + 1), length=False) + b"--fixture--\r\n",
        ]
        for raw in inputs:
            with self.assertRaises(ConnectorError):
                list(multipart_frames(io.BytesIO(raw), b"fixture"))

    def test_validates_source_and_relay_credentials(self):
        with self.assertRaisesRegex(ConnectorError, "config"):
            Source(CONFIG, {"relay_token": "short"})
        token = secrets.token_urlsafe(32)
        for path in [
            "//example.invalid/stream",
            "http://example.invalid",
            "/path\r\n",
            "/test#fragment",
        ]:
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ConnectorError, "config"),
            ):
                Source(CONFIG | {"path": path}, {"relay_token": token})
        result = handle("resolve", CONFIG, {"relay_token": token})
        self.assertEqual(result["uri"], f"rtsp://matrix:{token}@127.0.0.1:8554/camera")
        self.assertIs(result["audio"], False)


def unused_port():
    with socket.socket() as temporary:
        temporary.bind(("127.0.0.1", 0))
        return temporary.getsockname()[1]


class RelayTests(unittest.TestCase):
    def test_decodes_frames_across_source_disconnect(self):
        self.exercise_relay(normalize=False)

    def test_normalizes_nonstandard_huffman_tables(self):
        self.exercise_relay(normalize=True)

    def exercise_relay(self, normalize):
        try:
            _, gst, rtsp, _ = load_gst()
            if not shutil.which("ffmpeg"):
                raise ConnectorError("unsupported")
        except ConnectorError:
            if os.getenv("MATRIX_TEST_MJPEG") == "1":
                self.fail("Install the documented GI, GStreamer plugins and FFmpeg.")
            self.skipTest("optional GStreamer RTSP server and FFmpeg unavailable")
        colors = {}
        for color in ("red", "blue"):
            colors[color] = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={color}:size=96x64",
                    "-frames:v",
                    "1",
                    "-c:v",
                    "mjpeg",
                    "-huffman",
                    "optimal" if normalize else "default",
                    "-pix_fmt",
                    "yuvj420p",
                    "-threads",
                    "1",
                    "-f",
                    "image2pipe",
                    "pipe:1",
                ],
                capture_output=True,
                check=True,
                timeout=10,
            ).stdout
        requests = []

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path != "/frames":
                    self.send_error(404)
                    return
                requests.append(self.path)
                # First request identifies the camera, second drops the connection.
                initial = len(requests) < 3
                frame = colors["red" if initial else "blue"]
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=fixture"
                )
                self.end_headers()
                try:
                    for _ in range(10 if initial else 160):
                        self.wfile.write(part(frame))
                        self.wfile.flush()
                        time.sleep(0.11)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        with contextlib.ExitStack() as stack:
            camera = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
            worker = threading.Thread(target=camera.serve_forever, daemon=True)
            worker.start()
            stack.callback(camera.server_close)
            stack.callback(camera.shutdown)
            directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            config = CONFIG | {
                "port": camera.server_port,
                "relay_port": unused_port(),
                "normalize_jpeg": normalize,
            }
            settings = directory / "config.json"
            settings.write_text(json.dumps(config), encoding="utf-8")
            token = secrets.token_urlsafe(32)
            credentials = {"relay_token": token}
            self.assertEqual(
                handle("identify", config, credentials)["model"],
                "HTTP multipart JPEG source",
            )
            log = stack.enter_context((directory / "relay.log").open("w+b"))
            command = [sys.executable, "-m", "connectors.mjpeg_relay"]
            request = credentials
            if normalize:
                request = {
                    "version": 1,
                    "op": "relay",
                    "config": config,
                    "secrets": credentials,
                }
            else:
                command.extend(["--config", str(settings)])
            proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=log if normalize else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL if normalize else log,
            )

            def stop():
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(4)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(4)
                log.seek(0)
                events = log.read()
                self.assertNotIn(token.encode(), events)
                if normalize:
                    states = [json.loads(line) for line in events.splitlines()]
                    self.assertTrue(all(item.get("version") == 1 for item in states))
                    self.assertIn("listening", [item["state"] for item in states])

            stack.callback(stop)
            proc.stdin.write(json.dumps(request).encode() + b"\n")
            proc.stdin.close()
            port = config["relay_port"]
            until = time.monotonic() + 8
            while time.monotonic() < until:
                self.assertIsNone(proc.poll(), "relay failed to start")
                try:
                    probe = socket.create_connection(("127.0.0.1", port), timeout=1)
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                self.fail("relay did not listen")
            with probe:
                probe.sendall(
                    f"DESCRIBE rtsp://127.0.0.1:{port}/camera RTSP/1.0\r\nCSeq: 1\r\nAccept: application/sdp\r\n\r\n".encode()
                )
                self.assertIn(b"401", probe.recv(4096).splitlines()[0])
            pipeline = gst.parse_launch(
                "rtspsrc name=source latency=80 ! rtpjpegdepay ! jpegdec ! videoconvert ! video/x-raw,format=RGB ! appsink name=sample sync=false max-buffers=2 drop=true"
            )
            stack.callback(pipeline.set_state, gst.State.NULL)
            src = pipeline.get_by_name("source")
            src.set_property("location", f"rtsp://127.0.0.1:{port}/camera")
            src.set_property("user-id", "matrix")
            src.set_property("user-pw", token)
            src.set_property("protocols", rtsp.RTSPLowerTrans.TCP)
            sink = pipeline.get_by_name("sample")
            pipeline.set_state(gst.State.PLAYING)
            seen = set()
            samples = []
            until = time.monotonic() + 16
            while time.monotonic() < until and len(seen) < 2:
                sample = sink.emit("try-pull-sample", gst.SECOND)
                if sample:
                    red, _, blue = sample.get_buffer().extract_dup(0, 3)
                    samples.append((red, blue))
                    if red > blue + 64:
                        seen.add("red")
                    if blue > red + 64:
                        seen.add("blue")
            self.assertEqual(
                seen,
                {"red", "blue"},
                f"RGB frames before/after reconnect (sample R,B: {samples[:3]})",
            )
            self.assertGreaterEqual(len(requests), 3)

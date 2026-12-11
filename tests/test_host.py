import asyncio
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, patch

from matrix_connectors import ConnectorError
from matrix_connectors.__main__ import main
from matrix_connectors.host import ROOT, _exchange, invoke, refresh, register, valid_id
from matrix_connectors.protocol import LIMIT, decode, encode, result, validate_uri


class WireTests(unittest.TestCase):
    def template(self, payload):
        process = subprocess.run(
            [sys.executable, "-m", "examples.template"],
            input=payload,
            cwd=ROOT,
            capture_output=True,
            timeout=5,
            check=True,
        )
        return decode(process.stdout)

    def test_template_and_error_envelope(self):
        for op in ("identify", "resolve"):
            req = {"version": 1, "op": op, "config": {"fixture": True}, "secrets": {}}
            self.assertTrue(self.template(encode(req))["ok"])
        for raw in (b"nonsense\n", b'{"version":1,"version":1}\n', b"{}\n{}\n", b"{}"):
            self.assertEqual(self.template(raw)["error"], "protocol")
        self.assertEqual(self.template(encode({"version": 2}))["error"], "unsupported")

    def test_source_policy(self):
        for uri in ("rtsps://[::1]:322/live", "rtsp://192.168.4.10/live"):
            validate_uri(uri)
        for uri in (
            "rtsp://8.8.8.8/live",
            "rtsp://localhost/live",
            "file:///movie",
            "rtsp://127.0.0.1:0/a",
            "rtsp://[::1%25eth0]/a",
            "rtsp://127.0.0.1/live#s",
        ):
            with self.subTest(uri=uri), self.assertRaises(ConnectorError):
                validate_uri(uri)
        for obj in (
            {"video": 1},
            {"video": True, "uri": "rtsp://127.0.0.1/x", "audio": 1, "profile": "x"},
        ):
            with self.assertRaises(ConnectorError):
                result("resolve", obj)

    def test_bad_and_oversize_output_fail_within_deadline(self):
        for script, expected in (
            ("import time;time.sleep(30)", TimeoutError),
            ("print('a'*30000)", ValueError),
        ):
            with self.subTest(script=script), self.assertRaises(expected):
                asyncio.run(
                    _exchange([sys.executable, "-c", script], b"", None, LIMIT, 0.9)
                )

    def test_bad_camera_id(self):
        for bad in ("..", ".", "-bad/../../id", "a\n", ""):
            self.assertFalse(valid_id(bad))
        self.assertTrue(valid_id("camera:1"))

    def test_real_connector_refuses_bad_config(self):
        with self.assertRaisesRegex(ConnectorError, "^config$"):
            invoke("onvif", "identify", {"host": "8.8.8.8"}, {})

    @patch("matrix_connectors.host.supports_stdin", return_value=True)
    def test_camera_mutations_do_not_put_uri_in_argv(self, _caps):
        uri = "rtsp://viewer:fixture-only@127.0.0.1/camera"
        with patch(
            "matrix_connectors.host._exchange",
            new=AsyncMock(return_value=b'{"id":"lab-camera"}\n'),
        ) as call:
            self.assertEqual(register("matric", uri, "Entrance"), "lab-camera")
            refresh("matric", uri, "lab-camera")
            for args in call.call_args_list:
                cmd, data = args.args[:2]
                self.assertEqual(cmd[-1], "-")
                self.assertNotIn(uri, str(cmd))
                self.assertEqual(json.loads(data)["rtsp_url"], uri)

    def test_diagnostics_never_print_raw_media_or_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Path(directory) / "public.json"
            cfg.write_text("{}", encoding="utf-8")
            result = {
                "uri": "rtsp://private:fixture-code@127.0.0.1/secret-path",
                "video": True,
                "audio": None,
                "profile": "private",
            }
            dest = io.StringIO()
            with (
                patch(
                    "matrix_connectors.__main__.invoke",
                    side_effect=[{"id": "serial"}, result],
                ),
                redirect_stdout(dest),
            ):
                self.assertEqual(main(["diagnose", "onvif", "--config", str(cfg)]), 0)
            self.assertEqual(
                json.loads(dest.getvalue()),
                {
                    "identified": True,
                    "resolved": True,
                    "video": True,
                    "audio": None,
                    "scheme": "rtsp",
                },
            )

    @patch("matrix_connectors.__main__.supports_stdin", return_value=True)
    def test_watch_retains_id_and_avoids_duplicate_native_updates(self, _caps):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Path(directory) / "camera.json"
            cfg.write_text("{}", encoding="utf-8")
            a = {"uri": "rtsp://127.0.0.1/live?v=1"}
            b = {"uri": "rtsp://127.0.0.1/live?v=2"}
            with (
                patch(
                    "matrix_connectors.__main__.invoke",
                    side_effect=[a, a, ConnectorError("unavailable"), b],
                ),
                patch("matrix_connectors.__main__.refresh") as update,
                patch(
                    "matrix_connectors.__main__.time.sleep",
                    side_effect=[None, None, None, KeyboardInterrupt],
                ),
                redirect_stdout(io.StringIO()),
                self.assertRaises(KeyboardInterrupt),
            ):
                main(["watch", "onvif", "--id", "lab", "--config", str(cfg)])
            self.assertEqual(
                [c.args for c in update.call_args_list],
                [("matric", a["uri"], "lab"), ("matric", b["uri"], "lab")],
            )

    def test_capability_detection_precedes_mutation(self):
        from matrix_connectors.host import MatrixError, supports_stdin

        for suffix, expected in ((b"|-", True), (b"", False)):
            with patch(
                "matrix_connectors.host._exchange",
                new=AsyncMock(
                    return_value=b"matric api camera-add CAMERA_JSON" + suffix + b"\n"
                ),
            ):
                self.assertIs(supports_stdin("matric"), expected)
        with (
            patch(
                "matrix_connectors.host._exchange",
                new=AsyncMock(return_value=b"unknown cli\n"),
            ) as exchange,
            self.assertRaises(MatrixError),
        ):
            register("matric", "rtsp://127.0.0.1/demo", "Test")
        self.assertEqual(exchange.call_count, 1)

    def test_old_desktop_admits_once_and_never_runs_mutation_with_secrets(self):
        from matrix_connectors.host import MatrixError
        from matrix_connectors.legacy import LegacyError

        data = {"name": "Lab", "rtsp_url": "rtsp://127.0.0.1/demo"}
        with (
            patch("matrix_connectors.host.supports_stdin", return_value=False),
            patch(
                "matrix_connectors.host.native",
                return_value={"enabled": True, "endpoint": "fixture"},
            ) as command,
            patch(
                "matrix_connectors.legacy.register_legacy", return_value={"id": "lab"}
            ) as legacy,
        ):
            self.assertEqual(register("matric", data["rtsp_url"], data["name"]), "lab")
            command.assert_called_once_with("matric", "status")
            legacy.assert_called_once_with("fixture", data)
            legacy.reset_mock()
            legacy.side_effect = LegacyError("unconfirmed")
            with self.assertRaises(MatrixError):
                register("matric", data["rtsp_url"], data["name"])
            self.assertEqual(legacy.call_count, 1)
            self.assertTrue(
                all(call.args[1] == "status" for call in command.call_args_list)
            )

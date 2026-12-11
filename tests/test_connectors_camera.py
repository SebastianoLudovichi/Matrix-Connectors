"""Synthetic camera control-plane fixtures. No physical device is contacted."""

import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit
from xml.etree import ElementTree as ET

from connectors import axis, onvif
from connectors._camera_http import MAX_RESPONSE, Camera
from matrix_connectors import ConnectorError

HOST = "127.0.0.1"
CONFIG = {"host": HOST, "https": False, "port": 18080}
MEDIA_SERVICE = f"http://{HOST}:18080/onvif/media_service"
STREAM = f"rtsp://{HOST}:8554/synthetic"


def envelope(service, response, contents):
    return (
        f'<s:Envelope xmlns:s="{onvif.SOAP}" xmlns:c="{service}" xmlns:t="{onvif.TYPES}">'
        f"<s:Body><c:{response}>{contents}</c:{response}></s:Body></s:Envelope>"
    ).encode()


def soap_fixture(action, *, address=MEDIA_SERVICE, uri=STREAM, expiry="PT0S"):
    if action == "GetDeviceInformation":
        return envelope(
            onvif.DEVICE,
            action + "Response",
            "<c:Manufacturer>Simulator</c:Manufacturer><c:Model>Fixture</c:Model>",
        )
    if action == "GetCapabilities":
        return envelope(
            onvif.DEVICE,
            action + "Response",
            f"<c:Capabilities><t:Media><t:XAddr>{address}</t:XAddr></t:Media></c:Capabilities>",
        )
    if action == "GetProfiles":
        body = ""
        for token, encoding, audio in (
            ("other", "JPEG", ""),
            ("primary", "H264", "<t:AudioEncoderConfiguration/>"),
        ):
            body += f'<c:Profiles token="{token}"><t:VideoEncoderConfiguration><t:Encoding>{encoding}</t:Encoding></t:VideoEncoderConfiguration>{audio}</c:Profiles>'
        return envelope(onvif.MEDIA, action + "Response", body)
    if action == "GetStreamUri":
        return envelope(
            onvif.MEDIA,
            action + "Response",
            f"<c:MediaUri><t:Uri>{uri}</t:Uri><t:Timeout>{expiry}</t:Timeout></c:MediaUri>",
        )
    raise AssertionError(action)


def simulated_soap(**overrides):
    def reply(path, body, content_type, *, soap):
        method = next(
            iter(ET.fromstring(body).find(f"{{{onvif.SOAP}}}Body"))
        ).tag.rsplit("}", 1)[1]
        return soap_fixture(method, **overrides)

    return patch.object(Camera, "post", side_effect=reply)


class ONVIFTests(unittest.TestCase):
    def test_identification_and_ws_security(self):
        secret = "synthetic!phrase"
        with simulated_soap() as call:
            result = onvif.handle(
                "identify", CONFIG, {"username": "viewer", "password": secret}
            )
        self.assertEqual(result["manufacturer"], "Simulator")
        path, body, content_type = call.call_args.args
        self.assertEqual(path, "/onvif/device_service")
        self.assertIn(onvif.DEVICE + "/GetDeviceInformation", content_type)
        self.assertNotIn(secret.encode(), body)
        root = ET.fromstring(body)
        nonce = base64.b64decode(
            root.findtext(f".//{{{onvif.SEC}}}Nonce"), validate=True
        )
        created = root.findtext(f".//{{{onvif.UTIL}}}Created")
        computed = hashlib.sha1(
            nonce + created.encode() + secret.encode(), usedforsecurity=False
        ).digest()
        self.assertEqual(
            base64.b64encode(computed).decode(),
            root.findtext(f".//{{{onvif.SEC}}}Password"),
        )

    def test_default_profile_and_media_auth(self):
        with simulated_soap() as call:
            resolved = onvif.handle(
                "resolve", CONFIG, {"username": "a@b", "password": "fake/ &?"}
            )
        self.assertEqual(
            [c.args[0] for c in call.call_args_list],
            ["/onvif/device_service", "/onvif/media_service", "/onvif/media_service"],
        )
        self.assertEqual(resolved["profile"], "primary")
        self.assertIs(resolved["audio"], True)
        self.assertEqual(unquote(urlsplit(resolved["uri"]).password), "fake/ &?")
        document = ET.fromstring(call.call_args.args[1])
        self.assertEqual(
            document.findtext(f".//{{{onvif.MEDIA}}}ProfileToken"), "primary"
        )
        self.assertEqual(document.findtext(f".//{{{onvif.TYPES}}}Protocol"), "RTSP")

    def test_explicit_profile_without_audio(self):
        with simulated_soap():
            result = onvif.handle("resolve", CONFIG | {"profile": "other"}, {})
        self.assertIs(result["audio"], False)
        self.assertEqual(result["uri"], STREAM)

    def test_missing_profile_finite_and_invalid_media_lifetimes(self):
        with simulated_soap(), self.assertRaisesRegex(ConnectorError, "unsupported"):
            onvif.handle("resolve", CONFIG | {"profile": "absent"}, {})
        for duration, expected in (("PT10S", 10), ("PT2M3.9S", 123), ("P1DT1H", 90000)):
            with simulated_soap(expiry=duration):
                self.assertEqual(
                    onvif.handle("resolve", CONFIG, {})["expires_in_seconds"], expected
                )
        for duration in ("P", "PT", "P2DT", "PT0.5S", "PT1S", "-PT10S", "never"):
            with (
                simulated_soap(expiry=duration),
                self.assertRaisesRegex(ConnectorError, "unsupported"),
            ):
                onvif.handle("resolve", CONFIG, {})

    def test_trusts_only_configured_origin_and_media_host(self):
        for address in [
            "http://127.0.0.2:18080/media",
            "http://127.0.0.1:443/media",
            "https://127.0.0.1:18080/media",
            "http://name.invalid:18080/media",
        ]:
            with (
                self.subTest(address=address),
                simulated_soap(address=address) as call,
                self.assertRaises(ConnectorError),
            ):
                onvif.handle("resolve", CONFIG, {})
            self.assertEqual(call.call_count, 1)
        for uri in (
            "rtsp://127.0.0.2/live",
            "rtsp://other@127.0.0.1/live",
            "http://127.0.0.1/live",
        ):
            with (
                self.subTest(uri=uri),
                simulated_soap(uri=uri),
                self.assertRaises(ConnectorError),
            ):
                onvif.handle("resolve", CONFIG, {})

    def test_soap_fault_and_unexpected_responses(self):
        fault = f'<s:Envelope xmlns:s="{onvif.SOAP}"><s:Body><s:Fault><s:Code><s:Subcode><s:Value>t:NotAuthorized</s:Value></s:Subcode></s:Code></s:Fault></s:Body></s:Envelope>'.encode()
        for raw, code in [
            (fault, "auth"),
            (b"<html/>", "protocol"),
            (b"<!DOCTYPE root><root/>", "protocol"),
            (b"<!--", "protocol"),
        ]:
            with (
                self.subTest(code=code),
                patch.object(Camera, "post", return_value=raw),
                self.assertRaisesRegex(ConnectorError, code),
            ):
                onvif.handle("identify", CONFIG, {})


def axis_reply(path, body, content_type, *, basic):
    req = json.loads(body)
    if req["method"] == "getAllUnrestrictedProperties":
        return json.dumps(
            {"data": {"propertyList": {"Brand": "AXIS", "ProdNbr": "Synthetic camera"}}}
        ).encode()
    if req["method"] == "list":
        return json.dumps(
            {
                "data": {
                    "streamProfile": [
                        {"name": "Lab & small", "parameters": "audio=1&fps=5&camera=2"}
                    ]
                }
            }
        ).encode()
    raise AssertionError(req["method"])


class AxisTests(unittest.TestCase):
    def test_identify_and_resolve_named_profile(self):
        with patch.object(Camera, "post", side_effect=axis_reply) as call:
            self.assertEqual(
                axis.handle("identify", CONFIG, {})["model"], "Synthetic camera"
            )
            data = axis.handle(
                "resolve", CONFIG | {"profile": "Lab & small", "media_port": 8554}, {}
            )
        self.assertTrue(data["audio"])
        url = urlsplit(data["uri"])
        self.assertEqual(url.port, 8554)
        self.assertEqual(
            parse_qs(url.query), {"streamprofile": ["Lab & small"], "camera": ["2"]}
        )
        self.assertEqual(call.call_args.args[0], "/axis-cgi/streamprofile.cgi")

    def test_default_profile_and_ipv6(self):
        with patch.object(Camera, "post", side_effect=axis_reply):
            data = axis.handle("resolve", {"host": "::1", "media_scheme": "rtsps"}, {})
        self.assertEqual(data["uri"], "rtsps://[::1]:322/axis-media/media.amp")
        self.assertIsNone(data["audio"])

    def test_rejects_unsupported_and_malformed(self):
        with (
            patch.object(Camera, "post", side_effect=axis_reply),
            self.assertRaisesRegex(ConnectorError, "unsupported"),
        ):
            axis.handle("resolve", CONFIG | {"profile": "absent"}, {})
        for body, code in (
            (b"[]", "protocol"),
            (b"{", "protocol"),
            (b'{"error":{}}', "unsupported"),
            (b'{"data":{"propertyList":{"Brand":"other"}}}', "unsupported"),
        ):
            with (
                self.subTest(code=code),
                patch.object(Camera, "post", return_value=body),
                self.assertRaisesRegex(ConnectorError, code),
            ):
                axis.handle("identify", CONFIG, {})


class TransportTests(unittest.TestCase):
    def test_validates_configuration_before_network_access(self):
        for config in [
            {},
            {"host": "example.invalid"},
            {"host": "203.0.113.42"},
            CONFIG | {"https": 1},
            CONFIG | {"port": False},
            CONFIG | {"unexpected": True},
        ]:
            with (
                self.subTest(config=config),
                self.assertRaisesRegex(ConnectorError, "config"),
            ):
                Camera(config, {})
        with self.assertRaisesRegex(ConnectorError, "config"):
            axis.handle(
                "identify", CONFIG, {"username": "viewer", "password": "synthetic"}
            )

    def test_status_error_mapping_bounds_and_cleanup(self):
        for status, body, code in [
            (401, b"", "auth"),
            (404, b"", "unsupported"),
            (302, b"", "protocol"),
            (503, b"", "unavailable"),
            (200, b"x" * (MAX_RESPONSE + 1), "protocol"),
        ]:
            with (
                self.subTest(status=status),
                patch("connectors._camera_http.http.client.HTTPConnection") as conn,
            ):
                response = conn.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = body
                with self.assertRaisesRegex(ConnectorError, code):
                    Camera(CONFIG, {}).post("/test", b"", "application/json")
                conn.return_value.close.assert_called_once()
                if status == 200:
                    response.read.assert_called_once_with(MAX_RESPONSE + 1)

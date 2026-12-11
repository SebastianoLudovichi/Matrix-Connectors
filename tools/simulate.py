"""Loopback ONVIF Media1 and Axis VAPIX fixtures serving synthetic H.264 and PCMA."""

import argparse
import json
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

SOAP = "http://www.w3.org/2003/05/soap-envelope"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
SCHEMA = "http://www.onvif.org/ver10/schema"


def element(parent, ns, name, text=None, **attrs):
    node = ET.SubElement(parent, f"{{{ns}}}{name}", attrs)
    node.text = text
    return node


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path != "/mjpeg" or not self.server.jpeg:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=lab")
        self.end_headers()
        try:
            for index in range(600):
                frame = self.server.jpeg[(index // 10) % 2]
                self.wfile.write(
                    b"--lab\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
                self.wfile.flush()
                time.sleep(0.1)
        except OSError:
            pass

    def axis(self, data):
        request = json.loads(data)
        if not isinstance(request, dict):
            raise TypeError()
        operation = self.path, request.get("method"), request.get("apiVersion")
        if operation == (
            "/axis-cgi/basicdeviceinfo.cgi",
            "getAllUnrestrictedProperties",
            "1.2",
        ):
            result = {
                "propertyList": {"Brand": "AXIS", "ProdNbr": "Simulated VAPIX camera"}
            }
        elif operation == (
            "/axis-cgi/streamprofile.cgi",
            "list",
            "1.0",
        ) and request.get("params") == {"streamProfileName": []}:
            result = {
                "streamProfile": [{"name": "Lab", "parameters": "camera=1&audio=1"}]
            }
        else:
            raise ValueError()
        return json.dumps(
            {
                "apiVersion": request["apiVersion"],
                "method": request["method"],
                "data": result,
            }
        ).encode()

    def onvif(self, data):
        envelope = ET.fromstring(data)
        method = next(iter(envelope.find(f"{{{SOAP}}}Body"))).tag
        result = ET.Element(f"{{{SOAP}}}Envelope")
        body = element(result, SOAP, "Body")
        if method == f"{{{DEVICE}}}GetDeviceInformation":
            response = element(body, DEVICE, "GetDeviceInformationResponse")
            for k, v in (
                ("Manufacturer", "Fixture"),
                ("Model", "Simulated Camera"),
                ("SerialNumber", "lab-1"),
            ):
                element(response, DEVICE, k, v)
        elif method == f"{{{DEVICE}}}GetCapabilities":
            caps = element(
                element(body, DEVICE, "GetCapabilitiesResponse"),
                DEVICE,
                "Capabilities",
            )
            element(
                element(caps, SCHEMA, "Media"),
                SCHEMA,
                "XAddr",
                f"http://127.0.0.1:{self.server.server_port}/onvif/media_service",
            )
        elif method == f"{{{MEDIA}}}GetProfiles":
            profile = element(
                element(body, MEDIA, "GetProfilesResponse"),
                MEDIA,
                "Profiles",
                token="main",
            )
            element(profile, SCHEMA, "Name", "main")
            element(
                element(profile, SCHEMA, "VideoEncoderConfiguration"),
                SCHEMA,
                "Encoding",
                "H264",
            )
            element(
                element(profile, SCHEMA, "AudioEncoderConfiguration"),
                SCHEMA,
                "Encoding",
                "G711",
            )
        elif method == f"{{{MEDIA}}}GetStreamUri":
            media = element(
                element(body, MEDIA, "GetStreamUriResponse"), MEDIA, "MediaUri"
            )
            uri = self.server.media_uri
            if self.server.rotate:
                uri += f"?lease={time.monotonic_ns()}"
            element(media, SCHEMA, "Uri", uri)
            for k, v in (
                ("InvalidAfterConnect", "false"),
                ("InvalidAfterReboot", "false"),
                ("Timeout", "PT60S" if self.server.rotate else "PT0S"),
            ):
                element(media, SCHEMA, k, v)
        else:
            raise ValueError()
        return ET.tostring(result, encoding="utf-8")

    def do_POST(self):
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 16384:
                raise ValueError()
            self.connection.settimeout(3)
            data = self.rfile.read(size)
            if self.path in (
                "/axis-cgi/basicdeviceinfo.cgi",
                "/axis-cgi/streamprofile.cgi",
            ):
                payload = self.axis(data)
                content_type = "application/json"
            elif self.path in ("/onvif/device_service", "/onvif/media_service"):
                payload = self.onvif(data)
                content_type = 'application/soap+xml; charset="utf-8"'
            else:
                self.send_error(404)
                return
        except (
            KeyError,
            StopIteration,
            TypeError,
            ValueError,
            RecursionError,
            ET.ParseError,
        ):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=18080)
    parser.add_argument("--rtsp-port", type=int, default=18554)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument(
        "--rotate",
        action="store_true",
        help="issue a new synthetic ONVIF media query on every resolve",
    )
    parser.add_argument(
        "--mjpeg",
        action="store_true",
        help="serve synthetic alternating JPEGs at /mjpeg (requires FFmpeg)",
    )
    args = parser.parse_args()
    import gi

    gi.require_version("Gst", "1.0")
    gi.require_version("GstRtsp", "1.0")
    gi.require_version("GstRtspServer", "1.0")
    from gi.repository import GLib, Gst, GstRtsp, GstRtspServer

    Gst.init(None)
    server = GstRtspServer.RTSPServer.new()
    server.set_address("127.0.0.1")
    server.set_service(str(0 if args.smoke else args.rtsp_port))
    server.set_backlog(4)
    factory = GstRtspServer.RTSPMediaFactory.new()
    factory.set_protocols(GstRtsp.RTSPLowerTrans.TCP)
    factory.set_shared(True)
    factory.set_launch(
        "( videotestsrc is-live=true pattern=ball ! video/x-raw,format=I420,width=320,height=240,framerate=10/1 ! x264enc tune=zerolatency speed-preset=ultrafast key-int-max=10 ! rtph264pay name=pay0 pt=96 config-interval=1 audiotestsrc is-live=true volume=0.05 ! audioconvert ! audioresample ! audio/x-raw,rate=8000,channels=1 ! alawenc ! rtppcmapay name=pay1 pt=8 )"
    )
    mounts = server.get_mount_points()
    mounts.add_factory("/fixture", factory)
    mounts.add_factory("/axis-media/media.amp", factory)
    if not server.attach(None):
        sys.exit("could not bind RTSP simulator")
    uri = f"rtsp://127.0.0.1:{server.get_bound_port()}/fixture"
    with ThreadingHTTPServer(
        ("127.0.0.1", 0 if args.smoke else args.api_port), Fixture
    ) as httpd:
        httpd.rotate = args.rotate
        httpd.jpeg = []
        if args.mjpeg:
            for color in ("red", "blue"):
                httpd.jpeg.append(
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-f",
                            "lavfi",
                            "-i",
                            f"color={color}:size=320x240",
                            "-frames:v",
                            "1",
                            "-c:v",
                            "mjpeg",
                            "-huffman",
                            "default",
                            "-pix_fmt",
                            "yuvj420p",
                            "-threads",
                            "1",
                            "-f",
                            "image2pipe",
                            "pipe:1",
                        ],
                        check=True,
                        capture_output=True,
                        timeout=15,
                    ).stdout
                )
        httpd.media_uri = uri
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        loop = GLib.MainLoop()
        config = {"host": "127.0.0.1", "port": httpd.server_port, "https": False}
        if args.smoke:
            failures = []

            def smoke():
                try:
                    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
                    from matrix_connectors.host import invoke

                    invoke("onvif", "identify", config, {})
                    media = invoke("onvif", "resolve", config, {})
                    if (
                        media["uri"].split("?", 1)[0] != uri
                        or media["audio"] is not True
                    ):
                        raise ValueError("unexpected simulated media profile")
                    if (
                        args.rotate
                        and invoke("onvif", "resolve", config, {})["uri"]
                        == media["uri"]
                    ):
                        raise ValueError("fixture did not renew the locator")
                    if args.rotate and media.get("expires_in_seconds") != 60:
                        raise ValueError("fixture lease lifetime was not negotiated")
                    axis_cfg = config | {
                        "media_port": server.get_bound_port(),
                        "profile": "Lab",
                    }
                    identity = invoke("axis", "identify", axis_cfg, {})
                    axis = invoke("axis", "resolve", axis_cfg, {})
                    target = urlsplit(axis["uri"])
                    if (
                        identity["model"] != "Simulated VAPIX camera"
                        or axis["profile"] != "Lab"
                        or axis["audio"] is not True
                        or target.netloc != urlsplit(uri).netloc
                        or target.path != "/axis-media/media.amp"
                        or parse_qs(target.query)
                        != {"streamprofile": ["Lab"], "camera": ["1"]}
                    ):
                        raise ValueError(
                            "unexpected simulated VAPIX profile or channel"
                        )
                    for address, kind in (
                        (media["uri"], "video"),
                        (media["uri"], "audio"),
                        (axis["uri"], "video"),
                    ):
                        cmd = [
                            "gst-launch-1.0",
                            "-q",
                            "rtspsrc",
                            f"location={address}",
                            "protocols=tcp",
                            "latency=50",
                            "!",
                            f"application/x-rtp,media={kind}",
                            "!",
                            "decodebin",
                            "!",
                            "fakesink",
                            "num-buffers=5",
                            "sync=false",
                        ]
                        subprocess.run(cmd, check=True, timeout=20)
                except Exception as exc:  # noqa: BLE001 - deliver worker failure to the main thread
                    failures.append(exc)
                finally:
                    GLib.idle_add(loop.quit)

            threading.Thread(target=smoke, daemon=True).start()
        else:
            print(json.dumps(config), flush=True)
            signal.signal(signal.SIGTERM, lambda *_: GLib.idle_add(loop.quit))
        try:
            loop.run()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.shutdown()
        if args.smoke and failures:
            raise SystemExit(f"Simulation failed: {failures[0]}")
        if args.smoke:
            print("ONVIF video and audio decoded. Axis Lab channel 1 video decoded.")


if __name__ == "__main__":
    main()

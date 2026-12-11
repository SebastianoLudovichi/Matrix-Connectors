"""Serve one HTTP multipart camera as authenticated RTSP/JPEG on loopback."""

import argparse
import json
import signal
import sys
import threading
import time
from pathlib import Path

from matrix_connectors import ConnectorError
from matrix_connectors.protocol import LIMIT

from .mjpeg import Source


def load_gst():
    try:
        import gi

        for name in ("Gst", "GstRtsp", "GstRtspServer"):
            gi.require_version(name, "1.0")
        from gi.repository import GLib, Gst, GstRtsp, GstRtspServer
    except (ImportError, ValueError):
        raise ConnectorError("unsupported") from None
    Gst.init(None)
    Gst.debug_set_active(False)
    for plugin in ("appsrc", "jpegparse", "rtpjpegpay"):
        if Gst.ElementFactory.find(plugin) is None:
            raise ConnectorError("unsupported")
    return GLib, Gst, GstRtsp, GstRtspServer


# The standalone CLI retains its stderr diagnostics. Managed mode emits bounded
# protocol events on stdout, so the desktop can supervise this child directly.
_managed = False


def status(state, code=None):
    message = {"state": state}
    if code:
        message["error"] = code
    if _managed:
        message["version"] = 1
    print(json.dumps(message), flush=True, file=sys.stdout if _managed else sys.stderr)


def feed(source, appsrc, stop, gst):
    delay = 1
    previous = None
    last_frame = 0.0
    while not stop.is_set():
        frames = source.frames()
        try:
            for frame in frames:
                if stop.is_set():
                    return
                now = time.monotonic()
                if now - last_frame < 1 / 15:
                    continue
                last_frame = now
                buffer = gst.Buffer.new_allocate(None, len(frame), None)
                buffer.fill(0, frame)
                if appsrc.emit("push-buffer", buffer) != gst.FlowReturn.OK:
                    return
                if previous != "online":
                    status("online")
                    previous = "online"
                delay = 1
            code = "unavailable"
        except ConnectorError as exc:
            code = exc.code
        finally:
            frames.close()
        if stop.is_set():
            return
        if previous != code:
            status("retrying", code)
            previous = code
        stop.wait(delay)
        delay = min(30, delay * 2)


def run(source):
    glib, gst, rtsp, server_api = load_gst()
    server = server_api.RTSPServer()
    server.set_address("127.0.0.1")
    server.set_service(str(source.port))
    server.set_backlog(8)
    server.set_content_length_limit(16384)
    sessions = server.get_session_pool()
    sessions.set_max_sessions(4)
    server.get_thread_pool().set_max_threads(4)
    clients = set()
    lock = threading.Lock()

    def disconnected(client):
        with lock:
            clients.discard(client)

    def connected(server, client):
        with lock:
            full = len(clients) >= 8
            if not full:
                clients.add(client)
                client.connect("closed", disconnected)
        if full:
            client.close()

    server.connect("client-connected", connected)
    auth = server_api.RTSPAuth.new()
    token = server_api.RTSPToken.new()
    token.set_string("media.factory.role", "reader")
    auth.add_basic(auth.make_basic("matrix", source.token), token)
    auth.set_supported_methods(rtsp.RTSPAuthMethod.BASIC)
    server.set_auth(auth)
    factory = server_api.RTSPMediaFactory.new()
    role = gst.Structure.new_empty("reader")
    role.set_value("media.factory.access", True)
    role.set_value("media.factory.construct", True)
    factory.add_role_from_structure(role)
    factory.set_protocols(rtsp.RTSPLowerTrans.TCP)
    factory.set_shared(True)
    encoder = ""
    if source.normalize:
        for plugin in ("jpegdec", "videoconvert", "jpegenc"):
            if gst.ElementFactory.find(plugin) is None:
                raise ConnectorError("unsupported")
        encoder = "! jpegdec ! videoconvert ! video/x-raw,format=I420 ! jpegenc "
    factory.set_launch(
        "( appsrc name=frames is-live=true do-timestamp=true format=time caps=image/jpeg "
        "max-buffers=2 max-bytes=8388608 leaky-type=downstream "
        f"{encoder}! jpegparse ! rtpjpegpay name=pay0 pt=26 )"
    )

    def configure(factory, media):
        stop = threading.Event()
        media.connect("unprepared", lambda *_: stop.set())
        appsrc = media.get_element().get_by_name("frames")
        threading.Thread(
            target=feed, args=(source, appsrc, stop, gst), daemon=True
        ).start()

    factory.connect("media-configure", configure)
    server.get_mount_points().add_factory("/camera", factory)
    if not server.attach(None):
        raise ConnectorError("unavailable")
    loop = glib.MainLoop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: loop.quit())

    def cleanup():
        sessions.cleanup()
        return True

    glib.timeout_add_seconds(5, cleanup)
    status("listening")
    loop.run()


def mapping(stream):
    data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ConnectorError("config")
    try:
        obj = json.loads(data)
    except (ValueError, RecursionError):
        raise ConnectorError("config") from None
    if not isinstance(obj, dict):
        raise ConnectorError("config")
    return obj


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--config", type=Path)
    try:
        config_path = args.parse_args().config
        if config_path is None:
            global _managed
            _managed = True
            from matrix_connectors.protocol import decode, versioned

            req = decode(sys.stdin.buffer.read(LIMIT + 1))
            if (
                not versioned(req)
                or req.get("op") != "relay"
                or not isinstance(req.get("config"), dict)
                or not isinstance(req.get("secrets"), dict)
            ):
                raise ConnectorError("protocol")
            source = Source(req["config"], req["secrets"])
        else:
            with config_path.open("rb") as stream:
                source = Source(mapping(stream), mapping(sys.stdin.buffer))
        run(source)
    except OSError:
        status("stopped", "config")
        return 1
    except ConnectorError as exc:
        status("stopped", exc.code)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

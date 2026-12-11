"""Identify a bounded HTTP multipart JPEG source and resolve its local relay."""

import hashlib
import re
import time
from email.message import Message

from matrix_connectors import ConnectorError, serve

from ._camera_http import Camera, port_number, text_value

MAX_FRAME = 4 * 1024 * 1024

# SHA-256 fingerprints of the four JPEG Annex K standard Huffman table definitions.
# RTP/JPEG omits these tables. A decoder assumes these defaults on the wire.
STANDARD_DHT = frozenset(
    (
        "9fb04cb1a8076318f33f273ffef967a9ea7291ecf3adeca79f643dfd300de425",
        "af48d4f608dfb682fd19ee479c66dad5342dfbed5b1d1807b95393162a8715d1",
        "f27ce9b718f91cd426885e6ce4a37d0ba4900db219f719eef29ecc1f7f4fd5f0",
        "8cf60aa835f8474bb590e73332bee9c246bec9ce1e368aa725674c096f3efd2c",
    )
)


def check_jpeg(frame, normalize):
    """Check dimensions before decoding and reject JPEG tables RTP cannot carry."""
    pos = 2
    baseline = False
    while pos + 4 <= len(frame) and pos <= 256 * 1024:
        if frame[pos] != 0xFF:
            raise ConnectorError("protocol")
        if frame[pos + 1] == 0xFF:
            pos += 1
            continue
        kind = frame[pos + 1]
        length = int.from_bytes(frame[pos + 2 : pos + 4], "big")
        end = pos + 2 + length
        if length < 2 or end > len(frame):
            raise ConnectorError("protocol")
        body = frame[pos + 4 : end]
        if kind == 0xC0:
            if len(body) < 6:
                raise ConnectorError("protocol")
            height = int.from_bytes(body[1:3], "big")
            width = int.from_bytes(body[3:5], "big")
            if not (1 <= height <= 2040 and 1 <= width <= 2040 and body[0] == 8):
                raise ConnectorError("unsupported")
            if not normalize and (
                len(body) != 15
                or body[7] not in (0x21, 0x22)
                or body[10] != 0x11
                or body[13] != 0x11
            ):
                raise ConnectorError("unsupported")
            baseline = True
        elif kind == 0xC4 and not normalize:
            index = 0
            while index < len(body):
                limit = index + 17 + sum(body[index + 1 : index + 17])
                if limit > len(body):
                    raise ConnectorError("protocol")
                if hashlib.sha256(body[index:limit]).hexdigest() not in STANDARD_DHT:
                    raise ConnectorError("unsupported")
                index = limit
        elif kind == 0xDA:
            if not baseline:
                raise ConnectorError("unsupported")
            return
        pos = end
    raise ConnectorError("protocol")


class Source:
    def __init__(self, config, secrets):
        if "profile" in config:
            raise ConnectorError("config")
        token = text_value(secrets.get("relay_token"), "config")
        if not re.fullmatch("[A-Za-z0-9_-]{32,128}", token):
            raise ConnectorError("config")
        credentials = {k: v for k, v in secrets.items() if k != "relay_token"}
        self.camera = Camera(
            config, credentials, {"path", "relay_port", "normalize_jpeg"}
        )
        self.normalize = config.get("normalize_jpeg", False)
        if type(self.normalize) is not bool:
            raise ConnectorError("config")
        self.path = text_value(config.get("path"), "config", 2048)
        if (
            not self.path.isascii()
            or not self.path.startswith("/")
            or self.path.startswith("//")
            or any(c in self.path for c in ("#", " ", "\\"))
        ):
            raise ConnectorError("config")
        self.port = port_number(config.get("relay_port", 8554))
        self.token = token

    def frames(self):
        with self.camera.response("GET", self.path, basic=True) as response:
            message = Message()
            message["content-type"] = response.getheader("Content-Type", "")
            if message.get_content_type() != "multipart/x-mixed-replace":
                raise ConnectorError("unsupported")
            boundary = message.get_boundary() or ""
            if not re.fullmatch(r"[A-Za-z0-9'()+_,./:=? -]{1,70}", boundary):
                raise ConnectorError("protocol")
            for frame in multipart_frames(response, boundary.encode("ascii")):
                check_jpeg(frame, self.normalize)
                yield frame


class Parts:
    def __init__(self, stream):
        self.stream = stream
        self.pending = bytearray()

    def until(self, delimiter, limit):
        start = 0
        deadline = time.monotonic() + 8
        while True:
            at = self.pending.find(delimiter, start)
            if at >= 0:
                if at > limit:
                    raise ConnectorError("protocol")
                data = bytes(self.pending[:at])
                del self.pending[: at + len(delimiter)]
                return data
            if len(self.pending) > limit + len(delimiter):
                raise ConnectorError("protocol")
            start = max(0, len(self.pending) - len(delimiter) + 1)
            if time.monotonic() > deadline:
                raise ConnectorError("unavailable")
            chunk = self.stream.read1(16384)
            if not chunk:
                raise ConnectorError("unavailable")
            self.pending.extend(chunk)


def multipart_frames(stream, boundary):
    parts = Parts(stream)
    marker = b"--" + boundary
    if parts.until(b"\r\n", 1024) != marker:
        raise ConnectorError("protocol")
    while True:
        headers = parts.until(b"\r\n\r\n", 8192)
        fields = {}
        for line in headers.split(b"\r\n"):
            key, sep, value = line.partition(b":")
            if not sep or not key or key.lower() in fields:
                raise ConnectorError("protocol")
            fields[key.lower()] = value.strip()
        if fields.get(b"content-type", b"").lower() != b"image/jpeg":
            raise ConnectorError("unsupported")
        length = fields.get(b"content-length")
        if length is not None and (
            not re.fullmatch(rb"\d{1,8}", length) or int(length) > MAX_FRAME
        ):
            raise ConnectorError("protocol")
        frame = parts.until(b"\r\n" + marker, MAX_FRAME)
        if length is not None and int(length) != len(frame):
            raise ConnectorError("protocol")
        if not frame.startswith(b"\xff\xd8") or not frame.endswith(b"\xff\xd9"):
            raise ConnectorError("protocol")
        yield frame
        suffix = parts.until(b"\r\n", 2)
        if suffix == b"--":
            return
        if suffix:
            raise ConnectorError("protocol")


def handle(operation, config, secrets):
    source = Source(config, secrets)
    if operation == "identify":
        frames = source.frames()
        try:
            next(frames)
        finally:
            frames.close()
        key = hashlib.sha256(source.path.encode()).hexdigest()[:16]
        return {
            "id": f"mjpeg:{source.camera.authority}:{source.camera.port}:{key}",
            "manufacturer": "Unspecified",
            "model": "HTTP multipart JPEG source",
        }
    if operation != "resolve":
        raise ConnectorError("unsupported")
    uri = f"rtsp://matrix:{source.token}@127.0.0.1:{source.port}/camera"
    return {"uri": uri, "profile": "mjpeg", "video": True, "audio": False}


if __name__ == "__main__":
    serve(handle)

"""Version 1 of the connector wire protocol."""

import ipaddress
import json
import re
import sys
from urllib.parse import urlsplit

VERSION = 1
LIMIT = 16384
OPERATIONS = ("identify", "resolve")
CODES = ("config", "auth", "unavailable", "unsupported", "protocol")
LOCAL = tuple(
    map(
        ipaddress.ip_network,
        (
            "127.0.0.0/8",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "169.254.0.0/16",
            "::1/128",
            "fc00::/7",
            "fe80::/10",
        ),
    )
)


class ConnectorError(Exception):
    def __init__(self, code):
        self.code = code if code in CODES else "protocol"
        super().__init__(self.code)


def decode(data):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate key")
        return obj

    def reject(_):
        raise ValueError("non-finite")

    if len(data) > LIMIT or not data.endswith(b"\n") or b"\n" in data[:-1]:
        raise ConnectorError("protocol")
    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject
        )
    except (ValueError, RecursionError):
        raise ConnectorError("protocol") from None


def encode(obj):
    try:
        data = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    except (ValueError, TypeError, RecursionError):
        raise ConnectorError("protocol") from None
    if len(data) > LIMIT:
        raise ConnectorError("protocol")
    return data


def versioned(obj):
    return (
        isinstance(obj, dict)
        and type(obj.get("version")) is int
        and obj["version"] == VERSION
    )


def valid_text(value, limit=256):
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value == value.strip()
        and value.isprintable()
    )


def validate_uri(uri):
    if not valid_text(uri, 2048) or not uri.isascii() or re.search(r"[\s\\#]", uri):
        raise ConnectorError("protocol")
    try:
        parts = urlsplit(uri)
        host = ipaddress.ip_address(parts.hostname or "")
        port = parts.port
    except ValueError:
        raise ConnectorError("protocol") from None
    if (
        parts.scheme not in ("rtsp", "rtsps")
        or port == 0
        or "%" in str(host)
        or not any(host in network for network in LOCAL)
    ):
        raise ConnectorError("protocol")


def result(operation, obj):
    if not isinstance(obj, dict):
        raise ConnectorError("protocol")
    if operation == "identify":
        required = ("id", "manufacturer", "model")
        if not all(valid_text(obj.get(k)) for k in required):
            raise ConnectorError("protocol")
    elif operation == "resolve":
        validate_uri(obj.get("uri"))
        if "expires_in_seconds" in obj:
            ttl = obj["expires_in_seconds"]
            if type(ttl) is not int or not 2 <= ttl <= 2**31 - 1:
                raise ConnectorError("protocol")
        if (
            obj.get("video") is not True
            or not valid_text(obj.get("profile"))
            or "audio" not in obj
        ):
            raise ConnectorError("protocol")
        if obj["audio"] is not None and type(obj["audio"]) is not bool:
            raise ConnectorError("protocol")
    else:
        raise ConnectorError("unsupported")
    return obj


def serve(handler):
    """Read one private request, write one bounded response and exit."""
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        req = decode(raw)
        if not versioned(req):
            raise ConnectorError("unsupported")
        if set(req) != {"version", "op", "config", "secrets"}:
            raise ConnectorError("protocol")
        if req["op"] not in OPERATIONS:
            raise ConnectorError("unsupported")
        if not isinstance(req["config"], dict) or not isinstance(req["secrets"], dict):
            raise ConnectorError("config")
        data = result(req["op"], handler(req["op"], req["config"], req["secrets"]))
        line = encode({"version": VERSION, "ok": True, "result": data})
    except ConnectorError as exc:
        line = encode({"version": VERSION, "ok": False, "error": exc.code})
    except Exception:  # noqa: BLE001 - extension failures may contain credentials
        line = encode({"version": VERSION, "ok": False, "error": "protocol"})
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()

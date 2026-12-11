"""Bounded, single-camera control requests for the reference connectors."""

import base64
import http.client
import ipaddress
import ssl
from contextlib import contextmanager
from urllib.parse import quote, urlsplit, urlunsplit

from matrix_connectors import ConnectorError
from matrix_connectors.protocol import LOCAL

MAX_RESPONSE = 256 * 1024
SHARED = {"host", "port", "https", "ca_file", "profile"}


def text_value(value, code="protocol", limit=256):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise ConnectorError(code)
    return value


def port_number(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ConnectorError("config")
    return value


class Camera:
    def __init__(self, config, secrets, extra_keys=()):
        if set(config) - SHARED - set(extra_keys) or set(secrets) - {
            "username",
            "password",
        }:
            raise ConnectorError("config")
        host = text_value(config.get("host"), "config")
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            raise ConnectorError("config") from None
        if "%" in host or not any(ip in subnet for subnet in LOCAL):
            raise ConnectorError("config")
        self.host = str(ip)
        self.authority = f"[{ip}]" if ip.version == 6 else str(ip)
        self.https = config.get("https", True)
        if type(self.https) is not bool:
            raise ConnectorError("config")
        self.port = port_number(config.get("port", 443 if self.https else 80))
        self.profile = (
            text_value(config["profile"], "config") if "profile" in config else None
        )
        self.ca_file = config.get("ca_file")
        if self.ca_file is not None:
            text_value(self.ca_file, "config", 2048)
            if not self.https:
                raise ConnectorError("config")
        self.username = self.password = ""
        if secrets:
            self.username = text_value(secrets.get("username"), "config")
            self.password = text_value(secrets.get("password"), "config", 1024)

    @contextmanager
    def response(
        self, method, path, *, body=None, headers=None, basic=False, soap=False
    ):
        headers = {"Accept-Encoding": "identity", **(headers or {})}
        if basic and self.username:
            if not self.https or ":" in self.username:
                raise ConnectorError("config")
            raw = f"{self.username}:{self.password}".encode()
            headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
        if self.https:
            try:
                context = ssl.create_default_context(cafile=self.ca_file)
            except (OSError, ValueError):
                raise ConnectorError("config") from None
            connection = http.client.HTTPSConnection(
                self.host, self.port, timeout=3, context=context
            )
        else:
            connection = http.client.HTTPConnection(self.host, self.port, timeout=3)
        response = None
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status in (401, 403):
                raise ConnectorError("auth")
            if response.status in (404, 405, 501):
                raise ConnectorError("unsupported")
            if response.status != 200 and not (soap and response.status == 500):
                code = "unavailable" if response.status >= 500 else "protocol"
                raise ConnectorError(code)
            yield response
        except (OSError, http.client.HTTPException):
            raise ConnectorError("unavailable") from None
        finally:
            if response is not None:
                response.close()
            connection.close()

    def post(self, path, body, content_type, *, basic=False, soap=False):
        with self.response(
            "POST",
            path,
            body=body,
            headers={"Content-Type": content_type},
            basic=basic,
            soap=soap,
        ) as response:
            data = response.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                raise ConnectorError("protocol")
            return data

    def service_path(self, url):
        """Allow media SOAP credentials only at the configured management origin."""
        parts = self.split_url(url)
        scheme = "https" if self.https else "http"
        if (
            parts.scheme != scheme
            or (parts.port or (443 if self.https else 80)) != self.port
        ):
            raise ConnectorError("unsupported")
        if not parts.path.startswith("/") or parts.path.startswith("//") or parts.query:
            raise ConnectorError("unsupported")
        return parts.path

    def split_url(self, url):
        text_value(url, limit=4096)
        if not url.isascii() or any(char in url for char in (" ", "\\", "#")):
            raise ConnectorError("protocol")
        try:
            parts = urlsplit(url)
            host = ipaddress.ip_address(parts.hostname or "")
            port = parts.port
        except ValueError:
            raise ConnectorError("protocol") from None
        if str(host) != self.host or parts.username is not None or port == 0:
            raise ConnectorError("unsupported")
        return parts

    def media_uri(self, url):
        parts = self.split_url(url)
        if parts.scheme not in ("rtsp", "rtsps"):
            raise ConnectorError("unsupported")
        authority = parts.netloc
        if self.username:
            user = quote(self.username, safe="")
            password = quote(self.password, safe="")
            authority = f"{user}:{password}@{authority}"
        return urlunsplit((parts.scheme, authority, parts.path, parts.query, ""))

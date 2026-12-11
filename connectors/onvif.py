"""Negotiate a reusable ONVIF Media1 RTSP source on one configured device."""

import base64
import datetime as dt
import hashlib
import re
import secrets as random
from xml.etree import ElementTree as ET

from matrix_connectors import ConnectorError, serve

from ._camera_http import Camera, text_value

SOAP = "http://www.w3.org/2003/05/soap-envelope"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
TYPES = "http://www.onvif.org/ver10/schema"
OASIS = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-"
SEC = OASIS + "wssecurity-secext-1.0.xsd"
UTIL = OASIS + "wssecurity-utility-1.0.xsd"
NS = {"s": SOAP, "dev": DEVICE, "media": MEDIA, "tt": TYPES}
DEVICE_PATH = "/onvif/device_service"


class PlainXML(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ConnectorError("protocol")


def child(parent, namespace, tag, text=None):
    element = ET.SubElement(parent, f"{{{namespace}}}{tag}")
    element.text = text
    return element


def request(camera, path, method):
    action = method.tag[1:].replace("}", "/")
    envelope = ET.Element(f"{{{SOAP}}}Envelope")
    if camera.username:
        header = child(envelope, SOAP, "Header")
        token = child(child(header, SEC, "Security"), SEC, "UsernameToken")
        nonce = random.token_bytes(24)
        created = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        # WS-Security UsernameToken Profile specifies SHA-1 for PasswordDigest.
        digest = hashlib.sha1(
            nonce + created.encode() + camera.password.encode(), usedforsecurity=False
        ).digest()
        child(token, SEC, "Username", camera.username)
        password = child(token, SEC, "Password", base64.b64encode(digest).decode())
        password.set("Type", OASIS + "username-token-profile-1.0#PasswordDigest")
        nonce_el = child(token, SEC, "Nonce", base64.b64encode(nonce).decode())
        nonce_el.set("EncodingType", OASIS + "soap-message-security-1.0#Base64Binary")
        child(token, UTIL, "Created", created)
    child(envelope, SOAP, "Body").append(method)
    raw = camera.post(
        path,
        ET.tostring(envelope, encoding="utf-8"),
        f'application/soap+xml; charset=utf-8; action="{action}"',
        soap=True,
    )
    try:
        response = ET.fromstring(raw, ET.XMLParser(target=PlainXML()))
    except (ET.ParseError, LookupError, ValueError):
        raise ConnectorError("protocol") from None
    if response.tag != f"{{{SOAP}}}Envelope":
        raise ConnectorError("protocol")
    fault = response.find("s:Body/s:Fault", NS)
    if fault is not None:
        codes = [
            v.text.rsplit(":", 1)[-1] for v in fault.iter(f"{{{SOAP}}}Value") if v.text
        ]
        if set(codes) & {
            "NotAuthorized",
            "FailedAuthentication",
            "InvalidSecurity",
            "MessageExpired",
        }:
            raise ConnectorError("auth")
        if "ActionNotSupported" in codes:
            raise ConnectorError("unsupported")
        raise ConnectorError("protocol")
    result = response.find(f"s:Body/{method.tag}Response", NS)
    if result is None:
        raise ConnectorError("protocol")
    return result


def media_lifetime(duration):
    """Convert a Media1 day/time duration to conservative whole seconds."""
    if duration is None:
        return None
    match = re.fullmatch(
        r"P(?:(\d{1,8})D)?(?:T(?:(\d{1,8})H)?(?:(\d{1,8})M)?(?:(\d{1,10})(?:\.(\d{1,9}))?S)?)?",
        duration,
    )
    if not match or not any(match.groups()[:4]) or duration.endswith("T"):
        raise ConnectorError("unsupported")
    days, hours, minutes, seconds = (int(value or 0) for value in match.groups()[:4])
    total = ((days * 24 + hours) * 60 + minutes) * 60 + seconds
    if total == 0 and not int(match.group(5) or 0):
        return None
    if total < 2:
        raise ConnectorError("unsupported")
    return min(total, 2**31 - 1)


def handle(operation, config, secrets):
    camera = Camera(config, secrets)
    if operation == "identify":
        info = request(
            camera, DEVICE_PATH, ET.Element(f"{{{DEVICE}}}GetDeviceInformation")
        )
        return {
            "id": f"onvif:{camera.authority}:{camera.port}",
            "manufacturer": text_value(
                info.findtext("dev:Manufacturer", namespaces=NS)
            ),
            "model": text_value(info.findtext("dev:Model", namespaces=NS)),
        }
    if operation != "resolve":
        raise ConnectorError("unsupported")
    get_caps = ET.Element(f"{{{DEVICE}}}GetCapabilities")
    child(get_caps, DEVICE, "Category", "Media")
    caps = request(camera, DEVICE_PATH, get_caps)
    addr = caps.findtext("dev:Capabilities/tt:Media/tt:XAddr", namespaces=NS)
    if not addr:
        raise ConnectorError("unsupported")
    path = camera.service_path(addr)
    result = request(camera, path, ET.Element(f"{{{MEDIA}}}GetProfiles"))
    profiles = [
        p
        for p in result.findall("media:Profiles", NS)
        if p.findtext("tt:VideoEncoderConfiguration/tt:Encoding", namespaces=NS)
        and p.get("token")
    ]
    if camera.profile:
        profiles = [p for p in profiles if p.get("token") == camera.profile]
    else:
        profiles.sort(
            key=lambda p: (
                p.findtext("tt:VideoEncoderConfiguration/tt:Encoding", namespaces=NS)
                != "H264"
            )
        )
    if not profiles:
        raise ConnectorError("unsupported")
    selected = profiles[0]
    token = text_value(selected.get("token"))
    get_uri = ET.Element(f"{{{MEDIA}}}GetStreamUri")
    setup = child(get_uri, MEDIA, "StreamSetup")
    child(setup, TYPES, "Stream", "RTP-Unicast")
    child(child(setup, TYPES, "Transport"), TYPES, "Protocol", "RTSP")
    child(get_uri, MEDIA, "ProfileToken", token)
    stream = request(camera, path, get_uri).find("media:MediaUri", NS)
    if stream is None:
        raise ConnectorError("protocol")
    for flag in ("InvalidAfterConnect", "InvalidAfterReboot"):
        value = stream.findtext(f"tt:{flag}", namespaces=NS)
        if value is not None and value not in ("0", "false"):
            raise ConnectorError("unsupported")
    lifetime = media_lifetime(stream.findtext("tt:Timeout", namespaces=NS))
    uri = camera.media_uri(stream.findtext("tt:Uri", namespaces=NS))
    return {
        **({"expires_in_seconds": lifetime} if lifetime is not None else {}),
        "uri": uri,
        "profile": token,
        "video": True,
        "audio": selected.find("tt:AudioEncoderConfiguration", NS) is not None,
    }


if __name__ == "__main__":
    serve(handle)

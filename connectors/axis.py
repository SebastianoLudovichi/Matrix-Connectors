"""Identify an Axis device and resolve its advertised VAPIX stream profile."""

import json
import re
from urllib.parse import parse_qsl, urlencode

from matrix_connectors import ConnectorError, serve

from ._camera_http import Camera, port_number, text_value


def call(camera, endpoint, method, version, params=None):
    request = {"apiVersion": version, "method": method}
    if params is not None:
        request["params"] = params
    raw = camera.post(
        endpoint, json.dumps(request).encode(), "application/json", basic=True
    )
    try:
        result = json.loads(raw)
    except (ValueError, RecursionError):
        raise ConnectorError("protocol") from None
    if not isinstance(result, dict):
        raise ConnectorError("protocol")
    if "error" in result:
        raise ConnectorError("unsupported")
    if not isinstance(result.get("data"), dict):
        raise ConnectorError("protocol")
    return result["data"]


def handle(operation, config, secrets):
    camera = Camera(config, secrets, {"media_port", "media_scheme"})
    scheme = config.get("media_scheme", "rtsp")
    if scheme not in ("rtsp", "rtsps"):
        raise ConnectorError("config")
    port = port_number(config.get("media_port", 554 if scheme == "rtsp" else 322))
    info = call(
        camera, "/axis-cgi/basicdeviceinfo.cgi", "getAllUnrestrictedProperties", "1.2"
    )
    properties = info.get("propertyList")
    if not isinstance(properties, dict):
        raise ConnectorError("protocol")
    brand = text_value(properties.get("Brand"))
    if brand.casefold() not in ("axis", "axis communications"):
        raise ConnectorError("unsupported")
    model = text_value(properties.get("ProdNbr") or properties.get("ProdShortName"))
    if operation == "identify":
        return {
            "id": f"axis:{camera.authority}:{camera.port}",
            "manufacturer": brand,
            "model": model,
        }
    if operation != "resolve":
        raise ConnectorError("unsupported")

    query = ""
    audio = None
    if camera.profile:
        data = call(
            camera,
            "/axis-cgi/streamprofile.cgi",
            "list",
            "1.0",
            {"streamProfileName": []},
        )
        profiles = data.get("streamProfile")
        if not isinstance(profiles, list):
            raise ConnectorError("protocol")
        selected = next(
            (
                p
                for p in profiles
                if isinstance(p, dict) and p.get("name") == camera.profile
            ),
            None,
        )
        if selected is None:
            raise ConnectorError("unsupported")
        parameters = selected.get("parameters", "")
        if not isinstance(parameters, str):
            raise ConnectorError("protocol")
        try:
            values = dict(parse_qsl(parameters, max_num_fields=128))
        except ValueError:
            raise ConnectorError("protocol") from None
        audio = {"1": True, "0": False}.get(values.get("audio"))
        options = {"streamprofile": camera.profile}
        if "camera" in values:
            if not re.fullmatch(r"[1-9][0-9]{0,4}", values["camera"]):
                raise ConnectorError("unsupported")
            options["camera"] = values["camera"]
        query = "?" + urlencode(options)
    uri = camera.media_uri(
        f"{scheme}://{camera.authority}:{port}/axis-media/media.amp{query}"
    )
    return {
        "uri": uri,
        "profile": camera.profile or "default",
        "video": True,
        "audio": audio,
    }


if __name__ == "__main__":
    serve(handle)

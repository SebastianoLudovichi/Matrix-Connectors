"""Exercise an explicitly selected local Matrix test desktop with the loopback simulator."""

import argparse
import json
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from matrix_connectors.host import (
    MatrixError,
    invoke,
    native,
    refresh,
    register,
    supports_stdin,
    valid_id,
)
from tools.bundle import build


def frame(binary, camera, destination):
    deadline = time.monotonic() + 75
    while time.monotonic() < deadline:
        proc = subprocess.run(
            [binary, "api", "frame", camera, str(destination)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=32,
            check=False,
        )
        if proc.returncode == 0:
            data = destination.read_bytes()
            if data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
                return len(data)
            raise RuntimeError("invalid JPEG from Matrix")
        time.sleep(1)
    raise RuntimeError("no fresh frame from Matrix")


def check_installed(binary, connector, config, credentials, interpreter):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        package = root / "package"
        build(connector, package)
        reply = native(
            binary,
            "connector-install",
            data={
                "name": f"Connector lab {connector}",
                "package": str(package),
                "interpreter": str(Path(interpreter).absolute()),
                "config": config,
                "secrets": credentials,
            },
        )
        instance = reply.get("id")
        if not valid_id(instance):
            raise RuntimeError("desktop did not return the test instance ID")
        try:
            if reply.get("enabled") is not False:
                raise RuntimeError("package must be installed disabled")
            native(binary, "connector-enable", instance)
            deadline = time.monotonic() + 75
            while time.monotonic() < deadline:
                status = native(binary, "connector", instance)
                if status.get("state") == "ready" and valid_id(status.get("camera_id")):
                    break
                time.sleep(1)
            else:
                raise RuntimeError(f"{connector} did not reach ready state")
            size = frame(binary, status["camera_id"], root / "frame.jpg")
            if status.get("relay_active") is not (connector == "mjpeg"):
                raise RuntimeError("unexpected relay lifecycle")
            print(
                json.dumps(
                    {
                        "connector": connector,
                        "jpeg_bytes": size,
                        "renewal_seconds": status.get("renewal_seconds"),
                        "audio_advertised": status.get("audio"),
                    }
                ),
                flush=True,
            )
            if (
                native(binary, "connector-disable", instance).get("enabled")
                is not False
            ):
                raise RuntimeError("desktop did not disable the test instance")
        finally:
            removed = native(binary, "connector-uninstall", instance)
            if removed.get("id") != instance or removed.get("removed") is not True:
                raise RuntimeError("desktop did not confirm test instance removal")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--matric", required=True, help="path or name of the installed test desktop CLI"
    )
    parser.add_argument(
        "--api-port", default=18080, type=int, help="local simulator ONVIF port"
    )
    parser.add_argument(
        "--installed",
        action="store_true",
        help="install, activate, inspect and remove all three simulator packages",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="permanent interpreter for installed test packages, including PyGObject for MJPEG",
    )
    parser.add_argument("--rtsp-port", default=18554, type=int)
    parser.add_argument("--relay-port", default=18555, type=int)
    args = parser.parse_args()
    status = native(args.matric, "status")
    if not status.get("enabled"):
        raise MatrixError("Open the test desktop and enable its local API.")
    cfg = {"host": "127.0.0.1", "https": False, "port": args.api_port}
    identity = invoke("onvif", "identify", cfg, {})
    if (identity["manufacturer"], identity["model"]) != ("Fixture", "Simulated Camera"):
        raise RuntimeError("expected the local synthetic camera")
    if args.installed:
        for connector, config, credentials in (
            ("axis", cfg | {"media_port": args.rtsp_port, "profile": "Lab"}, {}),
            ("onvif", cfg, {}),
            (
                "mjpeg",
                cfg | {"relay_port": args.relay_port, "path": "/mjpeg"},
                {"relay_token": secrets.token_urlsafe(32)},
            ),
        ):
            check_installed(args.matric, connector, config, credentials, args.python)
        return
    media = invoke("onvif", "resolve", cfg, {})
    if "expires_in_seconds" in media:
        raise RuntimeError("Use --installed when testing the rotating simulator")
    uri = media["uri"]
    camera = register(args.matric, uri, "Connector lab")
    print(json.dumps({"test_camera": camera}), flush=True)
    try:
        with tempfile.TemporaryDirectory() as folder:
            size = frame(args.matric, camera, Path(folder) / "frame.jpg")
        rotatable = supports_stdin(args.matric)
        if rotatable:
            refresh(args.matric, uri, camera)
        print(
            json.dumps({"jpeg_bytes": size, "refresh_checked": rotatable}), flush=True
        )
    finally:
        removed = native(args.matric, "camera-remove", camera)
        if removed.get("id") != camera or removed.get("removed") is not True:
            raise RuntimeError("Matrix did not confirm removal of the test camera")
        print("Test registration removed.", flush=True)


if __name__ == "__main__":
    main()

"""Exercise an explicitly selected local Matrix test desktop with the loopback simulator."""

import argparse
import json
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
)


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--matric", required=True, help="path or name of the installed test desktop CLI"
    )
    parser.add_argument(
        "--api-port", default=18080, type=int, help="local simulator ONVIF port"
    )
    args = parser.parse_args()
    status = native(args.matric, "status")
    if not status.get("enabled"):
        raise MatrixError("Open the test desktop and enable its local API.")
    cfg = {"host": "127.0.0.1", "https": False, "port": args.api_port}
    identity = invoke("onvif", "identify", cfg, {})
    if (identity["manufacturer"], identity["model"]) != ("Fixture", "Simulated Camera"):
        raise RuntimeError("expected the local synthetic camera")
    uri = invoke("onvif", "resolve", cfg, {})["uri"]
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

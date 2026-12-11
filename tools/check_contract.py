"""Validate v1 JSON Schema and real template wire replies (CI uses python3-jsonschema)."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]


def check():
    schema = json.loads((ROOT / "contracts/v1.json").read_text("utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    request = {
        "version": 1,
        "op": "identify",
        "config": {"fixture": True},
        "secrets": {},
    }
    for operation, fields in (
        ("identify", {"id", "manufacturer", "model"}),
        ("resolve", {"uri", "video", "audio", "profile"}),
        ("unknown", set()),
    ):
        payload = {**request, "op": operation}
        if validator.is_valid(payload) != bool(fields):
            raise ValueError(f"schema disagrees about example request {operation}")
        reply = subprocess.run(
            [sys.executable, "-m", "examples.template"],
            cwd=ROOT,
            input=json.dumps(payload).encode("utf-8") + b"\n",
            stdout=subprocess.PIPE,
            check=True,
            timeout=10,
        )
        body = json.loads(reply.stdout)
        validator.validate(body)
        if fields and (
            body["ok"] is not True or not fields.issubset(body.get("result", {}))
        ):
            raise ValueError(f"invalid example output for {operation}")
        if not fields and (body["ok"] is not False or body["error"] != "unsupported"):
            raise ValueError("invalid example error output")
    for invalid in (
        {"version": 1, "ok": True, "result": {}},
        {"version": 1, "ok": False, "error": "unexpected"},
        {**request, "version": 0},
        {**request, "config": []},
        {**request, "secrets": None},
    ):
        if validator.is_valid(invalid):
            raise ValueError("schema accepted an invalid wire message")
    package_schema = json.loads((ROOT / "contracts/package-v1.json").read_text("utf-8"))
    Draft202012Validator.check_schema(package_schema)
    package_validator = Draft202012Validator(package_schema)
    template = json.loads((ROOT / "examples/manifest.json").read_text("utf-8"))
    package_validator.validate(template)
    for path in template["files"]:
        if not (ROOT / path).is_file():
            raise ValueError("incomplete translator template")
    for invalid in (
        {"refresh_seconds": 4},
        {"runtime": "shell"},
        {"files": ["../outside"]},
    ):
        if package_validator.is_valid({**template, **invalid}):
            raise ValueError("invalid package accepted")
    with tempfile.TemporaryDirectory() as tmp:
        for connector in ("axis", "onvif", "mjpeg"):
            directory = Path(tmp) / connector
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/bundle.py"),
                    connector,
                    str(directory),
                ],
                check=True,
            )
            package_validator.validate(
                json.loads((directory / "manifest.json").read_text("utf-8"))
            )
    print("The protocol schema and example wire responses passed validation.")


if __name__ == "__main__":
    check()

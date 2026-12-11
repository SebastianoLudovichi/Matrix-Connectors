"""Validate v1 JSON Schema and real template wire replies (CI uses python3-jsonschema)."""

import json
import subprocess
import sys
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
    print("The protocol schema and example wire responses passed validation.")


if __name__ == "__main__":
    check()

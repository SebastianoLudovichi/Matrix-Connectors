"""Invoke explicitly selected connectors and the installed local Matrix CLI."""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

from .protocol import (
    CODES,
    LIMIT,
    VERSION,
    ConnectorError,
    decode,
    encode,
    result,
    versioned,
)

ROOT = Path(__file__).resolve().parents[1]
CAMERA_ID = re.compile(r"[A-Za-z0-9._:-]{1,180}")
LEVELS = {"experimental", "simulated", "community-hardware", "official"}
BOOTSTRAP = "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_module(sys.argv[2],run_name='__main__')"


class MatrixError(Exception):
    pass


def registry():
    records = json.loads((ROOT / "compatibility.json").read_text(encoding="utf-8"))
    if records.get("version") != 1:
        raise ValueError("unsupported registry version")
    entries = {}
    for row in records["connectors"]:
        key = row["id"]
        if (
            not re.fullmatch(r"[a-z][a-z0-9_]{0,48}", key)
            or key in entries
            or row["level"] not in LEVELS
        ):
            raise ValueError("invalid registry entry")
        if not (ROOT / "connectors" / (key + ".py")).is_file():
            raise ValueError("missing connector")
        if not isinstance(row["hardware"], list) or not row["evidence"]:
            raise ValueError("missing evidence")
        if row["level"] in {"community-hardware", "official"} and not row["hardware"]:
            raise ValueError("hardware evidence required")
        for model in row["hardware"]:
            if (
                not isinstance(model, dict)
                or not all(
                    isinstance(model.get(k), str) and model[k].strip()
                    for k in (
                        "manufacturer",
                        "model",
                        "firmware",
                        "os",
                        "revision",
                        "evidence",
                    )
                )
                or not model["evidence"].startswith("https://")
                or not isinstance(model.get("features"), dict)
                or not model["features"]
            ):
                raise ValueError("incomplete hardware report")
        entries[key] = row
    return entries


class _Reply(asyncio.SubprocessProtocol):
    def __init__(self, limit, done, closed):
        self.closed = closed
        self.limit = limit
        self.done = done
        self.data = bytearray()

    def pipe_data_received(self, fd, data):
        if self.done.done():
            return
        if len(self.data) + len(data) > self.limit:
            self.done.set_exception(ValueError("response too large"))
        else:
            self.data.extend(data)

    def connection_lost(self, exc):
        self.closed.set_result(None)
        if not self.done.done():
            if exc is None:
                self.done.set_result(bytes(self.data))
            else:
                self.done.set_exception(exc)


async def _exchange(command, body, env, limit, timeout):
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    closed = loop.create_future()
    transport, _ = await loop.subprocess_exec(
        lambda: _Reply(limit, done, closed),
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    try:
        stdin = transport.get_pipe_transport(0)
        stdin.write(body)
        stdin.close()
        data = await asyncio.wait_for(done, timeout)
        if transport.get_returncode() != 0 or not data.endswith(b"\n"):
            raise ValueError("process failed")
        return data
    finally:
        transport.close()
        await closed


def invoke(connector, operation, config, secrets, *, executable=None, timeout=25):
    request = encode(
        {"version": VERSION, "op": operation, "config": config, "secrets": secrets}
    )
    if executable:
        path = Path(executable)
        if not path.is_absolute() or not path.is_file():
            raise ConnectorError("config")
        cmd = [str(path)]
    else:
        if connector not in registry():
            raise ConnectorError("config")
        cmd = [
            sys.executable,
            "-I",
            "-B",
            "-c",
            BOOTSTRAP,
            str(ROOT),
            "connectors." + connector,
        ]
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}
    }
    try:
        reply = decode(asyncio.run(_exchange(cmd, request, env, LIMIT, timeout)))
    except TimeoutError:
        raise ConnectorError("unavailable") from None
    except (OSError, ValueError):
        raise ConnectorError("protocol") from None
    if not versioned(reply) or type(reply.get("ok")) is not bool:
        raise ConnectorError("protocol")
    if not reply["ok"]:
        code = reply.get("error")
        raise ConnectorError(
            code if isinstance(code, str) and code in CODES else "protocol"
        )
    return result(operation, reply.get("result"))


def valid_id(value):
    return (
        isinstance(value, str)
        and CAMERA_ID.fullmatch(value)
        and value not in (".", "..")
    )


def native(binary, action, camera_id=None, data=None):
    args = [binary, "api", action]
    if camera_id is not None:
        if not valid_id(camera_id):
            raise ConnectorError("config")
        args.append(camera_id)
    if data is not None:
        args.append("-")
    try:
        raw = asyncio.run(
            _exchange(args, encode(data) if data is not None else b"", None, 65536, 35)
        )
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            raise TypeError()
        return obj
    except (OSError, TypeError, ValueError, TimeoutError, RecursionError):
        raise MatrixError(
            "Matrix command failed. Check the session, API access and CLI version."
        ) from None


def supports_stdin(binary):
    try:
        help_text = asyncio.run(
            _exchange([binary, "api", "help"], b"", None, 16384, 10)
        )
    except (OSError, ValueError, TimeoutError):
        raise MatrixError("Cannot read the local Matrix CLI capabilities.") from None
    for line in help_text.splitlines():
        if line == b"matric api camera-add CAMERA_JSON|-":
            return True
        if line == b"matric api camera-add CAMERA_JSON":
            return False
    raise MatrixError("Unrecognized Matrix camera CLI. Run matric api help.")


def register(binary, uri, name):
    data = {"name": name, "rtsp_url": uri}
    if supports_stdin(binary):
        obj = native(binary, "camera-add", data=data)
    else:
        from .legacy import LegacyError, register_legacy

        status = native(binary, "status")
        if not status.get("enabled") or not isinstance(status.get("endpoint"), str):
            raise MatrixError("Open Matrix and enable its local API.")
        try:
            obj = register_legacy(status["endpoint"], data)
        except LegacyError:
            raise MatrixError(
                "Matrix v1 admission failed. Check the local API and existing cameras."
            ) from None
    if not valid_id(obj.get("id")):
        raise MatrixError("Matrix returned an invalid camera ID.")
    return obj["id"]


def refresh(binary, uri, camera_id):
    if not supports_stdin(binary):
        raise MatrixError(
            "This desktop supports registration. A newer desktop is required for locator refresh."
        )
    obj = native(binary, "camera-update", camera_id, {"rtsp_url": uri})
    if obj.get("id") != camera_id:
        raise MatrixError("Matrix did not confirm the requested camera ID.")

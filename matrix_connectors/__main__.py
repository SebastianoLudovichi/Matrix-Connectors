"""Run with python -m matrix_connectors from the extracted distribution."""

import argparse
import getpass
import json
import sys
import time
import warnings
from pathlib import Path

from .host import (
    ROOT,
    MatrixError,
    invoke,
    native,
    refresh,
    register,
    registry,
    supports_stdin,
    valid_id,
)
from .protocol import CODES, LIMIT, OPERATIONS, VERSION, ConnectorError, valid_text

GUIDE = {
    "config": "Check the connector settings, local address and profile.",
    "auth": "Check device credentials, read permissions and device clock.",
    "unavailable": "Check device power, network, service port and certificate trust.",
    "unsupported": "Check the device media service and supported stream profiles.",
    "protocol": "Run conformance tests and check the connector protocol version.",
}


def output(obj):
    print(json.dumps(obj, ensure_ascii=True), flush=True)


def mapping(stream):
    try:
        raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise TypeError()
        return data
    except (TypeError, ValueError, RecursionError):
        raise ConnectorError("config") from None


def args_for(argv):
    parser = argparse.ArgumentParser(
        description="Manage local camera connectors for Matrix."
    )
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("check", help="check the distribution and protocol offline")
    subs.add_parser("list", help="list bundled connectors and evidence levels")
    doctor = subs.add_parser("doctor", help="read the state of the local Matrix API")
    doctor.add_argument("--matric", default="matric")
    for op in ("diagnose", "register", "refresh", "watch"):
        sub = subs.add_parser(op)
        sub.add_argument("connector", help="registry ID or a label with --exec")
        sub.add_argument(
            "--exec",
            dest="executable",
            metavar="ABSOLUTE_PATH",
            help="explicitly run a trusted external executable",
        )
        sub.add_argument("--config", required=True, type=Path)
        group = sub.add_mutually_exclusive_group()
        group.add_argument("--user", help="prompt for the camera password")
        group.add_argument(
            "--credentials-stdin",
            action="store_true",
            help="read a private JSON object from standard input",
        )
        if op != "diagnose":
            sub.add_argument("--matric", default="matric")
        if op == "register":
            sub.add_argument("--name", required=True)
        if op in ("watch", "refresh"):
            sub.add_argument("--id", required=True)
        if op == "watch":
            sub.add_argument(
                "--interval",
                default=60,
                type=int,
                help="seconds between resolutions (10–3600)",
            )
    return parser.parse_args(argv)


def check():
    schema = json.loads((ROOT / "contracts/v1.json").read_text(encoding="utf-8"))
    defs = schema["$defs"]
    if (
        defs["request"]["properties"]["op"]["enum"] != list(OPERATIONS)
        or defs["version"]["const"] != VERSION
        or defs["failure"]["properties"]["error"]["enum"] != list(CODES)
    ):
        raise ValueError("schema and SDK disagree")
    rows = registry()
    for row in rows.values():
        if not (ROOT / row["evidence"]).is_file():
            raise ValueError("missing evidence")
    output({"protocol": VERSION, "connectors": sorted(rows)})


def main(argv=None):
    args = args_for(argv)
    if args.action == "check":
        check()
        return 0
    if args.action == "list":
        output(
            [
                {"id": k, "level": v["level"], "hardware": v["hardware"]}
                for k, v in registry().items()
            ]
        )
        return 0
    if args.action == "doctor":
        status = native(args.matric, "status")
        output(
            {
                "desktop_running": status.get("running") is True,
                "api_enabled": status.get("enabled") is True,
            }
        )
        return 0 if status.get("enabled") is True else 1
    try:
        with args.config.open("rb") as stream:
            config = mapping(stream)
    except OSError:
        raise ConnectorError("config") from None
    secrets = {}
    if args.credentials_stdin:
        secrets = mapping(sys.stdin.buffer)
    elif args.user:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                secrets = {
                    "username": args.user,
                    "password": getpass.getpass("Camera password: "),
                }
        except (getpass.GetPassWarning, EOFError):
            raise ConnectorError("config") from None
    if args.action == "register" and not valid_text(args.name, 100):
        raise ConnectorError("config")
    if args.action in ("refresh", "watch") and not valid_id(args.id):
        raise ConnectorError("config")
    if args.action == "watch" and not 10 <= args.interval <= 3600:
        raise ConnectorError("config")

    def request(op):
        return invoke(args.connector, op, config, secrets, executable=args.executable)

    if args.action == "diagnose":
        request("identify")
        source = request("resolve")
        output(
            {
                "identified": True,
                "resolved": True,
                "video": True,
                "audio": source["audio"],
                "scheme": source["uri"].split(":", 1)[0],
            }
        )
        return 0
    if args.action == "register":
        output(
            {"camera_id": register(args.matric, request("resolve")["uri"], args.name)}
        )
        return 0
    if args.action == "refresh":
        refresh(args.matric, request("resolve")["uri"], args.id)
        output({"camera_id": args.id, "state": "refreshed"})
        return 0

    if not supports_stdin(args.matric):
        raise MatrixError(
            "A newer desktop is required to watch rotating camera locators."
        )
    previous = None
    delay = args.interval
    while True:
        try:
            uri = request("resolve")["uri"]
            if uri != previous:
                refresh(args.matric, uri, args.id)
                previous = uri
            output({"state": "resolved", "camera_id": args.id})
            delay = args.interval
        except ConnectorError as exc:
            if exc.code != "unavailable":
                raise
            output({"state": "retrying", "error": exc.code})
            delay = min(3600, delay * 2)
        except MatrixError:
            output({"state": "retrying", "error": "matrix"})
            delay = min(3600, delay * 2)
        time.sleep(delay)


def entry():
    try:
        return main()
    except ConnectorError as exc:
        print(f"{exc.code}: {GUIDE[exc.code]}", file=sys.stderr)
        return 2
    except MatrixError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except (ValueError, KeyError, OSError):
        print("Invalid distribution or unavailable local resource.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(entry())

"""Run with python -m matrix_connectors from the extracted distribution."""

import argparse
import getpass
import json
import sys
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
    install = subs.add_parser(
        "install",
        help="install a local connector package into Matric (initially disabled)",
    )
    install.add_argument("package", type=Path)
    install.add_argument("--name", required=True)
    install.add_argument("--config", required=True, type=Path)
    install.add_argument("--matric", default="matric")
    install.add_argument(
        "--python", type=Path, help="permanent interpreter for Python packages"
    )
    secrets = install.add_mutually_exclusive_group()
    secrets.add_argument("--user")
    secrets.add_argument("--credentials-stdin", action="store_true")
    for op in ("diagnose", "register", "refresh"):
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
        if op == "refresh":
            sub.add_argument("--id", required=True)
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
    if args.action == "install":
        package = args.package.resolve(strict=True)
        with (package / "manifest.json").open("rb") as manifest_file:
            manifest = mapping(manifest_file)
        data = {
            "package": str(package),
            "name": args.name,
            "config": config,
            "secrets": secrets,
        }
        if manifest.get("runtime") == "python":
            data["interpreter"] = str((args.python or Path(sys.executable)).absolute())
        if not valid_text(args.name, 100):
            raise ConnectorError("config")
        reply = native(args.matric, "connector-install", data=data)
        if not valid_id(reply.get("id")) or reply.get("enabled") is not False:
            raise MatrixError("Desktop did not confirm a disabled installation.")
        output({"id": reply["id"], "enabled": False})
        return 0
    if args.action == "register" and not valid_text(args.name, 100):
        raise ConnectorError("config")
    if args.action == "refresh" and not valid_id(args.id):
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
    source = request("resolve")
    if "expires_in_seconds" in source:
        raise MatrixError(
            "Install and enable this connector in Matric to renew its expiring locator."
        )
    if args.action == "register":
        output({"camera_id": register(args.matric, source["uri"], args.name)})
        return 0
    refresh(args.matric, source["uri"], args.id)
    output({"camera_id": args.id, "state": "refreshed"})
    return 0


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

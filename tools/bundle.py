"""Build an explicit source package for voluntary native desktop installation."""

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = ["matrix_connectors/__init__.py", "matrix_connectors/protocol.py"]


def reference_manifest(connector):
    registry = json.loads((ROOT / "compatibility.json").read_text("utf-8"))
    row = next(
        (item for item in registry["connectors"] if item["id"] == connector), None
    )
    if row is None:
        raise ValueError("unknown connector")
    spec = dict(row["package"])
    return {
        "version": 1,
        "id": connector,
        "runtime": "python",
        **spec,
        "files": [*SDK, "LICENSE", *spec["files"]],
    }


def build(connector, destination, refresh_seconds=None, *, source_root=None):
    if Path(connector).suffix == ".json":
        filename = Path(connector)
        manifest = json.loads(filename.read_text("utf-8"))
        root = Path(source_root or filename.parent).resolve(strict=True)
    else:
        if source_root is not None:
            raise ValueError("a source root requires a local manifest")
        manifest = reference_manifest(connector)
        root = ROOT
    files = manifest["files"]
    if (
        manifest.get("version") != 1
        or manifest.get("runtime") not in {"executable", "python"}
        or not isinstance(files, list)
        or not 1 <= len(files) <= 128
        or not all(
            isinstance(f, str)
            and len(f) <= 240
            and all(
                re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part)
                for part in f.split("/")
            )
            for f in files
        )
        or len(files) != len({f.lower() for f in files})
        or "manifest.json" in {f.lower() for f in files}
        or manifest["entrypoint"] not in files
        or manifest.get("relay_entrypoint", manifest["entrypoint"]) not in files
    ):
        raise ValueError("invalid package manifest")
    if refresh_seconds is not None:
        if not 5 <= refresh_seconds <= 86400:
            raise ValueError("refresh interval must be 5–86400 seconds")
        manifest["refresh_seconds"] = refresh_seconds
    destination = Path(destination).absolute()
    if destination.exists():
        raise FileExistsError("choose a new output directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        stage = Path(temporary) / "bundle"
        stage.mkdir()
        total = 0
        for member in files:
            src = root / member
            if (
                Path(member).is_absolute()
                or ".." in Path(member).parts
                or not src.is_file()
                or src.resolve() != src
            ):
                raise ValueError("invalid package member")
            size = src.stat().st_size
            total += size
            if size > 16 * 1024**2 or total > 64 * 1024**2:
                raise ValueError("package exceeds file size limits")
            target = stage / member
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(destination)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("connector", help="registry ID or local manifest .json path")
    parser.add_argument(
        "--source-root",
        type=Path,
        help="file base for a local manifest (default: manifest directory)",
    )
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--refresh-seconds",
        type=int,
        help="provide a periodic resolver for a device with rotating URIs",
    )
    args = parser.parse_args()
    build(
        args.connector,
        args.destination,
        args.refresh_seconds,
        source_root=args.source_root,
    )

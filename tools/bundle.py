"""Build an explicit source package for voluntary native desktop installation."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = ["matrix_connectors/__init__.py", "matrix_connectors/protocol.py"]


def build(connector, destination, refresh_seconds=None):
    registry = json.loads((ROOT / "compatibility.json").read_text("utf-8"))
    row = next(
        (item for item in registry["connectors"] if item["id"] == connector), None
    )
    if row is None:
        raise ValueError("unknown connector")
    spec = dict(row["package"])
    files = [*SDK, "LICENSE", *spec.pop("files")]
    if (
        len(files) != len(set(files))
        or spec["entrypoint"] not in files
        or spec.get("relay_entrypoint", spec["entrypoint"]) not in files
    ):
        raise ValueError("invalid package members")
    manifest = {
        "version": 1,
        "id": connector,
        "runtime": "python",
        **spec,
        "files": files,
    }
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
        for member in files:
            src = ROOT / member
            if (
                Path(member).is_absolute()
                or ".." in Path(member).parts
                or not src.is_file()
                or src.resolve() != src
            ):
                raise ValueError("invalid package member")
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
    parser.add_argument("connector")
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--refresh-seconds",
        type=int,
        help="provide a periodic resolver for a device with rotating URIs",
    )
    args = parser.parse_args()
    build(args.connector, args.destination, args.refresh_seconds)

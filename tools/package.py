"""Build the reviewed community source kit from exactly the Git index."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from public_files import audit, git, snapshot


def build(destination):
    audit()
    files = snapshot()
    required = {"LICENSE", "README.md", "contracts/v1.json", "compatibility.json"}
    if not required.issubset(files):
        raise ValueError("stage the complete public kit before building")
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / "matrix-connectors.zip"
    with tempfile.NamedTemporaryFile(dir=destination, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        with ZipFile(temporary, "w") as output:
            for name, oid in sorted(files.items()):
                if name.startswith(".") or name == "ruff.toml":
                    continue
                info = ZipInfo(f"matrix-connectors/{name}", (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.compress_type = ZIP_DEFLATED
                output.writestr(info, git("cat-file", "blob", oid))
        os.replace(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    (destination / "SHA256SUMS").write_bytes(
        f"{checksum}  {archive.name}\n".encode("ascii")
    )
    print(f"Built {archive.name} (sha256 {checksum})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("dist"))
    build(parser.parse_args().out)

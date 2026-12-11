"""Smoke-test the portable bundle in a directory outside the checkout."""

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

archive = Path("dist/matrix-connectors.zip")
actual = hashlib.sha256(archive.read_bytes()).hexdigest()
expected = archive.with_name("SHA256SUMS").read_text("ascii").split()[0]
if actual != expected:
    raise ValueError("unexpected archive digest")

with tempfile.TemporaryDirectory() as temporary:
    with ZipFile(archive) as bundle:
        bundle.extractall(temporary)
    subprocess.run(
        [sys.executable, "-m", "matrix_connectors", "check"],
        cwd=Path(temporary) / "matrix-connectors",
        env={k: v for k, v in os.environ.items() if k.upper() != "PYTHONPATH"},
        timeout=45,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "tools/bundle.py",
            "mjpeg",
            str(Path(temporary) / "camera-package"),
        ],
        cwd=Path(temporary) / "matrix-connectors",
        timeout=45,
        check=True,
    )

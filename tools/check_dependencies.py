"""Enforce the runtime dependency boundary and audit the pinned CI formatter."""

import argparse
import ast
import json
import re
import sys
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_runtime():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    if project.get("dependencies") or "dependencies" in project.get("dynamic", []):
        raise ValueError("runtime dependencies require an explicit review")
    roots = ("matrix_connectors", "connectors", "examples")
    base = set(sys.stdlib_module_names) | set(roots) | {"__future__"}
    for source in sorted(
        path for root in roots for path in (ROOT / root).rglob("*.py")
    ):
        allowed = base
        if source.relative_to(ROOT).as_posix() == "connectors/mjpeg_relay.py":
            allowed = base | {"gi"}
        tree = ast.parse(source.read_text("utf-8"))
        for node in ast.walk(tree):
            names = ()
            if isinstance(node, ast.Import):
                names = [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                names = [node.module]
            for name in names:
                if name.partition(".")[0] not in allowed:
                    relative = source.relative_to(ROOT)
                    raise ValueError(f"undeclared runtime import {name} in {relative}")


def check_ci(online):
    lock = (ROOT / "tools" / "requirements-ci.txt").read_text("utf-8")
    requirement = " ".join(
        line.removesuffix("\\").strip()
        for line in lock.splitlines()
        if line.strip() and not line.startswith("#")
    )
    parsed = re.fullmatch(
        r"ruff==([0-9]+\.[0-9]+\.[0-9]+)(?:\s+--hash=sha256:[0-9a-f]{64})+",
        requirement,
    )
    if not parsed:
        raise ValueError("expected a single pinned CI dependency with wheel hashes")
    if online:
        version = parsed.group(1)
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/ruff/{version}/json", timeout=20
        ) as response:
            record = json.load(response)
        advisories = [
            entry["id"]
            for entry in record["vulnerabilities"]
            if not entry.get("withdrawn")
        ]
        hashes = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", requirement))
        wheels = {
            item["digests"]["sha256"]
            for item in record["urls"]
            if not item["yanked"] and item["packagetype"] == "bdist_wheel"
        }
        if advisories or hashes - wheels:
            raise ValueError(f"CI dependency review failed, advisories {advisories}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="query PyPI advisories")
    check_runtime()
    check_ci(parser.parse_args().online)
    print("Dependency checks passed.")

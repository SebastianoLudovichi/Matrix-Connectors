"""Check publishable paths and text in the index or throughout reachable Git history."""

import argparse
import re
import subprocess
import sys
from pathlib import PurePosixPath

ROOT_FILES = {
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "NOTICE",
    "README.md",
    "SECURITY.md",
    "compatibility.json",
    "pyproject.toml",
    "ruff.toml",
}
TREES = {
    ".github": {".md", ".yml", ".yaml"},
    "connectors": {".py", ".json", ".md"},
    "contracts": {".json", ".md"},
    "docs": {".md", ".json"},
    "examples": {".py", ".json", ".md"},
    "matrix_connectors": {".py", ".json"},
    "tests": {".py", ".json", ".md"},
    "tools": {".py", ".md"},
}
EXCEPTIONS = {".github/CODEOWNERS", "tools/requirements-ci.txt"}
MAX_BYTES = 1_048_576
# These high-confidence checks complement human review. Never echo a matching line.
SENSITIVE = (
    rb"-----BEGIN (?:[A-Z0-9 ]*PRIVATE KEY|OPENSSH PRIVATE KEY)-----",
    rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b",
    rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    rb"\bxox[baprs]-[A-Za-z0-9-]{20,}\b",
    rb"(?:/home/|/Users/|[A-Za-z]:\\Users\\)[A-Za-z0-9_.-]+[/\\]",
)


def git(*args):
    return subprocess.check_output(["git", *args])


def sensitive(content):
    return any(re.search(pattern, content) for pattern in SENSITIVE)


def check_file(name, content):
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or any(ord(char) < 32 for char in name)
    ):
        raise ValueError("unsafe repository path")
    allowed = name in ROOT_FILES or name in EXCEPTIONS
    if len(path.parts) > 1 and path.suffix in TREES.get(path.parts[0], set()):
        allowed = all(not part.startswith(".") for part in path.parts[1:])
    if not allowed:
        raise ValueError(f"unreviewed publish path: {name}")
    if len(content) > MAX_BYTES or b"\0" in content:
        raise ValueError(f"oversized or binary file: {name}")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"expected UTF-8 text: {name}") from None
    if sensitive(content):
        raise ValueError(f"possible secret or absolute user path: {name}")


def entries(blob, *, index):
    for record in blob.split(b"\0"):
        if not record:
            continue
        header, raw_name = record.split(b"\t", 1)
        mode, second, third = header.decode("ascii").split()
        if mode not in {"100644", "100755"}:
            raise ValueError("links and submodules are outside the release format")
        if index and third != "0":
            raise ValueError("resolve index conflicts before packaging")
        yield raw_name.decode("utf-8"), second if index else third


def snapshot():
    return dict(entries(git("ls-files", "--stage", "-z"), index=True))


def check_metadata():
    for commit in git("rev-list", "--all").decode("ascii").splitlines():
        metadata = (
            git("show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce", commit)
            .strip()
            .split(b"\0")
        )
        for name, address in zip(metadata[::2], metadata[1::2], strict=True):
            if name.lower() == b"sebastianoludovichi" and not address.lower().endswith(
                b"@users.noreply.github.com"
            ):
                raise ValueError(
                    f"use the maintainer's GitHub noreply address in {commit[:12]}"
                )
        if sensitive(git("cat-file", "commit", commit)):
            raise ValueError(f"possible sensitive commit metadata in {commit[:12]}")
    tags = git("for-each-ref", "--format=%(objecttype) %(objectname)", "refs/tags")
    for line in tags.decode("ascii").splitlines():
        kind, oid = line.split()
        if kind == "tag" and sensitive(git("cat-file", "tag", oid)):
            raise ValueError(f"possible sensitive tag metadata in {oid[:12]}")


def audit(history=False):
    snapshots = [snapshot().items()]
    if history:
        check_metadata()
        trees = set(git("log", "--all", "--format=%T").decode().split())
        snapshots.extend(
            entries(git("ls-tree", "-r", "-z", tree), index=False) for tree in trees
        )
    checked = set()
    for tree in snapshots:
        for name, oid in tree:
            key = name, oid
            if key not in checked:
                size = int(git("cat-file", "-s", oid))
                if size > MAX_BYTES:
                    raise ValueError(f"oversized file: {name}")
                check_file(name, git("cat-file", "blob", oid))
                checked.add(key)
    if not checked:
        raise ValueError("no staged or committed files to review")
    return len(checked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    try:
        print(f"Checked {audit(args.history)} distinct path/blob pairs.")
    except (ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))

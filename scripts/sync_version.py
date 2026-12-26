from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import tomllib

PYPROJECT = Path("pyproject.toml")
UPSTREAM_CMAKE = Path("upstream/CMakeLists.txt")


def read_upstream_version() -> str:
    content = UPSTREAM_CMAKE.read_text(encoding="utf-8")
    match = re.search(
        r"project\(\s*winflexbison\s+VERSION\s+([0-9]+(?:\.[0-9]+)*)", content
    )
    if match is None:
        raise ValueError(f"Could not find project version in {UPSTREAM_CMAKE}")
    return match.group(1)


def replace_project_version(content: str, old: str, new: str) -> str | None:
    start = 0
    while True:
        idx = content.find(old, start)
        if idx == -1:
            return None

        candidate = content[:idx] + new + content[idx + len(old) :]
        try:
            parsed = tomllib.loads(candidate)
        except tomllib.TOMLDecodeError:
            start = idx + len(old)
            continue

        if parsed.get("project", {}).get("version") == new:
            return candidate

        start = idx + len(old)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-build", action="store_true")
    args = parser.parse_args()

    upstream_version = read_upstream_version()
    with PYPROJECT.open("rb") as f:
        project_version = tomllib.load(f)["project"]["version"]

    if args.reset_build:
        new_project_version = f"{upstream_version}.0"
    else:
        parts = project_version.rsplit(".", 1)
        current_upstream, build = parts if len(parts) == 2 else (project_version, "0")
        if current_upstream != upstream_version:
            build = "0"
        new_project_version = f"{upstream_version}.{build}"

    if project_version == new_project_version:
        print(f"project.version already matches: {project_version}")
        return 0

    print(f"Updating project.version: {project_version} -> {new_project_version}")
    content = PYPROJECT.read_text(encoding="utf-8")
    updated = replace_project_version(content, project_version, new_project_version)
    if updated is None:
        print(
            f"Error: could not find a replacement for {project_version!r} "
            f"that yields project.version {new_project_version!r}",
            file=sys.stderr,
        )
        return 1

    PYPROJECT.write_text(updated, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

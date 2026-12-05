#!/usr/bin/env python3
"""Replace [project].version in pyproject.toml. Leave every other line alone."""

import sys
from pathlib import Path


def read_project_version(text: str) -> str:
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section != "project" or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if key != "version":
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            return value[1:-1]
        raise SystemExit(
            "project.version in pyproject.toml must be a quoted string"
        )
    raise SystemExit("pyproject.toml has no project.version")


def replace_project_version(text: str, new_version: str) -> str:
    section = None
    replaced = False
    out = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip()
        elif (
            not replaced
            and section == "project"
            and "=" in stripped
        ):
            key, _value = (part.strip() for part in stripped.split("=", 1))
            if key == "version":
                if line.endswith("\r\n"):
                    ending = "\r\n"
                elif line.endswith("\n"):
                    ending = "\n"
                else:
                    ending = ""
                indent = line[: len(line) - len(line.lstrip())]
                out.append(f'{indent}version = "{new_version}"{ending}')
                replaced = True
                continue
        out.append(line)
    if not replaced:
        raise SystemExit("pyproject.toml has no project.version")
    return "".join(out)


def main(argv) -> int:
    path = Path("pyproject.toml")
    text = path.read_text(encoding="utf-8")
    if argv[1:] == ["--print"]:
        print(read_project_version(text))
        return 0
    if len(argv) != 2:
        raise SystemExit("usage: bump_version.py --print | bump_version.py X.Y.Z")
    path.write_text(replace_project_version(text, argv[1]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

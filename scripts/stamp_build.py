# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the release version and repository into version.py. Used by CI.

    python scripts/stamp_build.py --repository owner/name [--tag v1.2.0]
"""
import argparse
import re
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[1] / "src" / "aat_gimbal" / "version.py"


def stamp(text: str, repository: str, tag: str = "") -> str:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise SystemExit(f"Not a repository: {repository!r}")
    text = re.sub(r'GITHUB_REPOSITORY = ".*"', f'GITHUB_REPOSITORY = "{repository}"', text)
    if tag:
        if not re.fullmatch(r"v\d+\.\d+(\.\d+)?", tag):
            raise SystemExit(f"Tag {tag!r} must look like v1.2.0")
        text = re.sub(r'__version__ = ".*"', f'__version__ = "{tag[1:]}"', text)
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", default="")
    args = parser.parse_args()
    result = stamp(VERSION_FILE.read_text(encoding="utf-8"), args.repository, args.tag)
    VERSION_FILE.write_text(result, encoding="utf-8")
    print(result)

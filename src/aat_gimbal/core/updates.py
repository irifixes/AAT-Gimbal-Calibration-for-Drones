# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Checks GitHub Releases for a newer version."""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from .updater import asset_name


@dataclass(frozen=True)
class UpdateResult:
    status: str  # newer, preparing, current, none, unconfigured or error
    message: str
    version: str = ""
    url: str = ""
    # The file for this computer; empty if the app cannot install it by itself
    asset_url: str = ""
    asset_size: int = 0
    asset_sha256: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.0' -> (1, 2). Trailing zeros go, so 1.2 equals 1.2.0."""
    match = re.match(r"\s*v?(\d+(?:\.\d+)*)", text)
    if not match:
        raise ValueError(f"not a version: {text!r}")
    parts = [int(p) for p in match.group(1).split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _fetch(url: str) -> dict:
    import certifi  # frozen apps cannot rely on the system's certificates
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "AAT-Gimbal-Calibration"})
    context = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(request, timeout=10, context=context) as response:
        return json.load(response)


def check_for_update(current: str, repository: str, fetch: Callable[[str], dict] = _fetch,
                     wanted: str | None = None) -> UpdateResult:
    if repository.startswith("OWNER/"):
        return UpdateResult("unconfigured", "This is a local build, so it has no release page to check.")
    try:
        release = fetch(f"https://api.github.com/repos/{repository}/releases/latest")
        tag = str(release["tag_name"])
        newer = parse_version(tag) > parse_version(current)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return UpdateResult("none", "No public release was found yet.")
        if exc.code in (403, 429):
            return UpdateResult("error", "GitHub is limiting requests. Try again in an hour.")
        return UpdateResult("error", f"GitHub answered with error {exc.code}.")
    except (OSError, KeyError, TypeError, ValueError):
        return UpdateResult("error", "Could not reach GitHub. Check the internet connection.")
    if not newer:
        return UpdateResult("current", f"You have the latest version ({current}).", tag)
    url = str(release.get("html_url", ""))
    if not url.startswith("https://github.com/"):
        url = f"https://github.com/{repository}/releases/latest"
    message = f"Version {tag} is available. You have {current}."
    wanted = asset_name() if wanted is None else wanted
    if not wanted:
        return UpdateResult("newer", message, tag, url)
    asset = next((a for a in release.get("assets") or [] if a.get("name") == wanted), None)
    if asset is None:
        # A release shows up some minutes before its files have been built
        return UpdateResult("preparing", f"Version {tag} is being prepared. Try again in a few minutes.", tag, url)
    source, digest = str(asset.get("browser_download_url", "")), str(asset.get("digest") or "")
    size = asset.get("size")
    if (source.lower().startswith(f"https://github.com/{repository}/releases/download/".lower())
            and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and isinstance(size, int) and size > 0):
        return UpdateResult("newer", message, tag, url, source, size, digest[7:])
    return UpdateResult("newer", message, tag, url)

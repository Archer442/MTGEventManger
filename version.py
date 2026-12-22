"""App version and update check on GitHub Releases."""
import json
import re
import urllib.request

# Increase at every release, using the same number as the GitHub tag (e.g. tag "v2.2.0")
VERSION = "2.5.0"
GITHUB_REPO = "Archer442/MTGEventManger"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"


def _numbers(version):
    """'v2.10.1' -> (2, 10, 1)."""
    return tuple(int(n) for n in re.findall(r"\d+", str(version))[:3])


def check_for_updates(timeout=5):
    """
    Ask GitHub for the latest published release. Return (version, url) if it is newer
    than the running one, otherwise None. Nothing is downloaded or installed.
"""
    request = urllib.request.Request(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "MTGA-Event-Manager"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    tag = str(data.get("tag_name") or "")
    if data.get("draft") or data.get("prerelease") or not _numbers(tag):
        return None
    if _numbers(tag) > _numbers(VERSION):
        url = str(data.get("html_url") or "")
        return tag.lstrip("vV"), url if url.startswith("https://github.com/") else RELEASES_PAGE
    return None

"""In-app updates from GitHub Releases (win-v* tags, LoPro-RPGM-Translator-Setup.exe)."""
import core
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = "aliahunovsherzod1110762001-cpu/rpgm-gallery"
ASSET = "LoPro-RPGM-Translator-Setup.exe"
OLD_ASSETS = ("RPGM-Translator-Setup.exe",)
UA = "RPGM-Translator-updater"


def current_version(here: Path) -> str:
    try:
        return (here / "version.txt").read_text("utf-8").strip() or "0"
    except Exception:
        return "0"


def _v(s):
    return tuple(int(x) for x in "".join(c if c.isdigit() or c == "." else "" for c in s).split(".") if x)


def check(here: Path) -> dict:
    cur = current_version(here)
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases?per_page=30",
                                 headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        rel = json.loads(r.read())
    best = None
    for x in rel:
        tag = x.get("tag_name", "")
        if not tag.startswith("win-v") or x.get("draft") or x.get("prerelease"):
            continue
        assets = x.get("assets", [])
        asset = next((a for a in assets if a.get("name") == ASSET), None) or next((a for a in assets if a.get("name") in OLD_ASSETS), None)
        if not asset:
            continue
        ver = tag[len("win-v"):]
        if best is None or _v(ver) > _v(best["version"]):
            best = {"version": ver, "url": asset["browser_download_url"], "size": asset.get("size", 0),
                    "notes": (x.get("body") or "").strip()[:600]}
    if not best:
        return {"current": cur, "available": False}
    return {"current": cur, "available": _v(best["version"]) > _v(cur), **best}


def download_and_install(url: str, progress=None) -> None:
    dst = Path(tempfile.gettempdir()) / ASSET
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as out:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            if progress and total:
                progress(got / total)
    flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/SP-"]
    creation = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    try:
        (core.app_dir() / "updating.flag").write_text("1")
    except Exception:
        pass
    subprocess.Popen([str(dst)] + flags, creationflags=creation, close_fds=True)

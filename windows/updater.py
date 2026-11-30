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
    _run_setup(dst)


def _run_setup(setup: Path) -> None:
    """Runs the installer after the program has closed, into the folder the program actually runs from.

    A detached PowerShell waits for this program (and its watcher) to exit, runs the setup with a log,
    then starts the updated program — or, if the setup failed, the old one with the reason."""
    here = Path(sys.executable).parent if getattr(sys, "frozen", False) else None
    exe = Path(sys.executable) if here else None
    log = core.app_dir() / "update-setup.log"
    res = core.app_dir() / "update-result.txt"
    for f in (log, res):
        try:
            f.unlink()
        except Exception:
            pass
    args = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/SP-", "/relaunch=0",
            f'/LOG="{log}"']
    if here:
        args.append(f'/DIR="{here}"')
    pids = [os.getpid()]
    if os.environ.get("LOPRO_CHILD"):
        pids.append(os.getppid())
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    ps = "\n".join([
        f"Start-Transcript -Path {q(core.app_dir() / 'update-run.log')} -Force | Out-Null",
        "$ErrorActionPreference = 'Continue'",
        f"Wait-Process -Id {','.join(map(str, pids))} -Timeout 30",
        f"$p = Start-Process -FilePath {q(setup)} -ArgumentList {q(' '.join(args))} -Wait -PassThru",
        "$code = if ($p) { $p.ExitCode } else { -1 }",
        f"Set-Content -Path {q(res)} -Value $code -Encoding UTF8",
        f"$exe = {q(exe) if exe else '$null'}",
        "$new = if ($exe) { Join-Path (Split-Path $exe) 'LoPro-RPGM-Translator.exe' } else { $null }",
        "if ($code -eq 0 -and $new -and (Test-Path $new)) { Start-Process -FilePath $new }",
        "elseif ($exe -and (Test-Path $exe)) { Start-Process -FilePath $exe }",
        "Stop-Transcript | Out-Null",
    ])
    script = core.app_dir() / "update.ps1"
    script.write_text(ps, "utf-8-sig")
    try:
        (core.app_dir() / "updating.flag").write_text("1")
    except Exception:
        pass
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    # own process group, no console window, and out of any job object the program may run in
    # (a job closes all its processes when the program exits — that silently killed the update)
    base = 0x00000200 | 0x08000000
    for flags in (base | 0x01000000, base):
        try:
            subprocess.Popen(cmd, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            break
        except OSError:
            continue


def last_result() -> dict:
    """What the last update did (read once, on the next start)."""
    res = core.app_dir() / "update-result.txt"
    if not res.is_file():
        return {}
    try:
        code = res.read_text("utf-8-sig").strip()
        res.unlink()
    except Exception:
        return {}
    if code == "0":
        return {"ok": True}
    tail = ""
    try:
        lines = (core.app_dir() / "update-setup.log").read_text("utf-8", "replace").splitlines()
        tail = "\n".join(l for l in lines[-40:] if l.strip())[-1500:]
    except Exception:
        pass
    return {"ok": False, "code": code, "log": tail}

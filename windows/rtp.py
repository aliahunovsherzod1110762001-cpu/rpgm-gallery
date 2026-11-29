"""RPG Maker XP / VX / VX Ace Run Time Packages (RTP).

Games made with these makers often rely on the RTP: shared graphics, music and DLLs that are
installed once into Windows. Without it the game stops with "RTP required" or "Unable to find file".
The packages are free from the official site; we download the right one and start its installer.
"""
import configparser
import ctypes
import os
import sys
import zipfile
from pathlib import Path

import core

BASE = "https://assets.rpgmakerweb.com/"
PACKS = {
    # engine: (registry key, default RTP name, file, size in MB for the UI)
    "XP": ("RGSS", "Standard", "xp_rtp104e.exe", 25),
    "VX": ("RGSS2", "RPGVX", "vx_rtp102e.zip", 35),
    "VX Ace": ("RGSS3", "RPGVXAce", "RPGVXAce_RTP.zip", 190),
}
NAMES = {"Standard": "RPG Maker XP RTP", "RPGVX": "RPG Maker VX RTP", "RPGVXAce": "RPG Maker VX Ace RTP"}


def read_ini(game_dir: Path) -> dict:
    ini = Path(game_dir) / "Game.ini"
    if not ini.is_file():
        return {}
    raw = ini.read_bytes()
    for enc in ("utf-8-sig", "cp1251", "shift_jis", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read_string(text)
    except Exception:
        return {}
    return {k.lower(): v.strip() for k, v in (cp["Game"].items() if cp.has_section("Game") else [])}


def needed(game_dir: Path, engine: str) -> list:
    """RTP names the game asks for in Game.ini (empty: the game carries everything itself)."""
    ini = read_ini(game_dir)
    keys = ["rtp1", "rtp2", "rtp3"] if engine == "XP" else ["rtp"]
    return [ini[k] for k in keys if ini.get(k)]


def _reg_paths(regkey):
    yield rf"SOFTWARE\WOW6432Node\Enterbrain\{regkey}\RTP"
    yield rf"SOFTWARE\Enterbrain\{regkey}\RTP"


def installed_path(engine: str, name: str):
    if sys.platform != "win32":
        return None
    import winreg
    regkey = PACKS[engine][0]
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub in _reg_paths(regkey):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    v, _ = winreg.QueryValueEx(k, name)
                    if v and Path(v).is_dir():
                        return v
            except OSError:
                continue
    # fallback: the default install folder
    base = Path(os.environ.get("CommonProgramFiles(x86)") or os.environ.get("CommonProgramFiles") or r"C:\Program Files (x86)\Common Files")
    p = base / "Enterbrain" / regkey / name
    return str(p) if p.is_dir() else None


def status(game_dir: str, engine: str) -> dict:
    if engine not in PACKS:
        return {"supported": False}
    names = needed(Path(game_dir), engine)
    items = [{"name": n, "title": NAMES.get(n, n), "installed": bool(installed_path(engine, n)),
              "official": n == PACKS[engine][1]} for n in names]
    return {"supported": True, "engine": engine, "items": items, "needs": bool(items),
            "missing": [i for i in items if not i["installed"]], "size": PACKS[engine][3],
            "title": read_ini(Path(game_dir)).get("title", "")}


def _run_elevated(exe: Path, args: str = "") -> int:
    """Starts an installer the Windows way (UAC prompt if it needs admin rights) and waits for it."""
    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                    ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p), ("lpParameters", ctypes.c_wchar_p),
                    ("lpDirectory", ctypes.c_wchar_p), ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                    ("dwHotKey", ctypes.c_ulong), ("hIcon", ctypes.c_void_p), ("hProcess", ctypes.c_void_p)]
    sei = SEI()
    sei.cbSize = ctypes.sizeof(SEI)
    sei.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "open"
    sei.lpFile = str(exe)
    sei.lpParameters = args
    sei.lpDirectory = str(exe.parent)
    sei.nShow = 1
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        err = ctypes.GetLastError()
        if err == 1223:
            raise RuntimeError("Установка отменена (вы не разрешили запуск установщика)")
        raise RuntimeError(f"Не удалось запустить установщик RTP (ошибка {err})")
    if sei.hProcess:
        ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(sei.hProcess), 0xFFFFFFFF)
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(ctypes.c_void_p(sei.hProcess), ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(sei.hProcess))
        return code.value
    return 0


def download_pack(engine: str, progress=None) -> Path:
    """Downloads (and unpacks) the official RTP; returns the installer."""
    from voices import download
    regkey, name, fname, mb = PACKS[engine]
    d = core.app_dir() / "rtp" / regkey
    d.mkdir(parents=True, exist_ok=True)
    f = d / fname
    if not f.is_file():
        download(BASE + fname, f, NAMES[name], progress)
    if f.suffix.lower() == ".exe":
        return f
    out = d / "unpacked"
    if not out.is_dir():
        if progress:
            progress("Распаковываю RTP…", None)
        tmp = d / "unpacked.tmp"
        with zipfile.ZipFile(f) as z:
            z.extractall(tmp)
        os.replace(tmp, out)
    setups = sorted((p for p in out.rglob("*.exe") if p.name.lower() == "setup.exe"), key=lambda p: len(p.parts))
    if not setups:
        setups = sorted(out.rglob("*.exe"), key=lambda p: len(p.parts))
    if not setups:
        raise RuntimeError("В архиве RTP не найден установщик")
    return setups[0]


def install(engine: str, progress=None, args: str = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART") -> dict:
    """All three official RTPs are Inno Setup installers: they install silently (Windows asks for admin rights once)."""
    exe = download_pack(engine, progress)
    if progress:
        progress("Устанавливаю RTP… Если Windows спросит разрешение — нажмите «Да».", None)
    code = _run_elevated(exe, args)
    name = PACKS[engine][1]
    ok = bool(installed_path(engine, name))
    return {"ok": ok, "code": code, "message": f"{NAMES[name]} установлен" if ok else
            "Установщик закрылся, но RTP не найден в системе. Попробуйте ещё раз и пройдите установку до конца."}

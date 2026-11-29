"""RPGM Translator for Windows: game folder handling.

The translation logic itself lives in ui/translate-core.js (shared with the Android app).
This module finds the game, keeps an untouched backup of data/ and writes translated files.
"""
import hashlib
import json
import os
import time
import shutil
from pathlib import Path

BACKUP = "data_original"


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / "RPGM Translator"  # data folder kept from the old name
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_game(folder: str) -> dict:
    """Locate an RPG Maker game inside folder (searches a few levels down)."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("Папка не найдена")
    best = None
    SKIP = {"node_modules", "img", "audio", "movies", "fonts", "effects", "save", "icon", "locales", "swiftshader",
            "plugins", "css", "lib", "libs", "pnacl", "data", BACKUP.lower(), "$recycle.bin", "system volume information"}
    RGSS = (".rgss3a", ".rgss2a", ".rgssad")

    def check(p: Path, names):
        low = {n.lower() for n in names}
        if p.name.lower() == "js" and ("rmmz_core.js" in low or "rpg_core.js" in low) and (p.parent / "data").is_dir():
            return ("web", p.parent, "MZ" if "rmmz_core.js" in low else "MV")
        ext = next((f for f in low if f.endswith(RGSS)), None)
        if ext:
            return ("rgss", p, {"rgss3a": "VX Ace", "rgss2a": "VX", "rgssad": "XP"}[ext.rsplit(".", 1)[1]])
        if "game.ini" in low and (p / "Data").is_dir():      # not packed into an archive
            for e2, eng in (("*.rvdata2", "VX Ace"), ("*.rvdata", "VX"), ("*.rxdata", "XP")):
                if next((p / "Data").glob(e2), None):
                    return ("rgss", p, eng)
        return None

    # breadth-first, shallow levels first, stops at the first game (the old full walk was slow on big folders)
    level, found, rgss = [root], None, None
    t0 = time.time()
    for depth in range(5):
        nxt = []
        for d in level:
            try:
                entries = list(os.scandir(d))
            except OSError:
                continue
            names = [e.name for e in entries if e.is_file()]
            r = check(Path(d), names)
            if r and r[0] == "web":
                found = r
                break
            if r and not rgss:
                rgss = r
            nxt += [e.path for e in entries if e.is_dir() and e.name.lower() not in SKIP and not e.name.startswith(".")]
            # js folders live next to data: look at them first
            nxt.sort(key=lambda x: 0 if os.path.basename(x).lower() in ("js", "www") else 1)
        if found or time.time() - t0 > 20:
            break
        level = nxt
    if found:
        best = (found[1], found[2])
    elif rgss:
        p = rgss[1]
        exe = next((str(x) for x in (p / "Game.exe", p / "game.exe") if x.is_file()), None)
        title = ""
        try:
            import rtp
            title = rtp.read_ini(p).get("title", "")
        except Exception:
            pass
        return {"ok": False, "rgss": True, "engine": rgss[2], "path": str(p), "exe": exe, "title": title or p.name,
                "message": f"Это игра RPG Maker {rgss[2]}. Перевод таких игр пока не поддерживается, но её можно запустить отсюда."}
    if best is None:
        return {"ok": False, "engine": "?", "path": str(root),
                "message": "В этой папке не найдена игра RPG Maker MV или MZ (нужны папки js и data)."}
    web, engine = best
    title = ""
    try:
        title = json.loads((web / "data" / "System.json").read_text("utf-8-sig")).get("gameTitle", "")
    except Exception:
        pass
    exe = None
    for cand in [web.parent / "Game.exe", web / "Game.exe", web.parent / "nw.exe", web / "nw.exe"]:
        if cand.is_file():
            exe = str(cand)
            break
    return {"ok": True, "engine": engine, "path": str(web), "title": title or web.parent.name if web.name.lower() == "www" else (title or web.name),
            "hasBackup": (web / BACKUP).is_dir(), "exe": exe}


def _src_dir(web: Path) -> Path:
    """Originals: the backup if it exists (so re-translation never starts from translated text)."""
    b = web / BACKUP
    return b if b.is_dir() else web / "data"


def read_data(web_path: str) -> dict:
    web = Path(web_path)
    src = _src_dir(web)
    out = {}
    for f in sorted(src.iterdir()):
        if f.is_file() and f.suffix.lower() == ".json":
            out["data/" + f.name] = f.read_text("utf-8-sig")
    return out


def write_translation(web_path: str, files: dict) -> dict:
    """files: {"data/Map001.json": text}. Makes the backup once, then writes."""
    web = Path(web_path)
    data = web / "data"
    backup = web / BACKUP
    if not backup.is_dir():
        shutil.copytree(data, backup)
    # Start from a clean copy of the originals, then overlay translated files.
    for f in backup.iterdir():
        if f.is_file():
            shutil.copy2(f, data / f.name)
    written = 0
    for rel, text in files.items():
        name = Path(rel).name
        if Path(rel).parent.name.lower() != "data" or "/" in name or "\\" in name:
            continue
        json.loads(text)  # never write broken JSON
        tmp = data / (name + ".tmp")
        tmp.write_text(text, "utf-8")
        os.replace(tmp, data / name)
        written += 1
    return {"written": written, "backup": str(backup)}


def restore(web_path: str) -> dict:
    web = Path(web_path)
    backup = web / BACKUP
    if not backup.is_dir():
        return {"ok": False, "message": "Резервной копии нет — игра не переводилась этой программой."}
    for f in backup.iterdir():
        if f.is_file():
            shutil.copy2(f, web / "data" / f.name)
    return {"ok": True}


def _mem_file(web_path: str, pair: str) -> Path:
    h = hashlib.sha1(str(Path(web_path).resolve()).lower().encode()).hexdigest()[:16]
    safe = "".join(c for c in pair if c.isalnum() or c == "-")
    return app_dir() / "memory" / f"{h}-{safe}.json"


def load_memory(web_path: str, pair: str) -> str:
    f = _mem_file(web_path, pair)
    return f.read_text("utf-8") if f.is_file() else "{}"


def save_memory(web_path: str, pair: str, text: str) -> None:
    f = _mem_file(web_path, pair)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, f)


# ---------------- Voice-over plugin (RPGM_Voice.js) ----------------

VOICE = "RPGM_Voice"
PLUGINS_BACKUP = "plugins.original.js"


def _plugins_path(web: Path) -> Path:
    return web / "js" / "plugins.js"


def _read_plugins(web: Path):
    text = _plugins_path(web).read_text("utf-8-sig")
    i = text.find("$plugins")
    a = text.find("[", i)
    b = text.rfind("]")
    if i < 0 or a < 0 or b < a:
        raise ValueError("Не удалось прочитать js/plugins.js")
    return text[:a], json.loads(text[a:b + 1])


def _write_plugins(web: Path, head: str, plugins: list):
    body = "[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in plugins) + "\n];\n"
    out = head + body
    json.loads(body.rstrip().rstrip(";"))  # sanity
    tmp = _plugins_path(web).with_suffix(".js.tmp")
    tmp.write_text(out, "utf-8")
    os.replace(tmp, _plugins_path(web))


def plugin_state(web_path: str, name: str) -> dict:
    web = Path(web_path)
    try:
        _, plugins = _read_plugins(web)
    except Exception as e:
        return {"ok": False, "message": str(e)}
    entry = next((p for p in plugins if p.get("name") == name), None)
    return {"ok": True, "installed": bool(entry and entry.get("status") and (web / "js" / "plugins" / (name + ".js")).is_file()),
            "params": (entry or {}).get("parameters", {})}


def install_plugin(web_path: str, name: str, source: str, params: dict, description: str) -> dict:
    web = Path(web_path)
    head, plugins = _read_plugins(web)
    backup = web / "js" / PLUGINS_BACKUP
    if not backup.is_file():
        shutil.copy2(_plugins_path(web), backup)
    (web / "js" / "plugins").mkdir(exist_ok=True)
    (web / "js" / "plugins" / (name + ".js")).write_text(source, "utf-8")
    entry = {"name": name, "status": True, "description": description,
             "parameters": {k: str(v) for k, v in (params or {}).items()}}
    plugins = [p for p in plugins if p.get("name") != name] + [entry]  # last: wraps other plugins
    _write_plugins(web, head, plugins)
    return {"ok": True}


def remove_plugin(web_path: str, name: str) -> dict:
    web = Path(web_path)
    head, plugins = _read_plugins(web)
    _write_plugins(web, head, [p for p in plugins if p.get("name") != name])
    f = web / "js" / "plugins" / (name + ".js")
    if f.is_file():
        f.unlink()
    return {"ok": True}


def voice_state(web_path: str) -> dict:
    return plugin_state(web_path, VOICE)


def install_voice(web_path: str, plugin_source: str, params: dict) -> dict:
    return install_plugin(web_path, VOICE, plugin_source, params, "Озвучка сообщений (Lo Pro RPGM Translator). F7 — вкл/выкл.")


def remove_voice(web_path: str) -> dict:
    return remove_plugin(web_path, VOICE)

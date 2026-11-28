"""RPGM Translator — Windows app (pywebview + Edge WebView2)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import core
import engines

try:
    import webview
except ImportError:  # allows importing Api in tests without pywebview
    webview = None

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
SETTINGS = core.app_dir() / "settings.json"
RECENT = core.app_dir() / "recent.json"


def _load(f, default):
    try:
        return json.loads(f.read_text("utf-8"))
    except Exception:
        return default


def _save(f, obj):
    f.write_text(json.dumps(obj, ensure_ascii=False, indent=1), "utf-8")


class Api:
    window = None

    # ---- game ----
    def pick_folder(self):
        r = self.window.create_file_dialog(webview.FOLDER_DIALOG) if self.window else None
        return r[0] if r else None

    def open_game(self, folder):
        g = core.find_game(folder)
        if g.get("ok"):
            rec = [x for x in _load(RECENT, []) if x.get("path") != g["path"]]
            rec.insert(0, {"path": g["path"], "title": g["title"], "engine": g["engine"]})
            _save(RECENT, rec[:12])
        return g

    def recent(self):
        return [x for x in _load(RECENT, []) if Path(x.get("path", "")).is_dir()]

    def forget(self, path):
        _save(RECENT, [x for x in _load(RECENT, []) if x.get("path") != path])

    def read_data(self, path):
        return core.read_data(path)

    def write_translation(self, path, files):
        return core.write_translation(path, files)

    def restore(self, path):
        return core.restore(path)

    def launch(self, exe):
        if not exe or not Path(exe).is_file():
            return {"ok": False, "message": "Game.exe не найден"}
        subprocess.Popen([exe], cwd=str(Path(exe).parent))
        return {"ok": True}

    def open_folder(self, path):
        if hasattr(os, "startfile"):
            os.startfile(path)

    # ---- voice-over ----
    def voice_state(self, path):
        return core.voice_state(path)

    def install_voice(self, path, params):
        src = (HERE / "ui" / "RPGM_Voice.js").read_text("utf-8")
        return core.install_voice(path, src, params)

    def remove_voice(self, path):
        return core.remove_voice(path)

    # ---- translation ----
    def translate(self, texts, src, tgt, engine, key=""):
        def progress(msg):
            if self.window:
                self.window.evaluate_js("window.onProgress && onProgress(%s)" % json.dumps(msg))
        return engines.translate(texts, src, tgt, engine, key, progress)

    def load_memory(self, path, pair):
        return core.load_memory(path, pair)

    def save_memory(self, path, pair, text):
        core.save_memory(path, pair, text)
        return True

    # ---- settings ----
    def get_settings(self):
        return _load(SETTINGS, {})

    def set_settings(self, obj):
        cur = _load(SETTINGS, {})
        cur.update(obj or {})
        _save(SETTINGS, cur)
        return True

    def open_url(self, url):
        if url.startswith("https://"):
            import webbrowser
            webbrowser.open(url)


def main():
    api = Api()
    win = webview.create_window("RPGM Translator", str(HERE / "ui" / "index.html"), js_api=api,
                                width=1100, height=760, min_size=(820, 560), background_color="#1a1c22")
    api.window = win
    webview.start(gui="edgechromium" if sys.platform == "win32" else None, debug=False)


if __name__ == "__main__":
    main()

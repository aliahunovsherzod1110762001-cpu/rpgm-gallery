"""Lo Pro RPGM Translator — Windows app (pywebview + Edge WebView2)."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import core

LOG = core.app_dir() / "crash.log"
# Audio encoders (libvorbis) and torch need deep stacks; Windows threads get only 1 MB by default.
try:
    threading.stack_size(64 * 1024 * 1024)
except Exception:
    pass


def open_log_console(title="Журнал ошибок", header="", live=False):
    """A console window with the log (like the old cmd window): errors are readable and can be screenshotted."""
    p = str(LOG).replace("'", "''")
    h = header.replace("'", "''")
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
              f"$host.UI.RawUI.WindowTitle='Lo Pro RPGM Translator — {title}'; "
              + (f"Write-Host '{h}' -ForegroundColor Red; Write-Host ''; " if h else "")
              + f"if (Test-Path '{p}') {{ Get-Content -Encoding UTF8 -Tail 150 {'-Wait ' if live else ''}'{p}' }} "
              + "else { Write-Host 'Журнал пока пуст.' }; "
              + ("" if live else "Write-Host ''; Write-Host 'Сделайте скриншот этого окна и отправьте разработчику. Файл журнала: "
                 + p + "' -ForegroundColor Yellow"))
    subprocess.Popen(["powershell", "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                     creationflags=0x00000010)  # CREATE_NEW_CONSOLE


def _supervise():
    """The installed program runs itself as a child and watches it: if the child dies, the log opens."""
    if os.environ.get("LOPRO_CHILD") or "--selftest" in sys.argv or "--test-update" in sys.argv or not getattr(sys, "frozen", False):
        return
    flag = core.app_dir() / "updating.flag"
    try:
        flag.unlink()
    except Exception:
        pass
    env = dict(os.environ, LOPRO_CHILD="1")
    for attempt in range(2):
        t0 = time.time()
        try:
            code = subprocess.Popen([sys.executable] + sys.argv[1:], env=env).wait()
        except Exception:
            return  # couldn't start a child: just run normally
        # a failed start (e.g. the window's .NET part didn't load) is retried once, silently
        if code in (0, None) or flag.exists() or time.time() - t0 > 20 or attempt:
            break
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"\n.... запуск не удался (код {code}), пробую ещё раз\n")
        except Exception:
            pass
        time.sleep(1.5)
    if code not in (0, None) and not flag.exists():
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"\n!!!! программа аварийно закрылась, код {code} ({code & 0xFFFFFFFF:#010x}) {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            open_log_console("программа вылетела", f"Программа неожиданно закрылась (код {code & 0xFFFFFFFF:#x}). Последние записи журнала:")
        except Exception:
            pass
    sys.exit(0)


_supervise()

import engines
import live
import updater
import rtp
import silero
import voices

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


class UiPush:
    """The only thread that talks to the window. Workers just leave their latest message here.

    Calling window.evaluate_js from many worker threads at once (voice-over runs 3 of them)
    froze the window and could crash the whole program."""

    def __init__(self):
        self.window = None
        self.pending = {}
        self.lock = threading.Lock()
        self.wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def push(self, fn, *args):
        with self.lock:
            self.pending[fn] = args
        self.wake.set()

    def _loop(self):
        while True:
            self.wake.wait()
            time.sleep(0.25)          # at most ~4 updates per second
            self.wake.clear()
            with self.lock:
                items, self.pending = self.pending, {}
            w = self.window
            if not w:
                continue
            for fn, args in items.items():
                try:
                    w.evaluate_js("window.%s && %s(%s)" % (fn, fn, ", ".join(json.dumps(x) for x in args)))
                except Exception:
                    pass


UI = UiPush()


def _crash_log():
    """Writes Python errors and hard crashes to %APPDATA%\\RPGM Translator\\crash.log."""
    import faulthandler, traceback
    try:
        f = open(LOG, "a", encoding="utf-8", buffering=1)
        f.write(f"\n==== start {time.strftime('%Y-%m-%d %H:%M:%S')} v{updater.current_version(HERE)}\n")
        faulthandler.enable(f, all_threads=True)
        if sys.stderr is None:
            sys.stderr = f
        if sys.stdout is None:
            sys.stdout = f

        def hook(t, v, tb):
            f.write("".join(traceback.format_exception(t, v, tb)))
        sys.excepthook = hook
        threading.excepthook = lambda a: f.write(f"thread {a.thread.name if a.thread else ''}: " +
                                                 "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    except Exception:
        pass


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    except Exception:
        pass


class Api:
    # NB: no public attributes here — pywebview exposes (and walks) everything public on js_api.

    # ---- game ----
    def pick_folder(self):
        r = UI.window.create_file_dialog(webview.FOLDER_DIALOG) if UI.window else None
        return r[0] if r else None

    def open_log(self):
        open_log_console("журнал (обновляется сам)", live=True)
        return True

    def log_js(self, msg):
        log("окно: " + str(msg)[:2000])
        return True

    def server_info(self):
        return {"port": live.SERVER.port, "token": live.SERVER.token}

    def open_game(self, folder):
        t0 = time.time()
        g = core.find_game(folder)
        log(f"поиск игры в {folder}: {g.get('path')} ({g.get('engine')}) за {time.time() - t0:.1f} с")
        if g.get("ok"):
            live.SERVER.allowed.add(g["path"])
        if g.get("ok") or g.get("rgss"):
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

    # ---- RTP for RPG Maker XP / VX / VX Ace games ----
    def rtp_status(self, path, engine):
        return rtp.status(path, engine)

    def rtp_install(self, engine):
        def progress(msg, frac=None):
            UI.push("onRtpProgress", msg, frac)
        log(f"установка RTP для {engine}")
        r = rtp.install(engine, progress)
        log(f"RTP: {r}")
        return r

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

    # ---- updates ----
    def version(self):
        return updater.current_version(HERE)

    def check_update(self):
        try:
            return updater.check(HERE)
        except Exception as e:
            return {"current": updater.current_version(HERE), "available": False, "error": str(e)}

    def update_result(self):
        r = updater.last_result()
        if r:
            log(f"результат обновления: {r}")
        return r

    def do_update(self, url):
        def progress(frac):
            UI.push("onUpdateProgress", frac)
        for g in list(live.SERVER.games.values()):
            try:
                g.save(force=True)
            except Exception:
                pass
        updater.download_and_install(url, progress)

        def bye():
            import time
            time.sleep(1.0)
            os._exit(0)
        import threading
        threading.Thread(target=bye, daemon=True).start()
        return True

    # ---- live translation (MTool-style) ----
    def live_play(self, path, cfg, segments, exe):
        if (Path(path) / core.BACKUP).is_dir():
            core.restore(path)  # live mode reads the original text
        port = live.SERVER.port or live.SERVER.start()
        live.SERVER.register(path, cfg["src"], cfg["tgt"], cfg["engine"], cfg.get("key", ""))
        src = (HERE / "ui" / "translate-core.js").read_text("utf-8") + "\n" + (HERE / "ui" / "RPGM_LiveTr.js").read_text("utf-8")
        core.install_plugin(path, "RPGM_LiveTr", src, {"port": port, "game": path, "src": cfg["src"]},
                            "Живой перевод (Lo Pro RPGM Translator). Нужна открытая программа.")
        live.SERVER.background(path, segments or [])
        if exe:
            self.launch(exe)
        return {"ok": True, "port": port}

    def live_stats(self, path):
        return live.SERVER.stats(path)

    def live_state(self, path):
        return core.plugin_state(path, "RPGM_LiveTr")

    def live_off(self, path):
        g = live.SERVER.games.get(path)
        if g:
            g.stop = True
            g.save(force=True)
        return core.remove_plugin(path, "RPGM_LiveTr")

    # ---- cheat panel ----
    def cheats_state(self, path):
        return core.plugin_state(path, "RPGM_Cheats")

    def install_cheats(self, path):
        src = (HERE / "ui" / "RPGM_Cheats.js").read_text("utf-8")
        return core.install_plugin(path, "RPGM_Cheats", src, {"key": "119"}, "Чит-панель (Lo Pro RPGM Translator). F8 — открыть/закрыть.")

    def remove_cheats(self, path):
        return core.remove_plugin(path, "RPGM_Cheats")

    # ---- neural voices (pre-rendered) ----
    _tts_stop = False

    def _cast_file(self, path):
        import hashlib
        h = hashlib.sha1(str(Path(path).resolve()).lower().encode()).hexdigest()[:16]
        return core.app_dir() / "voices" / f"{h}.json"

    def tts_voices(self, engine, lang, key=""):
        return voices.list_voices(engine, lang, key)

    def tts_cast(self, path):
        info = voices.extract(path)
        saved = _load(self._cast_file(path), {})
        sp = sorted(info["speakers"].items(), key=lambda kv: (kv[0] != "", -kv[1]))
        return {"speakers": [{"name": k, "lines": v} for k, v in sp], "dynamic": info["dynamic"],
                "total": len(info["lines"]), "saved": saved}

    def tts_save(self, path, cfg):
        f = self._cast_file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        _save(f, cfg)
        return True

    def tts_prepare(self, engine, voice):
        def progress(msg, frac=None):
            UI.push("onVoiceDl", msg, frac)
        return voices.prepare(engine, voice, progress)

    def tts_preview(self, engine, voice, text, rate, key="", pitch=1, pauses=None, pron=""):
        return voices.preview(engine, voice, text, float(rate), key, float(pitch or 1), pauses or {}, pron or "")

    def pron_check(self, src):
        import pron
        rules, errors = pron.parse(src or "")
        return {"rules": len(rules), "errors": errors}

    def pron_try(self, src, text):
        import pron
        return pron.apply(text, pron.parse(src or "")[0])

    def tts_stop(self):
        Api._tts_stop = True
        return True

    def tts_generate(self, path, engine, narrator, cast, rate, key, params):
        Api._tts_stop = False

        def progress(msg, frac=None):
            UI.push("onVoiceProgress", msg, frac)
        pp = params or {}
        pauses = {"line": int(float(pp.get("linePause") or 0)), "sent": int(float(pp.get("sentPause") or 0))}
        log(f"озвучка: {engine}, голос {narrator}, скорость {rate}, тон {pp.get('pitch')}, паузы {pauses}, игра {path}")
        tmap = live.SERVER.voicemaps.pop(path, None)
        if tmap:
            log(f"озвучка по живому переводу: переведённых реплик {len(tmap)}")
        r = voices.generate(path, engine, narrator, cast or {}, float(rate), key, progress, lambda: Api._tts_stop,
                            float(pp.get("pitch") or 1), pauses, tmap, pp.get("pron") or "")
        log(f"озвучка готова: {r.get('ready')} из {r.get('lines')}, пропущено {r.get('failed')}" + (f", прервано: {r['fatal']}" if r.get("fatal") else "")
            + ("".join("\n   - " + e for e in r.get("errors") or [])))
        params = dict(params or {})
        params.update({"files": "true"})
        src = (HERE / "ui" / "RPGM_Voice.js").read_text("utf-8")
        core.install_voice(path, src, params)
        r["stopped"] = Api._tts_stop
        return r

    def tts_remove_files(self, path):
        voices.remove_files(path)
        return True

    # ---- translation ----
    def translate(self, texts, src, tgt, engine, key=""):
        def progress(msg):
            UI.push("onProgress", msg)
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


def selftest(out_file):
    """Runs inside the frozen .exe in CI: checks that every bundled engine really works."""
    import traceback
    lines = []

    def run(name, fn):
        try:
            lines.append(f"{name}: OK -> {fn()}")
        except Exception:
            lines.append(f"{name}: FAIL\n{traceback.format_exc()}")
    run("version", lambda: updater.current_version(HERE))
    run("ui files", lambda: sorted(p.name for p in (HERE / "ui").iterdir()))
    run("google", lambda: engines.google(["こんにちは"], "ja", "ru"))
    run("bing", lambda: engines.bing(["こんにちは"], "ja", "ru"))
    run("yandex", lambda: engines.yandex(["こんにちは"], "ja", "ru"))
    run("edge voices", lambda: len(voices.edge_voices("ru")))
    run("edge synth", lambda: voices.prepare("edge", "ru-RU-SvetlanaNeural"))
    run("piper voices", lambda: len(voices.piper_voices("ru")))
    run("piper synth", lambda: (voices.prepare("piper", "ru_RU-irina-medium"),
                                voices.preview("piper", "ru_RU-irina-medium", "Привет", 1.0)[:40]))
    run("argos", lambda: engines.argos(["Hello"], "en", "ru"))
    import base64 as _b, time as _t, tempfile as _tf
    import soundfile as _sf

    def dur(url):
        f = Path(_tf.mkdtemp()) / "a.ogg"
        f.write_bytes(_b.b64decode(url.split(",", 1)[1]))
        x, sr = _sf.read(str(f))
        return f"{len(x) / sr:.2f}s @ {sr}"
    run("ui server", lambda: (live.SERVER.start(), len(__import__("urllib.request").request.urlopen(f"http://127.0.0.1:{live.SERVER.port}/ui/index.html").read())) if (setattr(live.SERVER, "ui_dir", HERE / "ui") or True) else None)
    run("vc dlls", lambda: sorted(p.name for p in Path(getattr(sys, "_MEIPASS", HERE)).glob("*140*.dll")))
    run("edge pitch+pauses", lambda: dur(voices.preview("edge", "ru-RU-SvetlanaNeural", "Привет, друг.\nЭто вторая строка.", 1.0, "", 1.2, {"line": 800})))
    run("edge pitch only", lambda: dur(voices.preview("edge", "ru-RU-SvetlanaNeural", "Привет, это проверка тона.", 1.1, "", 0.9, {})))
    run("piper pitch", lambda: dur(voices.preview("piper", "ru_RU-irina-medium", "Привет! Как дела?", 1.3, "", 0.8, {"sent": 500})))
    run("google voices", lambda: voices.list_voices("google", "ru"))
    run("google tts", lambda: dur(voices.preview("google", "ru", "Привет! Это проверка голоса Google.", 1.0, "", 1.0, {})))
    run("google pitch", lambda: dur(voices.preview("google", "ru", "Привет! Это проверка.", 1.4, "", 1.2, {"sent": 300})))
    log = []
    t0 = _t.time()
    run("silero prepare", lambda: (voices.prepare("silero", "ru_aidar", lambda m, f=None: log.append(m)), f"{_t.time() - t0:.0f}s", log[-8:]))
    run("silero voices", lambda: [v["id"] for v in voices.list_voices("silero", "ru")])
    sp = (voices.list_voices("silero", "ru") or [{"id": "ru_aidar"}])[0]["id"]
    t1 = _t.time()
    run("silero synth", lambda: (dur(voices.preview("silero", sp, "Привет! Это проверка озвучки. Замок на двери, а мы в замке.", 1.0, "", 1.0, {})), f"{_t.time() - t1:.1f}s"))
    run("silero log", lambda: (silero.home() / "worker.log").read_text("utf-8", "replace")[-800:])
    def long_in_thread():
        from concurrent.futures import ThreadPoolExecutor
        txt = " ".join(["Это длинная реплика для проверки записи звука в фоновом потоке."] * 12)
        with ThreadPoolExecutor(1) as ex:
            return ex.submit(lambda: dur(voices.preview("silero", sp, txt, 1.0, "", 1.1, {"sent": 200}))).result()
    run("silero long text in a worker thread", long_in_thread)
    run("silero latin+digits", lambda: dur(voices.preview("silero", sp, "Yuki: I have 25 HP!", 1.0)))
    run("silero no russian", lambda: dur(voices.preview("silero", sp, "こんにちは……", 1.0)))
    run("silero pitch", lambda: dur(voices.preview("silero", sp, "Привет!\nКак дела?", 1.2, "", 1.15, {"line": 600})))
    Path(out_file).write_text("\n".join(lines), "utf-8")


def _wrap_api():
    """Every error inside a button's action goes to the log too (the window only shows a short message)."""
    import functools, traceback
    for name, fn in list(vars(Api).items()):
        if name.startswith("_") or not callable(fn):
            continue

        def make(fn, name):
            @functools.wraps(fn)
            def w(*a, **k):
                try:
                    return fn(*a, **k)
                except Exception:
                    log(f"ошибка в {name}:\n{traceback.format_exc()}")
                    raise
            return w
        setattr(Api, name, make(fn, name))


_wrap_api()


def main():
    if "--selftest" in sys.argv:
        selftest(sys.argv[sys.argv.index("--selftest") + 1])
        return
    if "--test-update" in sys.argv:          # CI: run the in-app update path against a local installer
        try:
            updater._run_setup(Path(sys.argv[sys.argv.index("--test-update") + 1]))
        except Exception:
            import traceback
            (core.app_dir() / "update-run.log").write_text(traceback.format_exc(), "utf-8")
        return
    _crash_log()
    if os.environ.get("LOPRO_TEST_CRASH"):      # CI: checks that a hard crash ends up in the log console
        import faulthandler
        faulthandler._sigsegv()
    url = str(HERE / "ui" / "index.html")
    try:
        live.SERVER.ui_dir = HERE / "ui"
        if live.SERVER.start():
            url = f"http://127.0.0.1:{live.SERVER.port}/ui/index.html"
    except Exception:
        pass
    api = Api()
    win = webview.create_window("Lo Pro RPGM Translator", url, js_api=api,
                                width=1100, height=760, min_size=(820, 560), background_color="#1a1c22")
    UI.window = win
    webview.start(gui="edgechromium" if sys.platform == "win32" else None, debug=False)


if __name__ == "__main__":
    main()

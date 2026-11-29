"""Silero TTS (offline neural voices, best free Russian quality).

Silero models need PyTorch, which is far too big to ship inside the program, so on
first use we set up a private runtime in %APPDATA%\\RPGM Translator\\silero:
  python\\      - official embeddable Python 3.12 + torch (CPU) installed by pip
  model.pt     - the Silero model
and talk to a small worker process over stdin/stdout (JSON lines).
"""
import json, os, shutil, subprocess, sys, threading, zipfile
from pathlib import Path

import core

PY_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
GETPIP_URL = "https://bootstrap.pypa.io/get-pip.py"
TORCH = "torch==2.7.1"
MODEL_ID = "v5_cis_base"
MODEL_URL = "https://models.silero.ai/models/tts/ru/v5_cis_base.pt"
SR = 48000
# shown before the model is downloaded (real list is read from the model afterwards)
DEFAULT_SPEAKERS = ["ru_aigul", "ru_albina", "ru_alexandr", "ru_alfia", "ru_alfia2", "ru_bogdan", "ru_dmitriy", "ru_ekaterina", "ru_vika", "ru_gamat", "ru_igor", "ru_karina", "ru_kejilgan", "ru_kermen", "ru_marat", "ru_miyau", "ru_nurgul", "ru_oksana", "ru_onaoy", "ru_ramilia", "ru_roman", "ru_safarhuja", "ru_saida", "ru_sibday", "ru_zara", "ru_zhadyra", "ru_zhazira", "ru_zinaida", "ru_eduard"]
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
LOW_PRIO = 0x00004000 if sys.platform == "win32" else 0   # BELOW_NORMAL: the program and the game stay smooth

WORKER = r'''
import sys, json, wave, re, os
for _s in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
_n = max(1, min(4, (os.cpu_count() or 2) - 1))
os.environ.setdefault("OMP_NUM_THREADS", str(_n))
import torch
torch.set_num_threads(_n)
out = sys.stdout
sys.stdout = sys.stderr
def send(o):
    out.write(json.dumps(o, ensure_ascii=False) + "\n"); out.flush()
try:
    imp = torch.package.PackageImporter(sys.argv[1])
    model = imp.load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))
    sp = [s for s in getattr(model, "speakers", []) if s != "random"]
    send({"ready": True, "speakers": sp, "torch": torch.__version__})
except Exception as e:
    send({"ready": False, "error": repr(e)}); sys.exit(1)

def chunks(text, n=700):
    parts, cur = [], ""
    for s in re.split(r"(?<=[.!?…])\s+", text):
        while len(s) > n:
            parts.append(s[:n]); s = s[n:]
        if len(cur) + len(s) + 1 > n and cur:
            parts.append(cur); cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur: parts.append(cur)
    return parts

import traceback, inspect
VARIANTS = [dict(put_accent=True, put_yo=True, put_stress_homo=True, put_yo_homo=True),
            dict(put_accent=True, put_yo=True), {}]
good = []
def tts(text, speaker, sr):
    errs = []
    for kw in (good or VARIANTS):
        try:
            extra = {"lang": speaker.split("_")[0]} if "_" in speaker else {}
            try:
                a = model.apply_tts(text=text, speaker=speaker, sample_rate=sr, **kw, **extra)
            except TypeError:
                a = model.apply_tts(text=text, speaker=speaker, sample_rate=sr, **kw)
            if not good: good.append(kw)
            return a
        except Exception:
            errs.append(traceback.format_exc()[-700:])
    raise RuntimeError(" | ".join(errs))
try:
    sys.stderr.write("apply_tts" + str(inspect.signature(model.apply_tts)) + "\n")
    if os.environ.get("SILERO_DEBUG"):
        zr = imp.zip_reader
        for name in zr.get_all_records():
            if name.endswith("multi_acc_v3_package.py"):
                src = zr.get_record(name).decode("utf-8", "replace").splitlines()
                sys.stderr.write("=== " + name + "\n" + "\n".join(f"{i+1}: {l}" for i, l in enumerate(src) if 150 <= i <= 250) + "\n")
except Exception as e:
    sys.stderr.write("debug failed " + repr(e) + "\n")

for line in sys.stdin:
    try:
        req = json.loads(line)
        sr = int(req.get("sr", 48000))
        pieces = [tts(t, req["speaker"], sr) for t in chunks(req["text"])]
        a = torch.cat(pieces) if len(pieces) > 1 else pieces[0]
        pcm = (a.clamp(-1, 1) * 32767).to(torch.int16).numpy().tobytes()
        with wave.open(req["out"], "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
        send({"ok": True})
    except Exception as e:
        send({"ok": False, "error": str(e)[-1500:] or repr(e)})
'''


def home() -> Path:
    d = core.app_dir() / "silero"
    d.mkdir(parents=True, exist_ok=True)
    return d


def py_exe() -> Path:
    return home() / "python" / "python.exe"


def model_file() -> Path:
    return home() / (MODEL_ID + ".pt")


def _marker() -> Path:
    return home() / "python" / "torch.ok"


def installed() -> bool:
    return _marker().is_file() and model_file().is_file()


def speakers():
    f = home() / "speakers.json"
    try:
        sp = json.loads(f.read_text("utf-8"))
        if sp:
            return sp, True
    except Exception:
        pass
    return DEFAULT_SPEAKERS, False


def _run(args, progress, label, total_mb):
    """Runs pip & co. without a console window; turns pip's raw progress into progress()."""
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(home()),
                         creationflags=NO_WINDOW, text=True, encoding="utf-8", errors="replace")
    tail = []
    for ln in p.stdout:
        ln = ln.strip()
        if not ln:
            continue
        tail = (tail + [ln])[-15:]
        if progress and ln.startswith("Progress ") and " of " in ln:
            try:
                a, b = ln[9:].split(" of ")
                a, b = int(a), int(b)
                if b > (5 << 20):
                    progress(f"Скачиваю {label}: {a >> 20} из {b >> 20} МБ", a / b)
            except Exception:
                pass
        elif progress and (ln.startswith("Collecting") or ln.startswith("Installing")):
            progress(f"{label}: {ln[:90]}", None)
    if p.wait() != 0:
        raise RuntimeError(f"Не удалось установить {label}:\n" + "\n".join(tail[-6:]))


def _copy_vc_runtime(pydir: Path):
    """torch needs the MSVC runtime; the program already carries it, so put a copy next to python.exe."""
    src = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    for pat in ("msvcp140*.dll", "vcruntime140*.dll", "concrt140.dll", "vcomp140.dll"):
        for f in src.glob(pat):
            if not (pydir / f.name).exists():
                try:
                    shutil.copy2(f, pydir / f.name)
                except Exception:
                    pass


def install(progress=None):
    from voices import download
    pydir = home() / "python"
    if not _marker().is_file():
        if (pydir / "python.exe").is_file() is False:
            if pydir.exists():
                shutil.rmtree(pydir, ignore_errors=True)
            z = home() / "python.zip"
            download(PY_URL, z, "Python для Silero", progress)
            pydir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(z) as zf:
                zf.extractall(pydir)
            z.unlink()
            for pth in pydir.glob("python*._pth"):
                pth.write_text("python312.zip\n.\nLib\\site-packages\nimport site\n", "utf-8")
            _copy_vc_runtime(pydir)
        if not (pydir / "Lib" / "site-packages" / "pip").is_dir():
            gp = home() / "get-pip.py"
            download(GETPIP_URL, gp, "установщик пакетов", progress)
            if progress:
                progress("Устанавливаю установщик пакетов…", None)
            _run([str(py_exe()), str(gp), "--no-warn-script-location", "--disable-pip-version-check"], progress, "pip", 0)
            gp.unlink()
        if progress:
            progress("Скачиваю PyTorch (~200 МБ, один раз)…", None)
        _run([str(py_exe()), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check",
              "--progress-bar", "raw", TORCH, "numpy",
              "--index-url", "https://download.pytorch.org/whl/cpu", "--extra-index-url", "https://pypi.org/simple"],
             progress, "PyTorch", 200)
        _marker().write_text(TORCH, "utf-8")
    if not model_file().is_file():
        download(MODEL_URL, model_file(), "модель Silero", progress)
    (home() / "worker.py").write_text(WORKER, "utf-8")


class _Worker:
    def __init__(self):
        self.p = None
        self.lock = threading.Lock()
        self.info = {}

    def _start(self):
        (home() / "worker.py").write_text(WORKER, "utf-8")
        env = dict(os.environ)
        for k in ("PYTHONHOME", "PYTHONPATH"):
            env.pop(k, None)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        self.p = subprocess.Popen([str(py_exe()), "-u", str(home() / "worker.py"), str(model_file())],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(home() / "worker.log", "w", encoding="utf-8"),
                                  cwd=str(home()), creationflags=NO_WINDOW | LOW_PRIO, env=env,
                                  text=True, encoding="utf-8", errors="replace")
        ln = self.p.stdout.readline()
        try:
            self.info = json.loads(ln)
        except Exception:
            self.info = {"ready": False, "error": ln or "процесс завершился"}
        if not self.info.get("ready"):
            self.p = None
            err = self.info.get("error", "")
            if "DLL" in err or "dll" in err:
                err += ("\nУстановите Microsoft Visual C++ Redistributable: "
                        "https://aka.ms/vs/17/release/vc_redist.x64.exe")
            raise RuntimeError("Silero не запустился: " + err)
        sp = self.info.get("speakers") or []
        if sp:
            (home() / "speakers.json").write_text(json.dumps(sp), "utf-8")

    def ensure(self):
        with self.lock:
            if self.p is None or self.p.poll() is not None:
                self._start()
            return self.info

    def synth(self, text, speaker, out_wav):
        with self.lock:
            if self.p is None or self.p.poll() is not None:
                self._start()
            self.p.stdin.write(json.dumps({"text": text, "speaker": speaker, "out": str(out_wav), "sr": SR}, ensure_ascii=False) + "\n")
            self.p.stdin.flush()
            ln = self.p.stdout.readline()
            if not ln:
                self.p = None
                raise RuntimeError("Silero неожиданно завершился")
            r = json.loads(ln)
            if not r.get("ok"):
                err = r.get("error", "ошибка")
                if "ValueError" in err and "process_simple_text" in err:
                    raise RuntimeError("Silero не смог прочитать этот текст (в нём нет русских слов)")
                raise RuntimeError("Silero: " + err.strip().splitlines()[-1][-200:])


WORKER_PROC = _Worker()


def prepare(progress=None):
    before = speakers()
    if not installed():
        install(progress)
    if progress:
        progress("Запускаю Silero…", None)
    info = WORKER_PROC.ensure()
    return {"ok": True, "message": "Silero готов", "reload": speakers() != before, "torch": info.get("torch"),
            "speakers": len(info.get("speakers") or [])}


def synth(text, speaker, out_wav, progress=None):
    if not installed():
        install(progress)
    WORKER_PROC.synth(text, speaker, out_wav)

"""Pre-rendered voice-over for RPG Maker MV/MZ games.

Every message block is synthesized once into <game>/audio/voice/<key>.ogg, where key is
FNV-1a-32 of the raw message text exactly as $gameMessage.allText() returns it in the game.
RPGM_Voice.js plays the file; lines that change at runtime (\\V[n], \\P[n]) fall back to the
system voice. Engines: Microsoft Edge neural voices (online, free), Piper (offline), ElevenLabs (key).
"""
import asyncio
import base64
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import core

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RPGM-Translator"
VOICE_DIR = ("audio", "voice")


def fnv(s: str) -> str:
    """FNV-1a 32 over UTF-16 code units — identical to the JS version in RPGM_Voice.js."""
    h = 0x811C9DC5
    b = s.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return format(h, "08x")


# ---------------- extracting the lines ----------------

DYNAMIC = re.compile(r"\\[VvPp]\[\d+\]")


def _actors(data: Path):
    try:
        arr = json.loads((data / "Actors.json").read_text("utf-8-sig"))
        return {i: (a or {}).get("name", "") for i, a in enumerate(arr)}
    except Exception:
        return {}


def speakable(text: str, actors: dict, currency: str = "") -> str:
    t = re.sub(r"\\[Nn]\[(\d+)\]", lambda m: actors.get(int(m.group(1)), ""), text)
    t = t.replace("\\G", currency).replace("\\g", currency)
    t = re.sub(r"\\[A-Za-z]+\[[^\]]*\]", "", t)
    t = re.sub(r"\\[A-Za-z]+<[^>]*>", "", t)
    t = re.sub(r"\\[A-Za-z]+", "", t)
    t = re.sub(r"\\.", "", t)
    t = re.sub(r"<[^<>]{1,40}>", "", t)
    t = re.sub(r"[「」『』【】]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


PREFIX = re.compile(r"^([^:：「」。、.!?]{1,24})[:：]\s*")


def extract(web_path: str) -> dict:
    """{'lines': [{key, text, speaker}], 'speakers': {name: count}, 'dynamic': n}"""
    data = Path(web_path) / "data"
    actors = _actors(data)
    currency = ""
    try:
        currency = json.loads((data / "System.json").read_text("utf-8-sig")).get("currencyUnit", "")
    except Exception:
        pass
    lines, seen, speakers, dynamic = [], set(), {}, 0

    def walk_list(lst):
        nonlocal dynamic
        i = 0
        while i < len(lst or []):
            c = lst[i]
            if isinstance(c, dict) and c.get("code") == 101:
                j, texts = i + 1, []
                while j < len(lst) and isinstance(lst[j], dict) and lst[j].get("code") == 401:
                    texts.append(str(lst[j]["parameters"][0]))
                    j += 1
                if texts:
                    raw = "\n".join(texts)
                    p = c.get("parameters") or []
                    name = speakable(p[4], actors) if len(p) > 4 and isinstance(p[4], str) else ""
                    face = f"{p[0]}#{p[1]}" if len(p) > 1 and p[0] else ""
                    say = speakable(raw, actors, currency)
                    who = name or face
                    if not name:
                        m = PREFIX.match(say)
                        if m:
                            who = m.group(1)
                    if DYNAMIC.search(raw):
                        dynamic += 1
                    elif say and re.search(r"\w", say) and raw not in seen:
                        seen.add(raw)
                        text = f"{name}. {say}" if name else say
                        lines.append({"key": fnv(raw), "text": text, "speaker": who or ""})
                        speakers[who or ""] = speakers.get(who or "", 0) + 1
                i = j
                continue
            i += 1

    for f in sorted(data.glob("*.json")):
        n = f.name.lower()
        if not (re.match(r"map\d+\.json$", n) or n in ("commonevents.json", "troops.json")):
            continue
        try:
            d = json.loads(f.read_text("utf-8-sig"))
        except Exception:
            continue
        if n.startswith("map"):
            for ev in d.get("events") or []:
                for pg in (ev or {}).get("pages") or []:
                    walk_list(pg.get("list"))
        else:
            for x in d:
                if not x:
                    continue
                if n == "troops.json":
                    for pg in x.get("pages") or []:
                        walk_list(pg.get("list"))
                else:
                    walk_list(x.get("list"))
    return {"lines": lines, "speakers": speakers, "dynamic": dynamic}


# ---------------- engines ----------------

def _http(url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def download(url, dst: Path, label, progress=None):
    """Chunked download with progress(msg, frac); atomic rename."""
    tmp = dst.with_suffix(dst.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, 0
            while True:
                chunk = r.read(1 << 17)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if progress and (got - last > (1 << 20) or got == total):
                    last = got
                    progress(f"Скачиваю {label}: {got >> 20} из {total >> 20 if total else '?'} МБ", got / total if total else None)
    except Exception as e:
        try:
            tmp.unlink()
        except Exception:
            pass
        raise RuntimeError(f"Не удалось скачать {label}: {e}")
    os.replace(tmp, dst)


def _to_ogg(src: str, dst: Path):
    import soundfile as sf
    data, sr = sf.read(src)
    tmp = dst.with_suffix(".tmp.ogg")
    sf.write(str(tmp), data, sr, format="OGG", subtype="VORBIS")
    os.replace(tmp, dst)


# Microsoft Edge neural voices
def edge_voices(lang):
    import edge_tts
    vs = asyncio.run(edge_tts.list_voices())
    out = [{"id": v["ShortName"], "name": v["ShortName"].split("-", 2)[-1].replace("Neural", "") + f" ({v['Locale']}, {'жен.' if v['Gender'] == 'Female' else 'муж.'})",
            "lang": v["Locale"]} for v in vs if v["Locale"].lower().startswith(lang.lower())]
    return sorted(out, key=lambda v: v["id"])


def edge_synth(text, voice, rate, out: Path):
    import edge_tts
    pct = int(round((rate - 1) * 100))
    fd, tmp = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        asyncio.run(edge_tts.Communicate(text, voice, rate=f"{pct:+d}%").save(tmp))
        _to_ogg(tmp, out)
    finally:
        os.unlink(tmp)


# Piper (offline)
PIPER_INDEX = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"
PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
_piper = {}
_piper_lock = threading.Lock()


def piper_dir():
    d = core.app_dir() / "piper"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _piper_index():
    f = piper_dir() / "voices.json"
    try:
        f.write_bytes(_http(PIPER_INDEX, timeout=30))
    except Exception:
        if not f.is_file():
            raise RuntimeError("Не удалось загрузить список голосов Piper. Проверьте интернет.")
    return json.loads(f.read_text("utf-8"))


def piper_voices(lang):
    idx = _piper_index()
    out = []
    for k, v in idx.items():
        code = v.get("language", {}).get("code", "")
        if code.lower().startswith(lang.lower()):
            mb = sum(f.get("size_bytes", 0) for p, f in v.get("files", {}).items() if p.endswith(".onnx")) >> 20
            have = " ✓" if (piper_dir() / (k + ".onnx")).is_file() else f" — {mb} МБ"
            out.append({"id": k, "name": f"{v.get('name', k)} · {v.get('quality', '')} ({code}){have}", "lang": code})
    return sorted(out, key=lambda v: v["id"])


def _piper_load(voice_id, progress=None):
    with _piper_lock:
        if voice_id in _piper:
            return _piper[voice_id]
        onnx = piper_dir() / (voice_id + ".onnx")
        cfg = piper_dir() / (voice_id + ".onnx.json")
        if not onnx.is_file() or not cfg.is_file():
            idx = _piper_index()
            if voice_id not in idx:
                raise RuntimeError(f"Голос Piper {voice_id} не найден в каталоге")
            for rel in idx[voice_id]["files"]:
                if rel.endswith(".onnx.json"):
                    download(PIPER_BASE + rel, cfg, f"настройки голоса {voice_id}", progress)
                elif rel.endswith(".onnx"):
                    download(PIPER_BASE + rel, onnx, f"голос {voice_id}", progress)
            if progress:
                progress(f"Голос {voice_id} скачан", 1)
        from piper import PiperVoice
        _piper[voice_id] = PiperVoice.load(str(onnx), config_path=str(cfg))
        return _piper[voice_id]


def piper_synth(text, voice_id, rate, out: Path, progress=None):
    from piper import SynthesisConfig
    v = _piper_load(voice_id, progress)
    fd, tmp = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        with wave.open(tmp, "wb") as w:
            v.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / max(0.3, rate)))
        _to_ogg(tmp, out)
    finally:
        os.unlink(tmp)


# ElevenLabs (API key)
def eleven_voices(key):
    if not key:
        raise RuntimeError("Введите ключ ElevenLabs")
    d = json.loads(_http("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key.strip()}))
    return [{"id": v["voice_id"], "name": v["name"] + (" (" + ", ".join(str(x) for x in (v.get("labels") or {}).values()) + ")" if v.get("labels") else ""), "lang": ""} for v in d.get("voices", [])]


def eleven_synth(text, voice, rate, out: Path, key):
    body = json.dumps({"text": text, "model_id": "eleven_multilingual_v2",
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "speed": max(0.7, min(1.2, rate))}}).encode()
    try:
        mp3 = _http(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128", body,
                    {"xi-api-key": key.strip(), "Content-Type": "application/json", "Accept": "audio/mpeg"}, 120)
    except urllib.error.HTTPError as e:
        why = {401: " — неверный ключ", 402: " — закончились символы на счёте", 429: " — слишком много запросов"}.get(e.code, "")
        raise RuntimeError(f"ElevenLabs ответил {e.code}{why}")
    fd, tmp = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        Path(tmp).write_bytes(mp3)
        _to_ogg(tmp, out)
    finally:
        os.unlink(tmp)


def prepare(engine, voice, progress=None):
    """Download / load a voice ahead of time so the user sees progress and errors."""
    if engine == "piper":
        _piper_load(voice, progress)
        return {"ok": True, "message": "Голос готов"}
    if engine == "edge":
        fd, tmp = tempfile.mkstemp(suffix=".ogg")
        os.close(fd)
        try:
            edge_synth("Проверка.", voice, 1.0, Path(tmp))
        finally:
            os.unlink(tmp)
        return {"ok": True, "message": "Голос Edge доступен"}
    return {"ok": True}


def list_voices(engine, lang, key=""):
    if engine == "edge":
        return edge_voices(lang)
    if engine == "piper":
        return piper_voices(lang)
    if engine == "eleven":
        return eleven_voices(key)
    return []


def synth(engine, voice, text, rate, out: Path, key="", progress=None):
    if engine == "edge":
        return edge_synth(text, voice, rate, out)
    if engine == "piper":
        return piper_synth(text, voice, rate, out, progress)
    if engine == "eleven":
        return eleven_synth(text, voice, rate, out, key)
    raise RuntimeError("Неизвестный синтезатор")


def preview(engine, voice, text, rate, key=""):
    """Returns a data: URL with an OGG sample, for the app's ▶ button."""
    fd, tmp = tempfile.mkstemp(suffix=".ogg")
    os.close(fd)
    try:
        synth(engine, voice, text, rate, Path(tmp), key)
        return "data:audio/ogg;base64," + base64.b64encode(Path(tmp).read_bytes()).decode()
    finally:
        os.unlink(tmp)


# ---------------- generating the whole game ----------------

def voice_dir(web_path) -> Path:
    return Path(web_path).joinpath(*VOICE_DIR)


def generate(web_path, engine, narrator, cast, rate, key="", progress=None, should_stop=lambda: False):
    """cast: {speaker: voice_id}. Returns counts. Existing identical files are reused."""
    info = extract(web_path)
    out_dir = voice_dir(web_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_f = out_dir / "meta.json"
    try:
        meta = json.loads(meta_f.read_text("utf-8"))
    except Exception:
        meta = {}
    jobs = []
    for ln in info["lines"]:
        v = cast.get(ln["speaker"]) or narrator
        sig = fnv(f"{engine}|{v}|{rate}|{ln['text']}")
        f = out_dir / (ln["key"] + ".ogg")
        if meta.get(ln["key"]) == sig and f.is_file():
            continue
        jobs.append((ln, v, sig, f))
    total, done, errors = len(jobs), 0, []
    lock = threading.Lock()
    state = {"fails_in_row": 0, "pauses": 0, "fatal": None}

    def work(job):
        nonlocal done
        ln, v, sig, f = job
        if should_stop() or state["fatal"]:
            return
        last = None
        for attempt in range(3):
            if should_stop() or state["fatal"]:
                return
            try:
                synth(engine, v, ln["text"], rate, f, key, progress)
                with lock:
                    meta[ln["key"]] = sig
                    state["fails_in_row"] = 0
                last = None
                break
            except Exception as e:
                last = e
                time.sleep(1.5 * (attempt + 1))
        with lock:
            done += 1
            if last is not None:
                errors.append(f"{ln['text'][:40]}…: {last}")
                state["fails_in_row"] += 1
            if progress and (done % 5 == 0 or done == total):
                progress(f"Озвучиваю реплики: {done} из {total}" + (f" · пропущено {len(errors)}" if errors else ""), done / max(1, total))
            if done % 50 == 0:
                meta_f.write_text(json.dumps(meta), "utf-8")
            pause = state["fails_in_row"] >= 10
            if pause:
                state["fails_in_row"] = 0
                state["pauses"] += 1
                if state["pauses"] > 3:
                    state["fatal"] = f"Сервис перестал отвечать: {last}"
        if pause and not state["fatal"]:
            if progress:
                progress("Сервис ограничил запросы — пауза 30 секунд, потом продолжу сам…", None)
            time.sleep(30)

    workers = {"edge": 3, "eleven": 2}.get(engine, 1)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, jobs))
    # index of available keys (the plugin loads it once)
    keys = [ln["key"] for ln in info["lines"] if (out_dir / (ln["key"] + ".ogg")).is_file()]
    meta_f.write_text(json.dumps(meta), "utf-8")
    (out_dir / "index.json").write_text(json.dumps(keys), "utf-8")
    return {"lines": len(info["lines"]), "made": done - len(errors), "reused": len(info["lines"]) - total,
            "errors": errors[:10], "failed": len(errors), "fatal": state["fatal"], "dynamic": info["dynamic"], "ready": len(keys)}


def remove_files(web_path):
    import shutil
    d = voice_dir(web_path)
    if d.is_dir():
        shutil.rmtree(d)

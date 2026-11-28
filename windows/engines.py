"""Translation engines: Google (no key, unofficial), Argos (offline), DeepL (API key)."""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core import app_dir

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RPGM-Translator"


def _http(url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---------------- Google (unofficial web endpoint, no key) ----------------

def _google_one(text, src, tgt):
    q = urllib.parse.urlencode({"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": text})
    for attempt in range(4):
        try:
            data = json.loads(_http("https://translate.googleapis.com/translate_a/single?" + q, timeout=30))
            return "".join(part[0] for part in data[0] if part and part[0])
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("Google временно ограничил запросы (429). Подождите несколько минут или выберите другой переводчик.")


def google(texts, src, tgt):
    zh = {"zh": "zh-CN"}
    with ThreadPoolExecutor(max_workers=4) as ex:
        return list(ex.map(lambda t: _google_one(t, zh.get(src, src), zh.get(tgt, tgt)), texts))


# ---------------- Bing / Microsoft Translator (free Edge token, no key) ----------------

_bing = {"token": None, "until": 0}
_bing_lock = threading.Lock()
BING_LANG = {"zh": "zh-Hans"}


def _bing_token():
    with _bing_lock:
        if _bing["token"] and time.time() < _bing["until"]:
            return _bing["token"]
        tok = _http("https://edge.microsoft.com/translate/auth", timeout=20).decode().strip()
        if not tok or len(tok) < 50:
            raise RuntimeError("Bing не выдал токен")
        _bing.update(token=tok, until=time.time() + 8 * 60)
        return tok


def bing(texts, src, tgt):
    out = []
    for i in range(0, len(texts), 50):
        part = texts[i:i + 50]
        url = ("https://api-edge.cognitive.microsofttranslator.com/translate?api-version=3.0"
               f"&from={BING_LANG.get(src, src)}&to={BING_LANG.get(tgt, tgt)}")
        body = json.dumps([{"Text": t} for t in part]).encode("utf-8")
        for attempt in range(3):
            try:
                raw = _http(url, body, {"Authorization": "Bearer " + _bing_token(), "Content-Type": "application/json"}, 60)
                out += [x["translations"][0]["text"] for x in json.loads(raw)]
                break
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    _bing["token"] = None
                elif e.code == 429:
                    time.sleep(5 * (attempt + 1))
                elif attempt == 2:
                    raise RuntimeError(f"Bing ответил {e.code}")
                if attempt == 2:
                    raise RuntimeError("Bing временно ограничил запросы. Подождите или выберите другой переводчик.")
    return out


# ---------------- Yandex (free mobile-app endpoint, no key) ----------------

_ya_id = None


def yandex(texts, src, tgt):
    global _ya_id
    import uuid
    if not _ya_id:
        _ya_id = uuid.uuid4().hex + "-0-0"
    out = []
    for i in range(0, len(texts), 20):
        part = texts[i:i + 20]
        q = urllib.parse.urlencode({"id": _ya_id, "srv": "android", "lang": f"{src}-{tgt}", "format": "text"})
        body = urllib.parse.urlencode([("text", t) for t in part]).encode()
        try:
            raw = _http("https://translate.yandex.net/api/v1/tr.json/translate?" + q, body,
                        {"Content-Type": "application/x-www-form-urlencoded"}, 60)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Яндекс ответил {e.code}" + (" — бесплатный доступ временно закрыт, выберите другой переводчик" if e.code in (403, 429) else ""))
        d = json.loads(raw)
        if d.get("code") != 200 or len(d.get("text", [])) != len(part):
            raise RuntimeError("Яндекс: " + str(d.get("message") or d.get("code")))
        out += d["text"]
    return out


# ---------------- MyMemory (free, ~5000 chars/day without key) ----------------

def mymemory(texts, src, tgt):
    out = []
    for t in texts:
        q = urllib.parse.urlencode({"q": t[:480], "langpair": f"{src}|{tgt}"})
        d = json.loads(_http("https://api.mymemory.translated.net/get?" + q, timeout=30))
        if d.get("responseStatus") not in (200, "200"):
            raise RuntimeError("MyMemory: " + str(d.get("responseDetails") or "дневной лимит исчерпан"))
        out.append(d["responseData"]["translatedText"])
    return out


# ---------------- DeepL ----------------

def deepl(texts, src, tgt, key):
    key = (key or "").strip()
    if not key:
        raise RuntimeError("Введите ключ DeepL API")
    host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
    t = tgt.upper()
    t = {"EN": "EN-US", "PT": "PT-BR"}.get(t, t)
    body = [("source_lang", src.upper()), ("target_lang", t), ("preserve_formatting", "1")] + [("text", x) for x in texts]
    try:
        raw = _http(f"https://{host}/v2/translate", urllib.parse.urlencode(body).encode(),
                    {"Authorization": "DeepL-Auth-Key " + key, "Content-Type": "application/x-www-form-urlencoded"}, 90)
    except urllib.error.HTTPError as e:
        why = {403: " — неверный ключ", 456: " — лимит символов исчерпан", 429: " — слишком много запросов"}.get(e.code, "")
        raise RuntimeError(f"DeepL ответил {e.code}{why}")
    return [x["text"] for x in json.loads(raw)["translations"]]


# ---------------- Argos (offline: CTranslate2 + SentencePiece) ----------------

INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
_lock = threading.Lock()
_loaded = {}


def models_dir():
    d = app_dir() / "argos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index():
    f = models_dir() / "index.json"
    try:
        raw = _http(INDEX_URL, timeout=30)
        f.write_bytes(raw)
    except Exception:
        if not f.is_file():
            raise RuntimeError("Не удалось загрузить список моделей Argos. Проверьте интернет.")
        raw = f.read_bytes()
    return json.loads(raw)


def _route(src, tgt):
    """Direct pair, or a pivot through English."""
    if src == tgt:
        return []
    if src == "en" or tgt == "en":
        return [(src, tgt)]
    return [(src, "en"), ("en", tgt)]


def _installed(a, b):
    d = models_dir() / f"{a}_{b}"
    return d if (d / "ok").is_file() else None


def ensure_models(src, tgt, progress=None):
    idx = None
    for a, b in _route(src, tgt):
        if _installed(a, b):
            continue
        idx = idx or _index()
        pkg = next((p for p in idx if p.get("from_code") == a and p.get("to_code") == b), None)
        if not pkg:
            raise RuntimeError(f"У Argos нет модели {a} → {b}")
        url = next((l for l in pkg.get("links", []) if l.startswith("http")), None)
        if not url:
            raise RuntimeError(f"Нет ссылки на модель {a} → {b}")
        dest = models_dir() / f"{a}_{b}"
        tmp = models_dir() / f"{a}_{b}.download"
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if progress:
                    progress(f"Скачиваю модель {a} → {b}: {got >> 20} из {total >> 20 if total else '?'} МБ")
        with zipfile.ZipFile(tmp) as z:
            z.extractall(dest)
        tmp.unlink()
        (dest / "ok").write_text(url)


def _load(a, b):
    key = f"{a}_{b}"
    if key in _loaded:
        return _loaded[key]
    import ctranslate2
    import sentencepiece
    d = _installed(a, b)
    model_dir = next(p.parent for p in d.rglob("model.bin"))
    pkg_dir = model_dir.parent
    sp_file = next(iter(sorted(pkg_dir.glob("*.model"))), None) or next(d.rglob("sentencepiece.model"))
    meta = {}
    m = pkg_dir / "metadata.json"
    if m.is_file():
        meta = json.loads(m.read_text("utf-8"))
    tr = ctranslate2.Translator(str(model_dir), device="cpu", inter_threads=1, intra_threads=0)
    sp = sentencepiece.SentencePieceProcessor(model_file=str(sp_file))
    _loaded[key] = (tr, sp, meta.get("target_prefix", ""))
    return _loaded[key]


def _argos_pair(texts, a, b):
    tr, sp, prefix = _load(a, b)
    toks = [sp.encode(t, out_type=str) for t in texts]
    kw = {"beam_size": 2, "max_batch_size": 16, "replace_unknowns": True, "length_penalty": 0.2}
    if prefix:
        kw["target_prefix"] = [[prefix]] * len(toks)
    res = tr.translate_batch(toks, **kw)
    out = []
    for r in res:
        pieces = r.hypotheses[0]
        if prefix and pieces and pieces[0] == prefix:
            pieces = pieces[1:]
        out.append(sp.decode(pieces))
    return out


def argos(texts, src, tgt, progress=None):
    with _lock:
        ensure_models(src, tgt, progress)
        cur = list(texts)
        for a, b in _route(src, tgt):
            cur = _argos_pair(cur, a, b)
        return cur


def translate(texts, src, tgt, engine, key="", progress=None):
    if engine == "deepl":
        return deepl(texts, src, tgt, key)
    if engine == "argos":
        return argos(texts, src, tgt, progress)
    if engine == "bing":
        return bing(texts, src, tgt)
    if engine == "yandex":
        return yandex(texts, src, tgt)
    if engine == "mymemory":
        return mymemory(texts, src, tgt)
    return google(texts, src, tgt)

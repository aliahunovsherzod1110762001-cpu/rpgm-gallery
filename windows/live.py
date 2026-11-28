"""Live translation server (MTool-style).

The game plugin RPGM_LiveTr.js POSTs the text it is about to show to http://127.0.0.1:<port>/tr.
Known phrases come from the game's translation memory instantly; new ones are translated right
away with priority. A background worker translates the rest of the game ahead of the player.
"""
import json
import secrets
import threading
import urllib.parse
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import core
import engines

PORTS = [47613, 47614, 47615, 47616]


class Game:
    def __init__(self, path, src, tgt, engine, key):
        self.path, self.src, self.tgt, self.engine, self.key = path, src, tgt, engine, key
        self.pair = f"{src}-{tgt}"
        try:
            self.mem = json.loads(core.load_memory(path, self.pair))
        except Exception:
            self.mem = {}
        self.lock = threading.Lock()          # memory
        self.tr_lock = threading.Lock()       # one translation call at a time per game
        self.live_waiting = 0
        self.dirty = 0
        self.stats = {"live": 0, "liveNew": 0, "background": 0, "total": 0, "error": ""}
        self.stop = False

    def save(self, force=False):
        with self.lock:
            if not self.dirty and not force:
                return
            text = json.dumps(self.mem, ensure_ascii=False)
            self.dirty = 0
        core.save_memory(self.path, self.pair, text)

    def translate(self, texts, live):
        """Returns translations for texts (None where it failed)."""
        with self.lock:
            out = [self.mem.get(t) for t in texts]
        missing = [t for t, o in zip(texts, out) if o is None]
        missing = list(dict.fromkeys(missing))
        if missing:
            if live:
                self.live_waiting += 1
            try:
                with self.tr_lock:
                    with self.lock:
                        missing = [t for t in missing if t not in self.mem]
                    if missing:
                        res = engines.translate(missing, self.src, self.tgt, self.engine, self.key)
                        with self.lock:
                            for s, r in zip(missing, res):
                                if isinstance(r, str) and r.strip():
                                    self.mem[s] = r
                                    self.dirty += 1
                        if live:
                            self.stats["liveNew"] += len(missing)
                        else:
                            self.stats["background"] += len(missing)
            except Exception as e:
                self.stats["error"] = str(e)
            finally:
                if live:
                    self.live_waiting -= 1
            with self.lock:
                out = [self.mem.get(t) for t in texts]
            if self.dirty >= 100:
                self.save()
        if live:
            self.stats["live"] += len(texts)
        return out


class Server:
    def __init__(self):
        self.games = {}
        self.httpd = None
        self.port = None
        self.token = secrets.token_hex(16)
        self.allowed = set()
        self.ui_dir = None
        self.voicemaps = {}
        self.workers = {}

    def start(self):
        handler = self._handler()
        for p in PORTS:
            try:
                self.httpd = ThreadingHTTPServer(("127.0.0.1", p), handler)
                self.port = p
                break
            except OSError:
                continue
        if not self.httpd:
            raise RuntimeError("Не удалось открыть локальный порт для живого перевода")
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=self._autosave, daemon=True).start()
        return self.port

    def _autosave(self):
        while True:
            time.sleep(15)
            for g in list(self.games.values()):
                try:
                    g.save()
                except Exception:
                    pass

    def register(self, path, src, tgt, engine, key):
        old = self.games.get(path)
        if old and (old.src, old.tgt) == (src, tgt):
            old.engine, old.key = engine, key
            return old
        if old:
            old.stop = True
            old.save(force=True)
        g = Game(path, src, tgt, engine, key)
        self.games[path] = g
        return g

    def background(self, path, segments, batch=16):
        """Translate the whole game ahead of the player; yields to live requests."""
        g = self.games[path]
        todo = [s for s in dict.fromkeys(segments) if s not in g.mem]
        g.stats["total"] = len(set(segments))

        def run():
            i = 0
            while i < len(todo) and not g.stop:
                if g.live_waiting:
                    time.sleep(0.05)
                    continue
                part = [s for s in todo[i:i + batch] if s not in g.mem]
                i += batch
                if part:
                    g.translate(part, live=False)
                    if g.stats["error"]:
                        time.sleep(2)
            g.save(force=True)

        t = threading.Thread(target=run, daemon=True)
        self.workers[path] = t
        t.start()

    def stats(self, path):
        g = self.games.get(path)
        if not g:
            return {"running": False}
        known = len(g.mem)
        return {"running": True, "known": known, **g.stats}

    def _handler(self):
        server = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Access-Control-Max-Age", "86400")
                self.end_headers()

            def _app_req(self):
                """Program window ↔ game files (big JSON goes over HTTP instead of the window bridge)."""
                u = urllib.parse.urlparse(self.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                if q.get("t") != server.token:
                    return None, None, None
                game = q.get("game", "")
                if game not in server.allowed:
                    return None, None, None
                return u.path, q, game

            def _raw(self, code, body: bytes):
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path.startswith("/ping"):
                    return self._send(200, {"ok": True, "app": "Lo Pro RPGM Translator"})
                if self.path.startswith("/ui/") and server.ui_dir:
                    name = urllib.parse.unquote(urllib.parse.urlparse(self.path).path[4:])
                    f = (server.ui_dir / name).resolve()
                    if server.ui_dir.resolve() not in f.parents or not f.is_file():
                        return self._send(404, {"error": "not found"})
                    ct = {".html": "text/html", ".js": "application/javascript", ".css": "text/css",
                          ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon"}.get(f.suffix.lower(), "application/octet-stream")
                    b = f.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", ct + ("; charset=utf-8" if ct.startswith(("text", "application/j")) else ""))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    self.wfile.write(b)
                    return
                if self.path.startswith("/app/"):
                    p, q, game = self._app_req()
                    if p is None:
                        return self._send(403, {"error": "forbidden"})
                    src = core._src_dir(Path(game))
                    if p == "/app/list":
                        return self._send(200, sorted("data/" + f.name for f in src.iterdir()
                                                      if f.is_file() and f.suffix.lower() == ".json"))
                    if p == "/app/file":
                        name = Path(q.get("name", "")).name
                        f = src / name
                        if not name.lower().endswith(".json") or not f.is_file():
                            return self._send(404, {"error": "not found"})
                        b = f.read_bytes()
                        if b[:3] == b"\xef\xbb\xbf":
                            b = b[3:]
                        return self._raw(200, b)
                self._send(404, {"error": "not found"})

            def do_POST(self):
                if self.path.startswith("/app/voicemap"):
                    p, q, game = self._app_req()
                    if p is None:
                        return self._send(403, {"error": "forbidden"})
                    n = int(self.headers.get("Content-Length") or 0)
                    m = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                    server.voicemaps[game] = m if isinstance(m, dict) and m else None
                    return self._send(200, {"ok": True, "n": len(m or {})})
                if self.path.startswith("/app/write"):
                    p, q, game = self._app_req()
                    if p is None:
                        return self._send(403, {"error": "forbidden"})
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                        files = json.loads(self.rfile.read(n).decode("utf-8"))
                        return self._send(200, core.write_translation(game, files))
                    except Exception as e:
                        return self._send(500, {"error": str(e)})
                if not self.path.startswith("/tr"):
                    return self._send(404, {"error": "not found"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    req = json.loads(self.rfile.read(n).decode("utf-8"))
                    g = server.games.get(req.get("game"))
                    if not g:
                        return self._send(409, {"error": "game not registered"})
                    texts = [t for t in req.get("texts", []) if isinstance(t, str)][:200]
                    return self._send(200, {"results": g.translate(texts, live=True)})
                except Exception as e:
                    return self._send(500, {"error": str(e)})

        return H


SERVER = Server()

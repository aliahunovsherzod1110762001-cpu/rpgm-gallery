"""CI self-test: real translations through each engine (no GUI)."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(__file__))
import engines

def run(name, fn):
    try:
        print(f"{name}: OK -> {fn()}")
        return True
    except Exception:
        print(f"{name}: FAIL\n{traceback.format_exc()}")
        return False

ok_argos = run("argos en->ru", lambda: engines.argos(["Welcome to the village, {0}!", "Potion"], "en", "ru", print))
ok_google = run("google ja->ru", lambda: engines.google(["ようこそ、{0}さん！", "ポーション"], "ja", "ru"))
ok_bing = run("bing ja->ru", lambda: (engines.bing(["ようこそ、{0}さん！", "ポーション"], "ja", "ru"), engines._bing_mode))
ok_yandex = run("yandex ja->ru", lambda: engines.yandex(["ようこそ、{0}さん！", "ポーション"], "ja", "ru"))
ok_mm = run("mymemory ja->ru", lambda: engines.mymemory(["ポーション"], "ja", "ru"))
open("selftest-result.txt", "w", encoding="utf-8").write(f"argos={ok_argos} google={ok_google}\n")

# ---- voices ----
import voices
from pathlib import Path
def tts(engine, voice):
    out = Path(f"selftest-{engine}.ogg")
    voices.synth(engine, voice, "Привет! Это проверка озвучки.", 1.0, out, "", print)
    return f"{out} {out.stat().st_size} bytes"
ok_edge = run("edge voices ru", lambda: [v["id"] for v in voices.edge_voices("ru")])
ok_edge_tts = run("edge tts", lambda: tts("edge", "ru-RU-SvetlanaNeural"))
ok_piper_list = run("piper voices ru", lambda: [v["id"] for v in voices.piper_voices("ru")])
ok_piper = run("piper tts", lambda: tts("piper", "ru_RU-irina-medium"))
open("selftest-result.txt", "a", encoding="utf-8").write(f"edge={ok_edge_tts} piper={ok_piper}\n")
ok_google_tts = run("google tts", lambda: tts("google", "ru"))
open("selftest-result.txt", "a", encoding="utf-8").write(f"google_tts={ok_google_tts}\n")

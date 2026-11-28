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
open("selftest-result.txt", "w", encoding="utf-8").write(f"argos={ok_argos} google={ok_google}\n")

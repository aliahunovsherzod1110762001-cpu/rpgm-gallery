"""CI only: downloads the official RTPs, tells which installer each one is, tries a silent install."""
import os, subprocess, sys, time
os.environ.setdefault("APPDATA", os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(__file__))
import rtp
out = open("rtp-test.txt", "w", encoding="utf-8")
def p(*a):
    print(*a); out.write(" ".join(str(x) for x in a) + "\n"); out.flush()
for eng in ("VX Ace", "VX", "XP"):
    try:
        t = time.time()
        exe = rtp.download_pack(eng, None)
        b = exe.read_bytes()
        kind = [k for k in (b"Inno Setup", b"InstallShield", b"Nullsoft", b"NSIS", b"Wise", b"7-Zip", b"WixBundle", b"MSI") if k in b]
        p(eng, "OK", exe, exe.stat().st_size >> 20, "MB", kind, f"{time.time()-t:.0f}s")
        flags = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" if b"Inno Setup" in b else "/S" if (b"Nullsoft" in b or b"NSIS" in b) else "/s /v/qn"
        try:
            r = subprocess.run(f'"{exe}" {flags}', cwd=str(exe.parent), timeout=240, shell=True)
            p("  silent", flags, "exit", r.returncode)
        except subprocess.TimeoutExpired:
            p("  silent", flags, "TIMEOUT")
        p("  installed:", rtp.installed_path(eng, rtp.PACKS[eng][1]))
    except Exception as e:
        p(eng, "FAIL", repr(e))

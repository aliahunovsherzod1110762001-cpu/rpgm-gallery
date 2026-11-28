"""Small audio helpers for voice-over: pitch / tempo change and pauses.

pitch is a factor (1.2 = 20% higher), rate is a tempo factor (1.5 = 50% faster).
Pitch is changed by resampling, then tempo is corrected with WSOLA so the voice
keeps its speed (or gets the asked one) without sounding like a cartoon.
"""
import re
import numpy as np


def mono(x):
    x = np.asarray(x, dtype=np.float32)
    return x.mean(axis=1) if x.ndim > 1 else x


def resample(x, factor):
    """Changes length by `factor` (0.5 = half as long → higher pitch when played at the same rate)."""
    n = max(1, int(round(len(x) * factor)))
    if n == len(x):
        return x
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def stretch(x, sr, speed):
    """WSOLA time-stretch: speed > 1 → shorter, same pitch."""
    if abs(speed - 1) < 0.02 or len(x) < sr // 10:
        return x
    N = int(sr * 0.04)               # 40 ms frames
    Hs = N // 2                      # synthesis hop
    Ha = Hs * speed                  # analysis hop
    tol = N // 4
    win = np.hanning(N).astype(np.float32)
    xp = np.concatenate([np.zeros(tol, np.float32), x, np.zeros(N + tol + int(Ha) + 2, np.float32)])
    frames = int((len(x) / speed) / Hs) + 1
    out = np.zeros(frames * Hs + N, np.float32)
    norm = np.zeros_like(out)
    prev = tol                       # where the previously copied frame started in xp
    for k in range(frames):
        nominal = int(round(k * Ha)) + tol
        if k == 0:
            pos = nominal
        else:
            target = xp[prev + Hs: prev + Hs + N]          # natural continuation of the last frame
            lo = max(0, nominal - tol)
            seg = xp[lo: nominal + tol + N]
            if len(seg) < N or len(target) < N:
                pos = nominal
            else:
                d = 4 if sr > 16000 else 2          # search on a decimated signal: ~10x faster
                c = np.correlate(seg[::d], target[::d], mode="valid")
                pos = lo + d * int(np.argmax(c))
        fr = xp[pos: pos + N]
        if len(fr) < N:
            break
        o = k * Hs
        out[o: o + N] += fr * win
        norm[o: o + N] += win
        prev = pos
    norm[norm < 1e-3] = 1
    y = out / norm
    return y[: int(len(x) / speed)]


def shape(x, sr, rate=1.0, pitch=1.0):
    """Applies pitch and tempo to a ready recording."""
    x = mono(x)
    if abs(pitch - 1) >= 0.02:
        x = resample(x, 1.0 / pitch)      # now pitch is right, but tempo is ×pitch
        speed = rate / pitch
    else:
        speed = rate
    return stretch(x, sr, speed)


def silence(sr, ms):
    return np.zeros(int(sr * max(0, ms) / 1000), np.float32)


def trim(x, thr=0.01):
    """Cuts leading/trailing silence so the user's pauses are exact."""
    idx = np.nonzero(np.abs(x) > thr)[0]
    if not len(idx):
        return x[:0]
    pad = 200
    return x[max(0, idx[0] - pad): idx[-1] + pad]


SENT = re.compile(r"(?<=[.!?…。！？])\s+")


def segments(text, line_ms=0, sent_ms=0):
    """[(text, pause_after_ms)] — splits by lines and sentences only where a pause is set."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not line_ms and not sent_ms:
        return [(" ".join(lines), 0)]
    if not line_ms:
        lines = [" ".join(lines)]
    out = []
    for li, ln in enumerate(lines):
        parts = [p for p in SENT.split(ln) if p.strip()] if sent_ms else [ln]
        for pi, p in enumerate(parts):
            last_in_line = pi == len(parts) - 1
            gap = (line_ms if li < len(lines) - 1 else 0) if last_in_line else sent_ms
            out.append((p, gap))
    # merge pieces without letters (e.g. "…") into the previous one
    merged = []
    for t, g in out:
        if merged and not re.search(r"\w", t):
            merged[-1] = (merged[-1][0] + " " + t, g)
        else:
            merged.append((t, g))
    return merged or [(text, 0)]

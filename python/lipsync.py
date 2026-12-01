"""Lip-sync features from Aeon's own played voice (for the 3D face).

Each 10 ms block that goes to the speaker is analysed over the last ~32 ms:
loudness plus where the energy sits in the spectrum, which is what shapes a
mouth: F1 high = open jaw ("aa"), F2 high = spread lips ("ee"), all energy low
= rounded lips ("oo"), energy above 3.5 kHz = teeth together ("s", "f", "sh").
Entries are stamped with the time they will actually leave the speaker
(callback time + output latency), so the face reads the block you HEAR now,
not the one just written to the buffer.

  ls = LipSync(16000); ls.push(block, time.monotonic(), latency)
  ls.now() -> {"lv", "aa", "ee", "oo", "ss"}   (all 0..1, averaged over 40 ms)
"""
from __future__ import annotations

import time
from collections import deque

import numpy as np

_N = 512


class LipSync:
    def __init__(self, sr: int = 16000):
        self.sr = sr
        self._ring = np.zeros(_N, dtype=np.float32)
        self._win = np.hanning(_N).astype(np.float32)
        f = np.fft.rfftfreq(_N, 1.0 / sr)
        edges = (150, 450, 1000, 1800, 3500, min(7500, sr / 2 - 1))
        self._bands = [(f >= a) & (f < b) for a, b in zip(edges, edges[1:])]
        self._q: deque = deque(maxlen=96)     # ~1 s: the voice is analysed up to 150 ms ahead
        self.lag = 0.0

    def push(self, block: np.ndarray, t: float | None = None, latency: float = 0.0):
        n = len(block)
        if n >= _N:
            self._ring[:] = block[-_N:]
        else:
            self._ring[:-n] = self._ring[n:]
            self._ring[-n:] = block
        t = time.monotonic() if t is None else t
        self._q.append((t + latency, self.features(block)))

    def clear(self):
        """Playback was cut: drop the analysed-ahead blocks that will never be heard."""
        self._q.clear()

    def features(self, block: np.ndarray) -> tuple:
        rms = float(np.sqrt(np.mean(np.square(block, dtype=np.float64)))) if len(block) else 0.0
        if rms < 2e-4:
            return (rms, 0.0, 0.0, 0.0, 0.0)
        p = np.abs(np.fft.rfft(self._ring * self._win)) ** 2
        lo, f1, mid, hi, s = (float(p[m].sum()) for m in self._bands)
        tot = lo + f1 + mid + hi + s + 1e-12
        voiced = lo + f1 + mid + 1e-12
        # thresholds measured on a female neural voice (power ratios):
        # father f1/(lo+f1)=.53, cat .41, who .14, see .06; hi/voiced: see .05,
        # cat .27, who .001, boot .012; fricatives put ~.97 of power above 3.5 kHz
        ss = _ramp(s / tot, 0.40, 0.80)
        v = 1.0 - ss
        hv = hi / voiced
        openf = f1 / (lo + f1 + 1e-12)
        ee = _ramp(hv, 0.02, 0.06) * v
        aa = _ramp(openf, 0.15, 0.45) * v
        oo = (1.0 - _ramp(openf, 0.12, 0.30)) * (1.0 - _ramp(hv, 0.006, 0.03)) * v
        return (rms, aa, ee, oo, ss)

    def now(self, t: float | None = None, span: float = 0.04, ahead: float = 0.0) -> dict:
        """ahead = read that far into what is still queued for the speaker (never past
        the newest block): real mouths move ~100 ms before the sound they make."""
        t = time.monotonic() if t is None else t
        if ahead > 0 and self._q:
            t = max(t, min(t + ahead, self._q[-1][0]))
        got = [f for (tp, f) in list(self._q) if t - span < tp <= t]
        if not got:
            return {"lv": 0.0, "aa": 0.0, "ee": 0.0, "oo": 0.0, "ss": 0.0}
        a = np.mean(np.array(got), axis=0)
        return {"lv": round(float(a[0]), 4), "aa": round(float(a[1]), 2), "ee": round(float(a[2]), 2),
                "oo": round(float(a[3]), 2), "ss": round(float(a[4]), 2)}


def _ramp(x: float, a: float, b: float) -> float:
    return 0.0 if x <= a else 1.0 if x >= b else (x - a) / (b - a)


if __name__ == "__main__":     # analyse a wav: python lipsync.py file.wav
    import sys
    import wave
    w = wave.open(sys.argv[1])
    sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if w.getnchannels() > 1:
        x = x.reshape(-1, w.getnchannels()).mean(1)
    ls = LipSync(sr)
    hop = sr // 100
    for i in range(0, len(x) - hop, hop):
        ls.push(x[i:i + hop], t=i / sr)
        if (i // hop) % 5 == 0:
            d = ls.now(t=i / sr + 1e-6, span=0.05)
            print(f"{i / sr:5.2f}s lv={d['lv']:.3f} aa={d['aa']:.2f} ee={d['ee']:.2f} oo={d['oo']:.2f} ss={d['ss']:.2f}")

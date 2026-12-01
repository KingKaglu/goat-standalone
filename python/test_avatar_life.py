"""Aeon's face behaviour (avatar_life): runs offline, no Qt, no frames."""
import random
import sys

import avatar_life as al

fails = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  - {info}" if info and not ok else ""))
    if not ok:
        fails.append(name)


def run(states, seconds=12.0, level=0.1, seed=1):
    life, out = al.Life(random.Random(seed)), []
    for st in states:
        for i in range(int(seconds * 60)):
            lv = level * (0.5 + 0.5 * ((i // 9) % 2)) if st == "speaking" and (i // 120) % 3 else 0.0
            life.step(1 / 60, lv, st, {"lv": lv, "aa": 0.5, "ee": 0.3, "oo": 0.2, "ss": 0.0} if lv else None)
            out.append((st, life.open, life.smile, life.brow, life.blink, life.gaze, life.tilt, life.nod,
                        life.round, life.wide))
    return out


def main():
    rows = run(["idle", "listening", "thinking", "speaking", "working", "idle", "asleep"])
    ok = all(0 <= r[1] <= 1 and 0 <= r[2] <= 1.3 and -1 <= r[3] <= 1 and 0 <= r[4] <= 1
             and abs(r[6]) < 8 and abs(r[7]) < 8 and r[8] + r[9] <= 0.851 for r in rows)
    check("all outputs stay in range", ok)
    by = lambda st, i: [r[i] for r in rows if r[0] == st]
    blinks = sum(1 for a, b in zip(by("idle", 4), by("idle", 4)[1:]) if a < 0.5 <= b)
    check("blinks happen at a human rate when idle", 4 <= blinks <= 16, blinks)
    check("thinking knits the brows", min(by("thinking", 3)) < -0.6)
    check("thinking looks up", min(g[1] for g in by("thinking", 5)) < -0.4)
    check("listening raises the brows a little", 0.2 < sorted(by("listening", 3))[len(by("listening", 3)) // 2] < 0.6)
    check("speaking opens the mouth", max(by("speaking", 1)) > 0.5)
    check("speaking smiles", sum(by("speaking", 2)) / len(by("speaking", 2)) > 0.12)
    check("asleep shuts the eyes", by("asleep", 4)[-1] > 0.97)
    check("idle mouth shut", max(by("idle", 1)) < 0.05)
    # no jumps: per-frame change of the slow channels stays small
    jump = max(max(abs(a[i] - b[i]) for i in (2, 3, 6)) for a, b in zip(rows, rows[1:]))
    check("expressions move smoothly (no pops)", jump < 0.12, round(jump, 3))
    nod = max(abs(a[7] - b[7]) for a, b in zip(rows, rows[1:]))
    check("nods move, never snap", nod < 0.6, round(nod, 3))
    def rate(st, secs=120.0):
        life, n, prev = al.Life(random.Random(7)), 0, 0.0
        for _ in range(int(secs * 60)):
            life.step(1 / 60, 0.0, st)
            n += prev < 0.5 <= life.blink
            prev = life.blink
        return n
    sp, wk = rate("speaking"), rate("working")
    check("blinks more while talking than while reading", sp > 1.5 * wk, (sp, wk))
    life = al.Life(random.Random(3))
    life.step(1 / 60, 0.0, "idle")
    life._gtx, life._gty, life._gaze_at = 0.8, 0.0, 1e9
    for _ in range(9):                      # 150 ms: a 24-degree saccade is ~100 ms
        life.step(1 / 60, 0.0, "idle")
    check("a big saccade lands in ~0.1 s", abs(life.gx - 0.8) < 0.01, round(life.gx, 3))
    import lipsync
    ls = lipsync.LipSync(16000)
    import numpy as np
    ls.push(np.zeros(160, np.float32), t=1.0)
    ls.push(np.full(160, 0.3, np.float32), t=1.07)
    check("lip-sync reads ahead of the sound", ls.now(t=1.0, ahead=0.13)["lv"] > 0.1
          and ls.now(t=1.0)["lv"] < 0.01)
    w = al.grid(2.5, range(7))
    check("grid weights sum to 1", abs(sum(x[1] for x in w) - 1) < 1e-9 and w[0][0] == 2)
    print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

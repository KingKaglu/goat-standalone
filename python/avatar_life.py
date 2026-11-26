"""What Aeon's face does between and during words — the behaviour behind the
photoreal avatar (his ask 2026-11-26: "a little animations and facial
expressions ... don't give me some animated that doesn't feel human").

Pure numbers, no Qt: the avatar window calls `Life.step()` every frame and
reads the fields to pick and blend its baked LivePortrait frames.

What makes it read as a person, not a loop:
  - springs, not linear fades: expressions ease in and settle like muscle
  - blinks with a real shape (fast close, slower open), random intervals,
    sometimes doubled, often on a gaze jump or a new phrase
  - eyes jump (saccades) and hold, with tiny drift; they look up and aside
    while thinking, down and across while working, at him while talking
  - speech has rhythm: a phrase start may bring a brow lift or a glance
    away, stressed syllables bring a small nod and a brow flick, the warmth
    of the smile changes phrase to phrase and lingers after she stops
  - listening: brows up a little, head tilted to one side, slow nods
  - idle: soft smiles, glances, a tilt now and then, breathing, slight sway

Outputs: open (0..1 jaw), round / wide (mouth shape), smile (0..1.3, >0.75
grows into a big smile), brow (-1 knitted .. 1 raised), blink (1 = shut),
gx / gy (gaze, y < 0 = up), tilt (deg), nod (px down), sway (px), breath (-1..1).
"""
from __future__ import annotations

import math
import random


def smooth(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def grid(m: float, levels) -> list:
    """Linear weights of m over sorted levels: [(level, weight), ...]."""
    levels = list(levels)
    m = min(max(m, levels[0]), levels[-1])
    for a, b in zip(levels, levels[1:]):
        if m <= b:
            f = (m - a) / (b - a)
            return [(a, 1.0 - f), (b, f)]
    return [(levels[-1], 1.0)]


class Spring:
    """Damped follower (w = speed, z = damping; z < 1 overshoots a little)."""
    __slots__ = ("x", "v", "w", "z")

    def __init__(self, x: float = 0.0, w: float = 6.0, z: float = 1.0):
        self.x, self.v, self.w, self.z = x, 0.0, w, z

    def __call__(self, target: float, dt: float) -> float:
        self.v += (self.w * self.w * (target - self.x) - 2 * self.z * self.w * self.v) * dt
        self.x += self.v * dt
        return self.x


def wander(t: float, seed: float) -> float:
    """Smooth, never-repeating drift in about -1..1."""
    return (0.5 * math.sin(t * 0.31 + seed) + 0.3 * math.sin(t * 0.73 + seed * 1.7)
            + 0.2 * math.sin(t * 1.37 + seed * 2.3))


# resting smile, brow per state
BASE = {"idle": (0.06, 0.0), "listening": (0.16, 0.3), "thinking": (0.0, -0.7),
        "working": (0.04, -0.35), "asleep": (0.1, 0.0)}
BLINK_MEAN = {"speaking": 2.6, "listening": 4.0, "thinking": 5.5, "working": 4.5}


class Life:
    def __init__(self, rng: random.Random | None = None):
        self.r = r = rng or random.Random()
        self.t = 0.0
        self.state = "idle"
        self.open = self.round = self.wide = 0.0
        self.smile = self.brow = self.blink = 0.0
        self.gx = self.gy = 0.0
        self.gaze = (0.0, 0.0)
        self.tilt = self.nod = self.sway = self.breath = 0.0
        self._smile = Spring(0.06, 3.2)
        self._brow = Spring(0.0, 9.0)
        self._tilt = Spring(0.0, 1.6)
        self._nod = Spring(0.0, 7.0, 0.45)
        self._round = Spring(0.0, 16.0)
        self._wide = Spring(0.0, 16.0)
        self._shut = Spring(0.0, 2.5)            # asleep: lids close slowly
        self._blink_t = None
        self._blink_at = r.uniform(1.0, 3.0)
        self._gtx = self._gty = 0.0
        self._gaze_at = 0.8
        self._moment = None                      # (kind, until, amount)
        self._moment_at = r.uniform(3.0, 7.0)
        self._kick = 0.0                         # brow emphasis, decays
        self._env = 0.0
        self._prev = 0.0
        self._quiet = 9.0                        # seconds since last voiced frame
        self._last_emph = -9.0
        self._side = r.choice((-1, 1))
        self._talk_smile = 0.3
        self._shape_to = (0.0, 0.0)
        self._seed = r.uniform(0, 100)

    # ---- events ---------------------------------------------------------
    def _enter(self, state: str):
        r, t, prev = self.r, self.t, self.state
        self.state = state
        self._gaze_at = t + r.uniform(0.05, 0.25)     # re-aim soon, not on the same frame
        if prev == "speaking":                        # the smile lingers after the words
            self._moment = ("smile", t + r.uniform(1.0, 2.0), max(0.3, self.smile))
        if state == "listening":                      # he starts talking: attend
            self._side = r.choice((-1, 1))
            self._kick = max(self._kick, 0.3)
            self._moment_at = t + r.uniform(0.8, 1.6)
        elif state == "thinking" and r.random() < 0.5:
            self._blink_at = t + 0.05
        elif state == "speaking":
            self._quiet = 9.0                         # first voiced frame = phrase start
        self._moment_at = min(self._moment_at, t + r.uniform(2.0, 5.0))

    def _phrase(self):
        """A new phrase starts: vary the warmth, maybe lift the brows or glance away."""
        r, t = self.r, self.t
        self._talk_smile = r.choices((0.15, 0.25, 0.35, 0.5, 0.7), (2, 3, 3, 2, 1))[0]
        if r.random() < 0.4:
            self._kick = max(self._kick, r.uniform(0.35, 0.6))
        if r.random() < 0.3:                          # look aside to find the words, then back
            self._gtx, self._gty = r.choice((-1, 1)) * r.uniform(0.4, 0.7), r.uniform(-0.45, -0.1)
            self._gaze_at = t + r.uniform(0.4, 0.9)
        if self._blink_t is None and r.random() < 0.35:
            self._blink_at = t + r.uniform(0.0, 0.15)

    def _emphasis(self):
        r = self.r
        self._last_emph = self.t
        if r.random() < 0.55:
            self._kick = max(self._kick, r.uniform(0.4, 0.8))
        self._nod.v += r.uniform(10, 20)
        if r.random() < 0.25:
            self._tilt.v += r.choice((-1, 1)) * r.uniform(2, 4)

    def _new_moment(self):
        r, t, st = self.r, self.t, self.state
        if st == "idle":
            kind = r.choices(("smile", "brow", "glance", "tilt"), (35, 12, 38, 15))[0]
            self._moment_at = t + r.uniform(5, 14)
        elif st == "listening":
            kind = r.choices(("nod", "smile", "brow"), (60, 25, 15))[0]
            self._moment_at = t + r.uniform(1.6, 3.4)
        elif st == "working":
            kind = r.choices(("frown", "glance", "nod"), (30, 50, 20))[0]
            self._moment_at = t + r.uniform(3, 8)
        else:
            self._moment_at = t + 3
            return
        if kind == "smile":
            self._moment = ("smile", t + r.uniform(1.8, 4.5), r.uniform(0.35, 0.6))
        elif kind == "brow":
            self._moment = ("brow", t + r.uniform(0.35, 0.7), r.uniform(0.35, 0.6))
        elif kind == "frown":
            self._moment = ("frown", t + r.uniform(1.0, 2.5), 0.3)
        elif kind == "nod":
            self._nod.v += r.uniform(16, 26)
        elif kind == "tilt":
            self._side = -self._side
        elif kind == "glance":
            self._gtx = r.choice((-1, 1)) * r.uniform(0.55, 0.9)
            self._gty = r.uniform(-0.35, 0.25) if st == "idle" else r.uniform(0.3, 0.6)
            self._gaze_at = t + r.uniform(1.0, 2.5)
            if r.random() < 0.35:
                self._blink_at = min(self._blink_at, t + 0.02)

    # ---- per frame ------------------------------------------------------
    def step(self, dt: float, level: float, state: str, lip: dict | None = None):
        dt = min(max(dt, 0.0), 0.05)
        self.t += dt
        t, r = self.t, self.r
        if state != self.state:
            self._enter(state)
        speaking = state == "speaking"

        # mouth: fast attack, softer release (syllables pop open, close softly)
        target = min(1.0, (max(0.0, level) * 9.0) ** 0.8) if speaking else 0.0
        if lip and speaking:
            target *= 1.0 - 0.5 * lip.get("ss", 0.0)
        k = 1 - math.exp(-dt * (45 if target > self.open else 17))
        self.open += (target - self.open) * k
        rise = target - self._prev
        self._prev = target
        if lip and speaking:
            ro, wi = 0.8 * lip.get("oo", 0.0), 0.55 * max(lip.get("ee", 0.0), 0.8 * lip.get("ss", 0.0))
        elif speaking:
            if rise > 0.12:
                self._shape_to = r.choice(((0.0, 0.0), (0.5, 0.0), (0.0, 0.5), (0.0, 0.0), (0.25, 0.0)))
            ro, wi = self._shape_to
        else:
            ro = wi = 0.0
        self.round = max(0.0, self._round(ro, dt))
        self.wide = max(0.0, self._wide(wi, dt))
        s = self.round + self.wide
        if s > 0.85:
            self.round, self.wide = self.round * 0.85 / s, self.wide * 0.85 / s

        # speech rhythm
        if speaking and target > 0.08:
            if self._quiet > 0.35:
                self._phrase()
            self._quiet = 0.0
        else:
            self._quiet += dt
        self._env += (target - self._env) * (1 - math.exp(-dt * 1.5))
        if (speaking and rise > 0.16 and target > self._env * 1.5 + 0.1
                and t - self._last_emph > 1.1):
            self._emphasis()

        # moments
        if t >= self._moment_at:
            self._new_moment()
        s_t, b_t = (self._talk_smile, 0.08) if speaking else BASE.get(state, (0.06, 0.0))
        m = self._moment
        if m and t < m[1]:
            if m[0] == "smile":
                s_t = max(s_t, m[2])
            elif m[0] == "brow":
                b_t += m[2]
            elif m[0] == "frown":
                b_t -= m[2]
        elif m:
            self._moment = None
        self._kick *= math.exp(-dt / 0.5)
        b_t += self._kick
        self.smile = max(0.0, self._smile(min(1.3, s_t), dt))
        self.brow = max(-1.0, min(1.0, self._brow(max(-1.0, min(1.0, b_t)), dt)))

        # gaze: jump, hold, drift
        if t >= self._gaze_at:
            ox, oy = self.gx, self.gy
            if state == "thinking":
                self._gtx = r.choice((-1, 1)) * r.uniform(0.5, 0.95)
                self._gty = r.uniform(-0.85, -0.45)
                self._gaze_at = t + r.uniform(0.9, 2.2)
            elif state == "working":                  # reading: across, then back
                self._gtx = -0.5 if self._gtx > 0.2 else self._gtx + r.uniform(0.2, 0.35)
                self._gty = r.uniform(0.35, 0.6)
                self._gaze_at = t + r.uniform(0.3, 0.8)
            elif state in ("speaking", "listening"):
                self._gtx = r.uniform(-0.18, 0.18)
                self._gty = r.uniform(-0.1, 0.12)
                self._gaze_at = t + r.uniform(0.7, 2.2)
            elif state == "asleep":
                self._gtx = self._gty = 0.0
                self._gaze_at = t + 5
            else:
                if r.random() < 0.4:
                    self._gtx, self._gty = r.uniform(-0.12, 0.12), r.uniform(-0.08, 0.08)
                else:
                    self._gtx, self._gty = r.uniform(-0.7, 0.7), r.uniform(-0.35, 0.3)
                self._gaze_at = t + r.uniform(1.2, 4.0)
            if (math.hypot(self._gtx - ox, self._gty - oy) > 0.5 and self._blink_t is None
                    and r.random() < 0.3):
                self._blink_at = t
        k = 1 - math.exp(-dt * 28)
        self.gx += (self._gtx - self.gx) * k
        self.gy += (self._gty - self.gy) * k
        gx = self.gx + 0.02 * math.sin(t * 7.1 + self._seed)
        gy = self.gy + 0.015 * math.sin(t * 5.3 + self._seed * 2)

        # blink: close 80 ms, hold 40 ms, open 180 ms
        if self._blink_t is None and t >= self._blink_at:
            self._blink_t = t
        v = 0.0
        if self._blink_t is not None:
            p = t - self._blink_t
            if p < 0.08:
                v = (p / 0.08) ** 2
            elif p < 0.12:
                v = 1.0
            elif p < 0.30:
                v = 1.0 - smooth(0.12, 0.30, p)
            else:
                self._blink_t = None
                if r.random() < 0.12:
                    self._blink_at = t + r.uniform(0.08, 0.2)     # double blink
                else:
                    mean = BLINK_MEAN.get(state, 3.6)
                    self._blink_at = t + min(9.0, 0.8 + r.expovariate(1 / (mean - 0.8)))
        shut = self._shut(1.0 if state == "asleep" else 0.0, dt)
        self.blink = max(v, min(1.0, max(0.0, shut)))
        self.gaze = (gx, gy)

        # head and body
        tilt_t = {"listening": 2.4, "thinking": -1.6, "working": 0.8, "asleep": 4.0}.get(state, 0.0)
        tilt_t = tilt_t * self._side + wander(t * 0.5, self._seed) * (1.5 if speaking else 1.1)
        self.tilt = self._tilt(tilt_t, dt)
        self.nod = self._nod(3.0 if state == "asleep" else 0.0, dt)
        self.sway = wander(t * 0.35, self._seed + 7) * 1.6
        self.breath = math.sin(t * 2 * math.pi / (6.0 if state == "asleep" else 4.3))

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

Tuned to measurements (research 2026-11-26, workspace/avatar-face/face-motion-research.md):
  - blinks ~17/min at rest, ~26/min talking, ~5/min reading; closing ~45% faster
    than opening, the opening a fast sweep then a slow last bit; some blinks
    incomplete; big gaze shifts carry a blink locked to their onset
  - saccades: minimum-jerk jump, 37 ms + 2.7 ms/deg; microsaccades in fixation;
    on a face the eyes scan his eyes and mouth (0.3-1.8 s fixations)
  - the head follows big gaze shifts, later and slower than the eyes; the
    upper lid drops with a downward look; brows lift with an upward look
  - genuine smiles rise over ~1 s and fade slower; the cheeks (Duchenne) lag
  - mouth reads lip-sync features ~70 ms ahead of the sound (lips lead voice)
  - breathing in speech: quick inhale in pauses, slow exhale over the phrase;
    listener nods often come doubled

Outputs: open (0..1 jaw), round / wide (mouth shape), smile (0..1.3, >0.75
grows into a big smile), brow (-1 knitted .. 1 raised), blink (1 = shut),
cheek (0..1.3, lagged smile for the smiling eyes), gx / gy (gaze, y < 0 = up), tilt (deg), nod (px down), sway (px), breath (-1..1).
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


# jaw (lip-sync): dB below the running peak where the mouth starts to open / is fully
# open for the level, max opening for ordinary speech, syllable pre-filter, jaw speed
JAW_DB_GATE, JAW_DB_FULL = -32.0, -5.0
JAW_MAX = 0.85
JAW_PRE_TAU = 0.035
JAW_W = 34.0

# resting smile, brow per state
BASE = {"idle": (0.06, 0.0), "listening": (0.16, 0.3), "thinking": (0.0, -0.7),
        "working": (0.04, -0.35), "asleep": (0.1, 0.0)}
BLINK_MEAN = {"speaking": 2.6, "listening": 3.6, "idle": 4.6, "thinking": 5.0, "working": 14.0}   # base gaps; gaze-shift blinks add the rest
GAZE_DEG = 30.0                                  # gaze 1.0 ~ 30 degrees off centre
FACE_PTS = ((-0.07, -0.03), (0.07, -0.03), (0.0, 0.09))   # his eyes and mouth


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
        self._round = Spring(0.0, 11.0)          # lip shape eases between vowels, no flicker
        self._wide = Spring(0.0, 11.0)
        self._shut = Spring(0.0, 2.5)            # asleep: lids close slowly
        self.cheek = 0.06
        self._cheek = Spring(0.06, 5.0)
        self._head_x, self._head_y = Spring(0.0, 4.0), Spring(0.0, 4.0)
        self._breath = Spring(0.0, 3.0)
        self._bphase = 0.0
        self._ex = self._ey = 0.0                # eye position (saccade output)
        self._sac = None                         # (start, duration, from x, from y)
        self._sac_to = (0.0, 0.0)
        self._micro, self._micro_at = (0.0, 0.0), 0.5
        self._blink_p = (0.075, 0.035, 0.10, 0.16, 1.0)
        self._nod_q: list = []                   # [(time, impulse)] follow-up nods
        self._blink_t = None
        self._blink_at = r.uniform(1.0, 3.0)
        self._gtx = self._gty = 0.0
        self._gaze_at = 0.8
        self._moment = None                      # (kind, until, amount)
        self._moment_at = r.uniform(3.0, 7.0)
        self._kick = 0.0                         # brow emphasis, decays
        self._env = 0.0
        self._prev = 0.0
        self._peak = 0.03      # running voice peak: auto-gain so every voice uses the full jaw range
        self._jaw_in = 0.0     # loudness pre-filtered to syllable rate (no 10 ms flicker)
        self._jaw = Spring(0.0, JAW_W, 1.0)      # the jaw has mass: critically damped, ~4-5 Hz max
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
        if r.random() < 0.45:                         # speakers look away to plan, then back
            self._gtx, self._gty = r.choice((-1, 1)) * r.uniform(0.4, 0.7), r.uniform(-0.45, -0.1)
            self._gaze_at = t + r.uniform(0.5, 1.4)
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
            if r.random() < 0.45:                     # backchannel nods often come doubled
                self._nod_q.append((t + r.uniform(0.32, 0.45), r.uniform(9, 15)))
        elif kind == "tilt":
            self._side = -self._side
        elif kind == "glance":
            self._gtx = r.choice((-1, 1)) * r.uniform(0.55, 0.9)
            self._gty = r.uniform(-0.35, 0.25) if st == "idle" else r.uniform(0.3, 0.6)
            self._gaze_at = t + r.uniform(1.0, 2.5)
            if st != "working" and r.random() < 0.35:
                self._blink_at = min(self._blink_at, t + 0.02)

    # ---- per frame ------------------------------------------------------
    def step(self, dt: float, level: float, state: str, lip: dict | None = None):
        dt = min(max(dt, 0.0), 0.05)
        self.t += dt
        t, r = self.t, self.r
        if state != self.state:
            self._enter(state)
        speaking = state == "speaking"

        # mouth (rebuilt 2026-11-26, his ask: "lips move super fast, don't match the words"):
        # the jaw follows SYLLABLES, not every 10 ms wiggle of the voice. Loudness is read
        # in dB against a running peak (vowels hold the mouth open instead of chattering),
        # pre-filtered to syllable rate, then moved by a critically damped spring with the
        # mass of a jaw. Only real gaps (pauses, stops) close it. lip["lv"] is read ~130 ms
        # ahead (audio_io analyses the queued voice), which the filter lag turns into the
        # natural ~40 ms lead of lips over sound.
        if lip and speaking and "lv" in lip:
            level = lip["lv"]
        if speaking:
            lv = max(0.0, level)
            self._peak = max(lv, self._peak * math.exp(-dt / 3.0), 0.012)
            db = 20.0 * math.log10(max(lv, 1e-6) / self._peak)       # 0 = loudest lately
            target = JAW_MAX * smooth(JAW_DB_GATE, JAW_DB_FULL, db) ** 1.15
        else:
            target = 0.0
        if lip and speaking:                          # jaw follows F1 ("aa"), teeth near on "s"
            target *= (1.0 - 0.35 * lip.get("ss", 0.0)) * (0.85 + 0.25 * lip.get("aa", 0.0))
        self._jaw_in += (target - self._jaw_in) * (1 - math.exp(-dt / JAW_PRE_TAU))
        self._jaw.w = JAW_W * (1.35 if self._jaw_in < self._jaw.x - 0.25 else 1.0)  # gaps close a bit quicker
        n = max(1, int(dt / 0.008) + 1)                # sub-steps keep the spring stable on slow frames
        for _ in range(n):
            self._jaw(self._jaw_in, dt / n)
        self.open = min(1.0, max(0.0, self._jaw.x))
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
        if state != "thinking":                       # frontalis lifts with an upward look
            b_t += 0.25 * smooth(0.35, 0.9, -self._ey)
        self._smile.w = 3.4 if s_t > self._smile.x else 2.3   # genuine: ~1 s rise, slower fade
        self.smile = max(0.0, self._smile(min(1.3, s_t), dt))
        self.cheek = max(0.0, self._cheek(self.smile, dt))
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
            elif state == "speaking" and r.random() < 0.15:   # brief look away mid-phrase
                self._gtx = r.choice((-1, 1)) * r.uniform(0.3, 0.6)
                self._gty = r.uniform(-0.3, 0.25)
                self._gaze_at = t + r.uniform(0.4, 1.0)
            elif state in ("speaking", "listening"):  # scan his eyes and mouth
                px, py = r.choices(FACE_PTS, (4, 4, 3 if state == "listening" else 2))[0]
                self._gtx, self._gty = px + r.uniform(-0.02, 0.02), py + r.uniform(-0.02, 0.02)
                self._gaze_at = t + (r.uniform(0.35, 1.4) if state == "listening" else r.uniform(0.5, 1.8))
            elif state == "asleep":
                self._gtx = self._gty = 0.0
                self._gaze_at = t + 5
            else:
                if r.random() < 0.4:
                    self._gtx, self._gty = r.uniform(-0.12, 0.12), r.uniform(-0.08, 0.08)
                else:
                    self._gtx, self._gty = r.uniform(-0.7, 0.7), r.uniform(-0.35, 0.3)
                self._gaze_at = t + r.uniform(1.2, 4.0)
        to = (self._gtx, self._gty)
        if to != self._sac_to:                        # new target: a saccade, sized by amplitude
            amp = math.hypot(to[0] - self._ex, to[1] - self._ey)
            self._sac = (t, 0.037 + 0.0027 * amp * GAZE_DEG, self._ex, self._ey)
            self._sac_to = to
            pb = min(0.6, max(0.0, (amp - 0.3) * 0.9)) * (0.02 if state == "working" else 1.0)
            if self._blink_t is None and r.random() < pb:   # reading sweeps rarely blink
                self._blink_at = t                    # big gaze shifts carry a blink
        if self._sac:
            t0, dur, fx, fy = self._sac
            u = min(1.0, (t - t0) / dur)
            e = u * u * u * (10 - 15 * u + 6 * u * u)  # minimum jerk
            self._ex, self._ey = fx + (to[0] - fx) * e, fy + (to[1] - fy) * e
            if u >= 1.0:
                self._sac = None
        if t >= self._micro_at:                       # microsaccades while fixating
            self._micro = (r.gauss(0, 0.012), r.gauss(0, 0.01))
            self._micro_at = t + r.uniform(0.4, 1.3)
        self.gx, self.gy = self._ex, self._ey
        gx = self._ex + self._micro[0] + 0.006 * math.sin(t * 7.1 + self._seed)
        gy = self._ey + self._micro[1] + 0.005 * math.sin(t * 5.3 + self._seed * 2)

        # blink: close ~75 ms, shut ~35 ms, fast open to 85 % in ~100 ms, slow last bit
        if self._blink_t is None and t >= self._blink_at:
            self._blink_t = t
            sc = r.uniform(0.85, 1.2) * (1.6 if state == "idle" and r.random() < 0.06 else 1.0)
            a = r.uniform(0.7, 0.85) if r.random() < 0.15 else 1.0     # incomplete blink
            self._blink_p = (0.075 * sc, r.uniform(0.02, 0.05) * sc, 0.10 * sc, 0.16 * sc, a)
        v = 0.0
        if self._blink_t is not None:
            p = t - self._blink_t
            c, h, e, tl, a = self._blink_p
            if p < c:
                v = a * (p / c) ** 2
            elif p < c + h:
                v = a
            elif p < c + h + e:
                v = a * (1.0 - 0.85 * smooth(0.0, e, p - c - h))
            elif p < c + h + e + tl:
                v = a * 0.15 * (1.0 - smooth(0.0, tl, p - c - h - e))
            else:
                self._blink_t = None
                if r.random() < 0.12:
                    self._blink_at = t + r.uniform(0.08, 0.2)     # double blink
                else:
                    mean = BLINK_MEAN.get(state, 3.6)
                    self._blink_at = t + min(20.0, 0.8 + r.expovariate(1 / (mean - 0.8)))
        shut = self._shut(1.0 if state == "asleep" else 0.0, dt)
        lid = 0.15 * smooth(0.15, 0.7, self._ey)     # upper lid follows a downward look
        self.blink = max(v, lid, min(1.0, max(0.0, shut)))
        self.gaze = (gx, gy)

        # head and body
        tilt_t = {"listening": 2.4, "thinking": -1.6, "working": 0.8, "asleep": 4.0}.get(state, 0.0)
        tilt_t = tilt_t * self._side + wander(t * 0.5, self._seed) * (1.5 if speaking else 1.1)
        self.tilt = self._tilt(tilt_t, dt)
        while self._nod_q and t >= self._nod_q[0][0]:
            self._nod.v += self._nod_q.pop(0)[1]
        hx = self._head_x(0.35 * self._gtx, dt)      # head follows big looks, after the eyes
        hy = self._head_y(0.3 * self._gty, dt)
        self.nod = self._nod(3.0 if state == "asleep" else 0.0, dt) + 3.0 * hy
        self.sway = wander(t * 0.35, self._seed + 7) * 1.6 + 6.0 * hx
        if speaking:                                  # inhale in pauses, exhale over the phrase
            bt = 1.0 if self._quiet > 0.15 else -1.0
            self._breath.w = 5.0 if bt > self._breath.x else 0.6
        else:
            per = (6.0 if state == "asleep" else 4.3) * (1 + 0.12 * wander(t * 0.2, self._seed + 3))
            self._bphase += dt * 2 * math.pi / per
            bt, self._breath.w = math.sin(self._bphase), 3.0
        self.breath = max(-1.0, min(1.0, self._breath(bt, dt)))

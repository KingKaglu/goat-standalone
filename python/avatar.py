"""Aeon's talking face — a small floating avatar that lip-syncs to its voice.

His ask (2026-11-25): "the one that talks, moves his face and stuff". A
neural lip-sync model (Wav2Lip, SadTalker) can't run in real time on this
laptop, so the face is drawn live with QPainter in Aeon's cyan arc-reactor
look and driven by the speaker level the audio engine already measures
(`audio.out_level`): the mouth opens and changes shape with the voice, the
eyes blink, drift and look around, and the whole face reacts to the state
(idle, listening, thinking, working, speaking).

  GOAT_AVATAR=off          don't show it at all
  workspace/avatar.off     file present = hidden (Aeon can toggle it live)
  drag = move, double-click = open the main window, right-click = hide

Run alone for a demo: `.venv/bin/python python/avatar.py`.
"""
from __future__ import annotations

import json
import math
import os
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)

import avatar_life
from PySide6.QtWidgets import QWidget

_HERE = os.path.dirname(os.path.abspath(__file__))
POS_FILE = os.path.join(_HERE, ".avatar-pos.json")
OFF_FLAG = os.path.join(os.path.dirname(_HERE), "workspace", "avatar.off")

_FACES = os.path.join(os.path.dirname(_HERE), "workspace", "avatar-face")
# bust/cut = head+shoulders, backdrop cut out (his 2026-11-26 avatar); frames = old round face
FACE_DIR = os.environ.get("GOAT_AVATAR_FACE") or next(
    (d for d in (os.path.join(_FACES, "bust", "cut"), os.path.join(_FACES, "frames"))
     if os.path.exists(os.path.join(d, "manifest.json"))), os.path.join(_FACES, "frames"))
# photo = baked photoreal face (workspace/avatar-face/bake.py, LivePortrait) | sphere | face
STYLE = os.environ.get("GOAT_AVATAR_STYLE", "photo").lower()
if STYLE == "photo" and not os.path.exists(os.path.join(FACE_DIR, "manifest.json")):
    STYLE = "sphere"
CYAN = QColor(80, 235, 225)
CORE = QColor(220, 255, 252)
DEEP = QColor(6, 22, 34)


def enabled() -> bool:
    return os.environ.get("GOAT_AVATAR", "on").lower() != "off"


def hidden_by_flag() -> bool:
    return os.path.exists(OFF_FLAG)


class AvatarWindow(QWidget):
    """Frameless, translucent, always-on-top face."""

    activated = Signal()

    W, H = 320, 260          # landscape: the bust is wider than tall (his 2026-11-26 ask)
    _centred = False

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint
                         | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(self.W, self.H)
        self.setToolTip("Aeon — drag to move, double-click to open, right-click to hide")
        self._init_anim(self.W - 20)
        self._load_pos()

    def _init_anim(self, d: int):
        self._d = d
        self.state = "idle"
        self._level = 0.0          # raw speaker level fed from the UI tick
        self._open = 0.0           # mouth opening 0..1 (envelope)
        self._wide = 0.5           # mouth shape: 0 = round "o", 1 = wide "ee"
        self._wide_to = 0.5
        self._prev = 0.0
        self._t0 = time.monotonic()
        self._blink_at = self._t0 + random.uniform(2, 5)
        self._blink = 0.0
        self._gaze = QPointF(0, 0)
        self._gaze_to = QPointF(0, 0)
        self._gaze_at = self._t0 + 1.5
        self._glow = 0.4
        self._life = avatar_life.Life()
        self._lip = None
        self._last_t = self._t0
        self._drag = None
        self._frames = self._load_frames(d) if STYLE == "photo" else {}
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(16)

    # ---- feed -----------------------------------------------------------
    def feed(self, level: float, state: str, lip=None):
        """level = audio.out_level while speaking (≈0..0.3), else 0;
        lip = lipsync features of the block being heard now (aa/ee/oo/ss)."""
        self._level = max(0.0, float(level or 0.0))
        self.state = state or "idle"
        self._lip = lip

    # ---- animation ------------------------------------------------------
    def _step(self):
        """One frame of life (avatar_life.Life): mouth from the voice, blinks,
        saccades, expressions, head and breathing."""
        now = time.monotonic()
        dt, self._last_t = now - self._last_t, now
        L = self._life
        L.step(dt, self._level, self.state, self._lip)
        self._open = L.open
        self._wide = max(0.0, min(1.0, 0.5 + 0.6 * (L.wide - L.round)))
        self._blink = L.blink
        self._gaze = QPointF(*L.gaze)
        glow_to = {"speaking": 0.75 + 0.25 * self._open, "listening": 0.8,
                   "thinking": 0.7, "working": 0.65}.get(self.state, 0.45)
        self._glow += (glow_to - self._glow) * 0.08
        self.update()

    # ---- drawing --------------------------------------------------------
    def _load_frames(self, d: int) -> dict:
        out = {}
        try:
            with open(os.path.join(FACE_DIR, "manifest.json")) as fh:
                man = json.load(fh)
        except (OSError, ValueError):
            man = {}
        self._bust = man.get("shape") == "bust"
        self._split = None
        if self._bust and man.get("expr") and man.get("bands"):
            try:
                self._split = self._load_split(man["bands"])
            except Exception as e:  # noqa: BLE001 — fall back to whole frames
                print(f"[avatar] expressions off: {e}", flush=True)
        if self._split:        # the split bank is all the bust needs
            self._mouths = 7
            return {"e0_m0": self._split[0]["e0_m0"]}
        for f in os.listdir(FACE_DIR):
            if f.endswith((".jpg", ".png")):
                pm = QPixmap(os.path.join(FACE_DIR, f))
                if pm.isNull():
                    continue
                if self._bust:       # whole bust, aspect kept, fits the widget
                    out[f[:-4]] = pm.scaled(max(120, self.width() - 24), max(120, self.height() - 24),
                                            Qt.KeepAspectRatio, Qt.SmoothTransformation)
                else:
                    out[f[:-4]] = pm.scaled(d, d, Qt.KeepAspectRatioByExpanding,
                                            Qt.SmoothTransformation)
        self._mouths = sum(1 for k in out if k.startswith("e0_m"))
        return out

    def _paint_photo(self):
        """Photoreal face (his ask 2026-11-26): frames baked offline with
        LivePortrait — mouth open levels x eye states + gazes — picked live
        from the voice level, neighbouring mouth levels cross-faded."""
        fr = self._frames
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = time.monotonic() - self._t0
        d = self._d
        bob = math.sin(t * 1.1) * 1.5
        g = self._glow
        if getattr(self, "_bust", False):
            return self._paint_bust(p, fr, bob, g)
        top = (self.height() - d) / 2 if self._centred else 10
        rect = QRectF((self.width() - d) / 2, top + bob, d, d)
        halo = QRadialGradient(rect.center(), d * 0.62)
        halo.setColorAt(0.78, QColor(80, 235, 225, int(150 * g)))
        halo.setColorAt(1.0, QColor(80, 235, 225, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(rect.adjusted(-10, -10, 10, 10))
        clip = QPainterPath()
        clip.addEllipse(rect)
        p.setClipPath(clip)
        eye = 2 if self._blink > 0.6 else 1 if self._blink > 0.2 else 0
        m = max(0.0, min(1.0, self._open)) * (self._mouths - 1)
        lo = int(m)
        hi = min(lo + 1, self._mouths - 1)
        base = fr.get(f"e{eye}_m{lo}") or fr.get("e0_m0")
        p.drawPixmap(rect.topLeft(), base)
        if hi != lo and m - lo > 0.05:
            p.setOpacity(m - lo)
            p.drawPixmap(rect.topLeft(), fr.get(f"e{eye}_m{hi}", base))
            p.setOpacity(1.0)
        elif lo == 0 and eye == 0:       # mouth shut, eyes open: let her look around
            gx, gy = self._gaze.x(), self._gaze.y()
            key = "g_right" if gx > 0 else "g_left"
            if abs(gy) > abs(gx) and gy < 0:
                key, amt = "g_up", min(1.0, -gy) * 0.6
            else:
                amt = min(1.0, abs(gx))
            if key in fr and amt > 0.05:
                p.setOpacity(amt)
                p.drawPixmap(rect.topLeft(), fr[key])
                p.setOpacity(1.0)
        p.setClipping(False)
        ring = QColor(CYAN)
        ring.setAlpha(int(120 + 120 * g))
        p.setPen(QPen(ring, 2.0 + 2.0 * g))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(rect)
        p.end()

    LOWER = ("e0_m", "e0_o", "s_m", "S_m", "w_m")
    UPPER = ("e0_m0", "e1_m0", "e2_m0", "b", "g")

    def _load_split(self, bands: dict) -> tuple:
        """Expression bank (bake.py --expr, bands.py): every frame cut in two
        along a soft band under the eyes, premultiplied, so one upper (eyes,
        brows) and one lower (mouth, smile) blend independently and exactly
        (CompositionMode_Plus, weights summing to 1 on each side)."""
        import numpy as np
        size = (max(120, self.width() - 24), max(120, self.height() - 24))
        lower, upper = {}, {}
        mask = None
        for f in sorted(os.listdir(FACE_DIR)):
            if not f.endswith(".png"):
                continue
            name = f[:-4]
            is_lo = name.startswith(self.LOWER)
            is_up = name in self.UPPER or name.startswith(("b", "g"))
            if not (is_lo or is_up):
                continue
            img = QImage(os.path.join(FACE_DIR, f))
            if img.isNull():
                continue
            img = img.scaled(*size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            w, h, bpl = img.width(), img.height(), img.bytesPerLine()
            a = np.frombuffer(img.constBits(), np.uint8, count=h * bpl).reshape(h, bpl)
            a = a[:, :w * 4].reshape(h, w, 4).astype(np.float32)
            if mask is None:
                y = (np.arange(h, dtype=np.float32) + 0.5) / h
                t = np.clip((y - bands["upper_full"]) / (bands["upper_zero"] - bands["upper_full"]), 0, 1)
                mask = (1 - t * t * (3 - 2 * t))[:, None, None]
            for keep, bank in ((is_lo, lower), (is_up, upper)):
                if not keep:
                    continue
                m = (1 - mask) if bank is lower else mask
                px = np.ascontiguousarray(np.rint(a * m).astype(np.uint8))
                q = QImage(px.data, w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()
                bank[name] = QPixmap.fromImage(q)
        if "e0_m0" not in lower or "e0_m0" not in upper:
            raise ValueError("no e0_m0 in the expression bank")
        return lower, upper

    def _split_layers(self):
        """[(pixmap, weight)] from the Life state: lower = mouth level x
        neutral/smile/big smile x round/wide shape, upper = brows x smiling
        eyes x blink x gaze."""
        lo_b, up_b = self._split
        L = self._life
        g = avatar_life.grid
        acc: dict = {}

        def add(bank, name, w):
            if w > 0.002:
                pm = bank.get(name)
                if pm is not None:
                    acc[id(pm)] = (pm, acc.get(id(pm), (pm, 0.0))[1] + w)

        m = max(0.0, min(1.0, L.open)) * 6
        s = max(0.0, L.smile)
        big = avatar_life.smooth(0.75, 1.25, s) if "S_m0" in lo_b else 0.0
        sm = min(1.0, s) if "s_m0" in lo_b else 0.0
        wn, ws = (1 - big) * (1 - sm), (1 - big) * sm
        ro, wi = L.round, L.wide
        for lv, w in g(m, range(7)):
            add(lo_b, f"e0_m{lv}", wn * (1 - ro - wi) * w)
            add(lo_b, f"s_m{lv}", ws * w)
        for lv, w in g(min(m, 4.0), (0, 2, 4)):
            add(lo_b, "e0_m0" if lv == 0 else f"e0_o{lv}", wn * ro * w)
            add(lo_b, "e0_m0" if lv == 0 else f"w_m{lv}", wn * wi * w)
            add(lo_b, f"S_m{lv}", big * w)
        hp = min(1.0, getattr(L, "cheek", s) * 1.15) if "bh_e0" in up_b else 0.0   # cheeks lag the mouth
        u, f = max(0.0, L.brow), max(0.0, -L.brow)
        if "bu_e0" not in up_b:
            u = f = 0.0
        gx, gy = L.gaze
        wx = min(1.0, abs(gx))
        wy = min(1.0, abs(gy)) * (0.6 if gy < 0 else 0.7)
        if wx + wy > 1:
            wx, wy = wx / (wx + wy), wy / (wx + wy)
        dx, dy = ("right" if gx > 0 else "left"), ("up" if gy < 0 else "down")
        for tag, tw in (("n", (1 - hp) * (1 - u - f)), ("u", (1 - hp) * u),
                        ("f", (1 - hp) * f), ("h", hp)):
            if tw < 0.002:
                continue
            for ei, ew in g(max(0.0, min(1.0, L.blink)) * 2, (0, 1, 2)):
                name = f"e{ei}_m0" if tag == "n" else f"b{tag}_e{ei}"
                if ei == 0:
                    gp = "g_" if tag == "n" else f"g{tag}_"
                    add(up_b, name, tw * ew * (1 - wx - wy))
                    add(up_b, gp + dx, tw * ew * wx)
                    add(up_b, gp + dy, tw * ew * wy)
                else:
                    add(up_b, name, tw * ew)
        return list(acc.values())

    def _compose(self):
        """Blend the split layers into one premultiplied image."""
        layers = self._split_layers()
        first = layers[0][0]
        buf = QImage(first.width(), first.height(), QImage.Format_ARGB32_Premultiplied)
        buf.fill(0)
        q = QPainter(buf)
        q.setCompositionMode(QPainter.CompositionMode_Plus)
        for pm, w in layers:
            q.setOpacity(min(1.0, w))
            q.drawPixmap(0, 0, pm)
        q.setOpacity(1.0)            # fill any alpha the weighted blend lost with the neutral face,
        q.setCompositionMode(QPainter.CompositionMode_DestinationOver)   # so nothing shows through her
        lo_b, up_b = self._split
        q.drawPixmap(0, 0, lo_b["e0_m0"])
        q.drawPixmap(0, 0, up_b["e0_m0"])
        if os.environ.get("GOAT_AVATAR_LIGHT") == "on":   # off by his ask: no added light on her
            self._light(q, buf.width(), buf.height())
        q.end()
        return buf

    def _light(self, q, w, h):
        """Light rig on the cut-out face (SourceAtop keeps the alpha): soft warm
        key from upper left, gentle falloff to the lower right, and a cyan rim
        from the aura behind her that brightens while she speaks."""
        L = self._life
        talk = min(1.0, max(0.0, L.open))
        q.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        key = QLinearGradient(QPointF(w * 0.15, h * 0.05), QPointF(w * 0.85, h * 0.95))
        key.setColorAt(0.0, QColor(255, 236, 214, 34))
        key.setColorAt(0.45, QColor(255, 236, 214, 0))
        key.setColorAt(0.75, QColor(10, 20, 30, 0))
        key.setColorAt(1.0, QColor(10, 20, 30, 70))
        q.fillRect(0, 0, w, h, QBrush(key))
        a = int(26 + 34 * talk)
        for x0, x1 in ((0.0, 0.22), (1.0, 0.78)):        # rim on both edges
            rim = QLinearGradient(QPointF(w * x0, 0), QPointF(w * x1, 0))
            rim.setColorAt(0.0, QColor(90, 240, 230, a))
            rim.setColorAt(1.0, QColor(90, 240, 230, 0))
            q.fillRect(0, 0, w, h, QBrush(rim))
        q.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def _pick(self, fr):
        """Frames to draw: [(pixmap, opacity)] from blink, mouth level and gaze."""
        eye = 2 if self._blink > 0.6 else 1 if self._blink > 0.2 else 0
        m = max(0.0, min(1.0, self._open)) * (self._mouths - 1)
        lo = int(m)
        hi = min(lo + 1, self._mouths - 1)
        base = fr.get(f"e{eye}_m{lo}") or fr.get("e0_m0")
        out = [(base, 1.0)]
        if hi != lo and m - lo > 0.05:
            out.append((fr.get(f"e{eye}_m{hi}", base), m - lo))
        elif lo == 0 and eye == 0:
            gx, gy = self._gaze.x(), self._gaze.y()
            key = "g_right" if gx > 0 else "g_left"
            if abs(gy) > abs(gx) and gy < 0:
                key, amt = "g_up", min(1.0, -gy) * 0.6
            else:
                amt = min(1.0, abs(gx))
            if key in fr and amt > 0.05:
                out.append((fr[key], amt))
        return out

    def _paint_bust(self, p, fr, bob, g):
        """Head and shoulders, backdrop cut out, standing in the room: no
        circle, a soft cyan aura behind her that swells with the voice."""
        split = getattr(self, "_split", None)
        base = split[0]["e0_m0"] if split else fr.get("e0_m0")
        if base is None:
            p.end()
            return
        w, h = base.width(), base.height()
        if split:
            bob = 0.0
        x = (self.width() - w) / 2
        y = (self.height() - h) / 2 + bob if self._centred else 10 + bob
        if not split:            # living bust: no aura (it clipped into a teal box), just her
          aura = QRadialGradient(QPointF(x + w / 2, y + h * 0.36), w * 0.75)
          aura.setColorAt(0.0, QColor(80, 235, 225, int(40 + 70 * g)))
          aura.setColorAt(1.0, QColor(80, 235, 225, 0))
          p.setPen(Qt.NoPen)
          p.setBrush(QBrush(aura))
          p.drawEllipse(QPointF(x + w / 2, y + h * 0.36), w * 0.75, w * 0.75)
        if split:            # living face: head tilt/nod, sway, breathing (avatar_life)
            L, k = self._life, w / 300.0
            p.translate(x + w / 2 + L.sway * k, y + h + (L.nod + L.breath * 0.6) * k)
            p.rotate(L.tilt * 0.8)
            p.scale(1.0, 1.0 + 0.0025 * L.breath)
            p.drawImage(QPointF(-w / 2, -h), self._compose())
            p.end()
            return
        for pm, op in self._pick(fr):
            p.setOpacity(op)
            p.drawPixmap(QPointF(x, y), pm)
        p.setOpacity(1.0)
        p.end()

    def paintEvent(self, _e):
        if STYLE == "photo" and self._frames:
            return self._paint_photo()
        if STYLE == "sphere":
            return self._paint_sphere()
        self._paint_face()

    def _paint_sphere(self):
        """Realistic energy sphere (his ask 2026-11-25: "a sphere instead"):
        3D shading, specular highlight, rotating plasma meridians inside,
        a core that swells and a surface that ripples with the voice."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self._t0
        o, g = self._open, self._glow
        cx, cy = self.W / 2, self.H / 2 + math.sin(t * 1.1) * 2.0
        R = 72 + 6 * o
        spin = t * (1.6 if self.state in ("thinking", "working") else 0.6) + o * 0.8

        # outer halo
        halo = QRadialGradient(QPointF(cx, cy), R * 1.7)
        halo.setColorAt(0.0, QColor(60, 220, 230, int(120 * g)))
        halo.setColorAt(0.55, QColor(20, 140, 170, int(45 * g)))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(cx, cy), R * 1.7, R * 1.7)

        # surface: radius ripples with the voice
        amp = 1.2 + 5 * o
        body = QPainterPath()
        n = 120
        for i in range(n + 1):
            th = 2 * math.pi * i / n
            r = R + amp * (0.5 * math.sin(3 * th + t * 5) + 0.3 * math.sin(5 * th - t * 7)
                           + 0.2 * math.sin(8 * th + t * 11)) * (1 if o > 0.02 else 0.25)
            pt = QPointF(cx + r * math.cos(th), cy + r * math.sin(th))
            body.moveTo(pt) if i == 0 else body.lineTo(pt)
        body.closeSubpath()

        # 3D shading: lit from upper-left, deep at the far edge
        shade = QRadialGradient(QPointF(cx - R * 0.35, cy - R * 0.4), R * 1.5)
        shade.setColorAt(0.0, QColor(110, 240, 240, 255))
        shade.setColorAt(0.25, QColor(30, 160, 185, 250))
        shade.setColorAt(0.65, QColor(8, 60, 90, 250))
        shade.setColorAt(1.0, QColor(2, 14, 26, 255))
        p.setBrush(QBrush(shade))
        p.drawPath(body)

        p.save()
        p.setClipPath(body)
        # plasma meridians and latitude rings, rotating in 3D
        for k in range(7):
            ph = spin + k * math.pi / 7
            w = abs(math.cos(ph)) * R
            c = QColor(140, 255, 250, int((40 + 90 * g) * (0.4 + 0.6 * abs(math.sin(ph)))))
            p.setPen(QPen(c, 1.0))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), w, R)
        tilt = 0.35 + 0.1 * math.sin(t * 0.7)
        for k in range(-3, 4):
            yy = cy + k * R / 4
            rr = math.sqrt(max(0.0, R * R - (k * R / 4) ** 2))
            c = QColor(120, 240, 245, int(30 + 50 * g))
            p.setPen(QPen(c, 0.8))
            p.drawEllipse(QPointF(cx, yy), rr, rr * tilt)
        # inner core: swells with every syllable
        cr = R * (0.28 + 0.32 * o + 0.04 * math.sin(t * 3))
        core = QRadialGradient(QPointF(cx, cy), cr * 1.8)
        core.setColorAt(0.0, QColor(255, 255, 255, 255))
        core.setColorAt(0.25, QColor(200, 255, 250, int(200 + 55 * o)))
        core.setColorAt(0.6, QColor(60, 220, 230, int(110 * g + 80 * o)))
        core.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(cx, cy), cr * 1.8, cr * 1.8)
        # far-side shadow for depth
        dark = QRadialGradient(QPointF(cx + R * 0.45, cy + R * 0.55), R * 1.1)
        dark.setColorAt(0.0, QColor(0, 0, 0, 0))
        dark.setColorAt(0.6, QColor(0, 0, 0, 0))
        dark.setColorAt(1.0, QColor(0, 5, 12, 150))
        p.setBrush(QBrush(dark))
        p.drawEllipse(QPointF(cx, cy), R * 1.3, R * 1.3)
        p.restore()

        # fresnel rim + specular highlight (glass)
        rim = QColor(150, 255, 250, int(120 + 120 * g))
        p.setPen(QPen(rim, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(body)
        spec = QRadialGradient(QPointF(cx - R * 0.38, cy - R * 0.45), R * 0.38)
        spec.setColorAt(0.0, QColor(255, 255, 255, 190))
        spec.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(spec))
        p.drawEllipse(QPointF(cx - R * 0.38, cy - R * 0.45), R * 0.38, R * 0.26)

        # orbiting particles
        for k in range(5):
            a = spin * 1.3 + k * 2 * math.pi / 5
            px, py = cx + math.cos(a) * R * 1.25, cy + math.sin(a) * R * 0.35
            if math.sin(a) < 0 and abs(px - cx) < R:
                continue           # behind the sphere
            pc = QColor(200, 255, 250, int(120 + 120 * g))
            p.setBrush(pc)
            p.drawEllipse(QPointF(px, py), 2.2, 2.2)
        p.end()

    def _paint_face(self):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self._t0
        cx, cy = self.W / 2, self.H / 2 + 4
        bob = math.sin(t * 1.3) * 2.0 + (self._open * 2.5 if self.state == "speaking" else 0)
        cy += bob
        g = self._glow
        rx, ry = 78, 100

        # halo
        halo = QRadialGradient(QPointF(cx, cy), 125)
        halo.setColorAt(0.0, QColor(40, 200, 200, int(70 * g)))
        halo.setColorAt(0.7, QColor(20, 120, 140, int(30 * g)))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(cx, cy), 125, 125)

        # head: dark glass oval with a glowing rim
        head = QRadialGradient(QPointF(cx, cy - 20), 120)
        head.setColorAt(0.0, QColor(14, 52, 66, 235))
        head.setColorAt(1.0, QColor(DEEP.red(), DEEP.green(), DEEP.blue(), 240))
        p.setBrush(QBrush(head))
        rim = QColor(CYAN)
        rim.setAlpha(int(140 + 115 * g))
        p.setPen(QPen(rim, 2.2))
        p.drawEllipse(QPointF(cx, cy), rx, ry)

        # circuit filaments + forehead core (the arc-reactor nod)
        line = QColor(CYAN)
        line.setAlpha(int(55 + 60 * g))
        p.setPen(QPen(line, 1.1))
        for s in (-1, 1):
            path = QPainterPath(QPointF(cx + s * 12, cy - 72))
            path.lineTo(cx + s * 30, cy - 60)
            path.lineTo(cx + s * 30, cy - 46)
            path.lineTo(cx + s * 52, cy - 34)
            p.drawPath(path)
            path = QPainterPath(QPointF(cx + s * 58, cy + 8))
            path.lineTo(cx + s * 46, cy + 26)
            path.lineTo(cx + s * 46, cy + 50)
            p.drawPath(path)
        pulse = 0.5 + 0.5 * math.sin(t * (6 if self.state != "idle" else 2))
        core = QRadialGradient(QPointF(cx, cy - 74), 10)
        core.setColorAt(0, QColor(255, 255, 255, int(150 + 100 * g * pulse)))
        core.setColorAt(1, QColor(80, 235, 225, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(cx, cy - 74), 10, 10)

        # eyes
        ey = cy - 18
        open_eye = 1.0 - self._blink
        if self.state == "listening":
            open_eye *= 1.1
        for s in (-1, 1):
            ex = cx + s * 30
            h = 11 * open_eye
            eye = QPainterPath()
            eye.moveTo(ex - 18, ey)
            eye.quadTo(ex, ey - 2 * h, ex + 18, ey)
            eye.quadTo(ex, ey + 2 * h * 0.8, ex - 18, ey)
            glowc = QColor(CYAN)
            glowc.setAlpha(int(90 + 120 * g))
            p.setPen(QPen(glowc, 1.6))
            p.setBrush(QColor(10, 40, 50, 220))
            p.drawPath(eye)
            if open_eye > 0.25:
                px = ex + self._gaze.x() * 7
                py = ey + self._gaze.y() * 4
                iris = QRadialGradient(QPointF(px, py), 7)
                iris.setColorAt(0.0, CORE)
                iris.setColorAt(0.45, CYAN)
                iris.setColorAt(1.0, QColor(20, 120, 140, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(iris))
                r = 7 * min(1.0, open_eye)
                p.drawEllipse(QPointF(px, py), r, r)
            # brow: lifts when listening / speaking loudly
            lift = 3 if self.state == "listening" else self._open * 3
            if self.state in ("thinking", "working"):
                lift = 2 + s * 2
            bc = QColor(CYAN)
            bc.setAlpha(int(80 + 80 * g))
            p.setPen(QPen(bc, 2.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            brow = QPainterPath(QPointF(ex - 16, ey - 19 - lift))
            brow.quadTo(ex, ey - 26 - lift, ex + 16, ey - 19 - lift)
            p.drawPath(brow)

        # nose hint
        nc = QColor(CYAN)
        nc.setAlpha(int(50 + 40 * g))
        p.setPen(QPen(nc, 1.2))
        p.drawLine(QPointF(cx, cy - 4), QPointF(cx - 4, cy + 16))
        p.drawLine(QPointF(cx - 4, cy + 16), QPointF(cx + 3, cy + 17))

        # mouth
        my = cy + 44
        o = self._open
        half_w = 14 + 10 * self._wide * (0.6 + 0.4 * o) + (4 if o < 0.05 else 0)
        gap = 1.0 + 15 * o * (1.15 - 0.45 * self._wide)
        smile = 3 if self.state in ("idle", "listening") else 1
        top = QPainterPath(QPointF(cx - half_w, my))
        top.cubicTo(cx - half_w * 0.5, my - gap * 0.7 - 1,
                    cx + half_w * 0.5, my - gap * 0.7 - 1, cx + half_w, my)
        bottom = QPainterPath(QPointF(cx + half_w, my))
        bottom.cubicTo(cx + half_w * 0.5, my + gap + smile,
                       cx - half_w * 0.5, my + gap + smile, cx - half_w, my)
        mouth = QPainterPath(top)
        mouth.connectPath(bottom)
        mouth.closeSubpath()
        inner = QRadialGradient(QPointF(cx, my + gap * 0.2), half_w)
        inner.setColorAt(0, QColor(150, 255, 245, int(60 + 160 * o)))
        inner.setColorAt(1, QColor(10, 50, 60, 230))
        lip = QColor(CYAN)
        lip.setAlpha(int(150 + 100 * g))
        p.setPen(QPen(lip, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(inner))
        p.drawPath(mouth)

        # voice ring under the chin while speaking
        if self.state == "speaking" and o > 0.02:
            vr = QColor(CYAN)
            vr.setAlpha(int(200 * o))
            p.setPen(QPen(vr, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(cx - 40 - 10 * o, cy + 70, 80 + 20 * o, 20), 200 * 16, 140 * 16)
        p.end()

    # ---- window behaviour ----------------------------------------------
    def _load_pos(self):
        try:
            with open(POS_FILE) as f:
                x, y = json.load(f)
            self.move(int(x), int(y))
        except Exception:
            pass

    def _save_pos(self):
        try:
            with open(POS_FILE, "w") as f:
                json.dump([self.x(), self.y()], f)
        except Exception:
            pass

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self.windowHandle()
            if wh is not None and wh.startSystemMove():   # Wayland-safe drag
                return
            self._drag = e.globalPosition().toPoint() - self.pos()
        elif e.button() == Qt.RightButton:
            try:                      # remembered; delete the flag to bring it back
                open(OFF_FLAG, "w").close()
            except OSError:
                pass
            self.hide()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _e):
        self._drag = None
        self._save_pos()

    def moveEvent(self, e):
        super().moveEvent(e)
        self._save_pos()

    def showEvent(self, e):
        super().showEvent(e)
        if self.isWindow():          # the floating face follows him across workspaces
            QTimer.singleShot(200, self._sticky)

    def _sticky(self):
        """xcb/GNOME: Qt.Tool windows live on one workspace only; pin to all (2026-11-27)."""
        import shutil
        import subprocess
        from PySide6.QtGui import QGuiApplication
        if (self.isVisible() and QGuiApplication.platformName() == "xcb"
                and shutil.which("xdotool")):
            try:
                subprocess.Popen(["xdotool", "set_desktop_for_window", str(int(self.winId())), "-1"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:  # noqa: BLE001 — cosmetic
                pass

    def mouseDoubleClickEvent(self, _e):
        self.activated.emit()


class HomeFace(AvatarWindow):
    """The photo face in the middle of the home page, where the orb was (his
    ask 2026-11-26: "her in the middle of the sphere, hide the sphere, don't
    delete it"). Child of ui_qt's Presence, which skips its own painting while
    `.face` is set, so the orb code stays and comes back with STYLE=sphere."""

    _centred = True

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._init_anim(200)

    def feed(self, level: float, state: str, bright: float = 0.0, lip=None):
        super().feed(level, state, lip)

    def resizeEvent(self, e):
        # reloading the frame bank takes ~0.4 s: once, after the resize settles
        if not hasattr(self, "_reload"):
            self._reload = QTimer(self)
            self._reload.setSingleShot(True)
            self._reload.timeout.connect(self._refit)
        self._reload.start(150)
        super().resizeEvent(e)

    def _refit(self):
        d = max(120, min(self.width(), self.height()) - 24)
        if d != self._d or getattr(self, "_bust", False):
            self._d = d
            self._frames = self._load_frames(d)

    def mousePressEvent(self, e):    # the floating window's drag/hide don't apply
        e.ignore()

    mouseMoveEvent = mouseReleaseEvent = mouseDoubleClickEvent = mousePressEvent
    moveEvent = QWidget.moveEvent


def home_wanted() -> bool:
    return enabled() and STYLE == "photo"


if __name__ == "__main__":   # demo: fake speech so the lip-sync can be seen
    import sys
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    w = AvatarWindow()
    w.show()
    start = time.monotonic()

    def fake():
        t = time.monotonic() - start
        cycle = t % 12
        if cycle < 6:
            env = max(0.0, math.sin(t * 11) * math.sin(t * 2.3)) * 0.12 + random.uniform(0, 0.02)
            w.feed(env, "speaking")
        elif cycle < 8:
            w.feed(0, "listening")
        elif cycle < 10:
            w.feed(0, "thinking")
        else:
            w.feed(0, "idle")
    tm = QTimer()
    tm.timeout.connect(fake)
    tm.start(33)
    if "--shot" in sys.argv:          # render one frame to a PNG and quit
        def shot():
            w.grab().save(sys.argv[sys.argv.index("--shot") + 1])
            app.quit()
        QTimer.singleShot(1500, shot)
    sys.exit(app.exec())

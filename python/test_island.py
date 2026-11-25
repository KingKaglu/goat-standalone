"""Tests for the island, the v11 collapsed form (Island in ui_qt.py).

Covers: collapse leaves the island (not the dot) at the top centre of the
screen; it grows from rest into the live caption, words lit up to the one
being said; a note from Aeon drops out of it; Claude's job shows as one
line and ends as "done"; hover shows the quick row and typing in it reaches
the engine; a click opens the window again; the mask follows the capsule.

UI_CONFIG is redirected to a temp file before any window exists, so the
tests never touch his live ui-config.json.

Run: py -3.13 test_island.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

import ui_qt

_TMP_CFG = os.path.join(tempfile.gettempdir(), "goat-island-test-config.json")
with open(_TMP_CFG, "w", encoding="utf-8") as _fh:
    json.dump({"theme": "aeon", "design": ui_qt.DESIGN_VERSION, "scale": 1.0,
               "ontop": False}, _fh)
ui_qt.UI_CONFIG = _TMP_CFG

from PySide6.QtWidgets import QApplication  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


class FakeGoat:
    busy = False
    mic_muted = False
    _asleep = False


app = QApplication.instance() or QApplication(sys.argv[:1])
win = ui_qt.GoatWindow()
win.goat = FakeGoat()
sent = []
win.on_submit = sent.append
win.resize(1200, 800)
win.show()
app.processEvents()

isl = win.bubble
check("default collapsed form is the island", isinstance(isl, ui_qt.Island))
isl.enterEvent = lambda _e: None        # offscreen fakes a hover on show


def settle(n: int = 60, level: float = 0.0, state: str = "idle"):
    for _ in range(n):
        isl.set_level(level)
        isl.set_state(state)
        isl._frame()
        app.processEvents()


# ---- collapse / place ----
win.collapse()
app.processEvents()
isl._hover = False
check("collapse hides the window", not win.isVisible())
check("collapse shows the island", isl.isVisible())
area = (win.screen() or QApplication.primaryScreen()).availableGeometry()
cx = isl.x() + isl.width() // 2
check("island centred on the screen", abs(cx - area.center().x()) <= 2,
      f"{cx} vs {area.center().x()}")
check("island at the top", 0 <= isl.y() - area.top() <= 12, str(isl.y() - area.top()))

settle()
check("rests as a pill", isl._form() == "rest")
rest_w, rest_h = isl._cw, isl._ch

settle(state="listening", level=0.6)
check("listening widens it", isl._form() == "listening" and isl._cw > rest_w)

# ---- the live caption ----
isl.show_caption("Fixed. The bubble was pinned", "to an old Android SDK.")
settle(state="speaking", level=0.5)
check("speaking widens the island", isl._form() == "caption" and isl._cw > rest_w)
check("the caption is one line: the island keeps its height",
      abs(isl._ch - rest_h) < 1, f"{isl._ch:.0f} vs {rest_h:.0f}")
check("the island stays narrow", isl._cw <= 520 * isl._k + 1, f"{isl._cw:.0f}")
row, total, focus = isl._caption_row()
words = {w: k for _x, w, k in row}
check("the word being said is lit", words.get("pinned") == "now", str(words))
check("words already said stay lit", words.get("Fixed.") == "said")
check("words ahead wait dim", words.get("Android") == "ahead")
# a long line runs through like a ticker: the word being said stays in view
isl.show_caption("one two three four five six seven eight nine ten eleven twelve "
                 "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
                 "twentyone twentytwo twentythree", "twentyfour twentyfive twentysix")
settle(120, state="speaking", level=0.5)
row, total, focus = isl._caption_row()
lead, tick_w = isl._caption_area()
check("long speech scrolls", isl._off > 0, f"{isl._off:.0f}")
check("the word being said stays in view", 0 < focus - isl._off <= tick_w + 1,
      f"{focus - isl._off:.0f} of {tick_w:.0f}")
check("a caption marks unread", isl._unread)

# the window's reveal path feeds the island while collapsed
win._reply_label = win._add_line("", "replyNow")
win.update_spoken("Hello there", "and welcome back.")
check("update_spoken reaches the island", isl._spoken == "Hello there"
      and isl._ahead == "and welcome back.")
check("no side card in island mode", not win.pop.isVisible())

# caption holds, then goes back to rest
isl._ahead = ""
isl._cap_until = time.monotonic() - 1
settle()
check("caption ends after its hold", isl._form() == "rest")

# ---- a note from Aeon ----
win.proactive("Home disk is down to 14 GB free.", "Aeon noticed", "accent")
settle()
check("a note drops out of the island", isl._form() == "caption"
      and isl._head("caption")[0] == "Aeon noticed")
words = [k for _x, _w, k in isl._caption_row()[0]]
check("a note is all lit", set(words) == {"said"}, str(set(words)))
isl._cap_until = 0.0

# ---- his words, live ----
win.post_event("hearing", "why won't the")
app.processEvents()
settle()
check("his words show on the island as he talks", isl._form() == "hearing"
      and isl._head("hearing")[0] == "you")
row = isl._caption_row()[0]
check("his newest word is lit", row[-1][1:] == ("the", "you"), str(row[-1]))
win.post_event("hearing", "why won't the phone bubble build")
app.processEvents()
check("the line grows word by word", isl._heard.endswith("bubble build"))
check("the window shows the live line too", win._hear_label is not None
      and "bubble" in win._hear_label.text())
win.post_event("hearing", "")
app.processEvents()
check("a cough clears it", isl._heard == "" and win._hear_label is None)
win.post_event("hearing", "what time")
app.processEvents()
win.post_event("you", "what time is it")
app.processEvents()
check("his real line replaces the live one", win._hear_label is None
      and isl._heard.lower() == "what time is it" and isl._heard_final, isl._heard)
isl.show_caption("It's three.")
check("the reply's caption takes over from his line", isl._heard == "" and not isl._heard_final)
isl._cap_until = 0.0

# ---- Claude's job ----
win.post_event("work_start", "opus 5.5|fix the bubble build")
app.processEvents()
win.post_event("work_tool", "Read — build.log")
app.processEvents()
settle()
check("a job shows on the island", isl._form() == "working")
check("its step reads plainly", isl._step == "Read build.log", isl._step)
win.post_event("work_done", "")
app.processEvents()
check("a job ends as done", isl._step == "done" and not isl._job_t0)
isl._done_until = 0.0
settle()
check("then back to rest", isl._form() == "rest")

# ---- hover: the quick row ----
isl._hover = True
settle()
check("hover opens the quick row", isl._form() == "hover" and isl.box.isVisible())
isl.box.setText("what time is it")
isl._send()
check("typing reaches the engine", sent == ["what time is it"], str(sent))
check("the box empties after sending", isl.box.text() == "")
isl._hover = False
settle()
check("leaving folds the row away", not isl.box.isVisible())

# ---- the window is the capsule (no mask: his 125% scale broke it) ----
check("no window mask", isl.mask().isEmpty())
check("window hugs the capsule", abs(isl.width() - isl._cw) <= 6
      and abs(isl.height() - isl._ch) <= 6, f"{isl.width()}x{isl.height()} vs "
      f"{isl._cw:.0f}x{isl._ch:.0f}")
cx = isl.x() + isl.width() // 2
check("still centred after resizing", abs(cx - area.center().x()) <= 2)

# ---- click opens ----
isl.clicked.emit()
app.processEvents()
check("a click opens the window", win.isVisible() and not isl.isVisible())

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED:", ", ".join(FAIL))
sys.exit(1 if FAIL else 0)

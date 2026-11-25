"""live_talk.py offline: the resampler joins pieces without clicks, and one
Live session routes audio, transcript and tool calls to the right turn —
including a turn he cut off, whose leftovers must never leak into the next.

A fake websocket stands in for Google. `--live` also runs one real turn on
his key (free tier). Run: py -3.13 test_live_talk.py [--live]
"""
from __future__ import annotations

import asyncio
import base64
import json
import sys
import types
from collections import deque

import numpy as np

import dsp
import live_talk
import tts_edge  # noqa: F401 — Aeon has it loaded; a cold import would stall the loop

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"[PASS] {name}")
    else:
        FAIL += 1
        print(f"[FAIL] {name} {detail}")


# ---- 1. resampler -----------------------------------------------------------
t = np.arange(24000 * 2) / 24000.0
x = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
whole = dsp.resample_poly(x, 2, 3)
rs = live_talk.Resampler()
rng = np.random.default_rng(3)
out, i = [], 0
while i < len(x):
    n = int(rng.integers(1, 2400))
    out.append(rs.feed(x[i:i + n]))
    i += n
out.append(rs.flush())
y = np.concatenate(out)
lag = 32                                        # its CTX*2/3 delay (2 ms)
check("24 kHz -> 16 kHz in random pieces keeps the length",
      abs(len(y) - lag - len(whole)) <= 2, (len(y), len(whole)))
mid = slice(200, len(whole) - 200)
err = float(np.max(np.abs(y[lag:][mid][:len(whole[mid])] - whole[mid][:len(y) - lag])))
check("...and is the same signal, no clicks at the joins", err < 1e-3, err)


# ---- 2. one session, several turns ------------------------------------------
def audio_msg(n=2400):
    pcm = (np.zeros(n) * 32767).astype("<i2").tobytes()
    return {"serverContent": {"modelTurn": {"parts": [
        {"inlineData": {"mimeType": "audio/pcm;rate=24000",
                        "data": base64.b64encode(pcm).decode()}}]}}}


def text_msg(s):
    return {"serverContent": {"outputTranscription": {"text": s}}}


# Google's real order, traced 2026-10-25: the sound ends with
# generationComplete; turnComplete trails it by 2-4 s; a function call's
# turn closes and THEN a spoken follow-up comes as a generation of its own;
# a turn sent while one is open gets "interrupted" + turnComplete for the
# old one before its own answer starts.
GEN = {"serverContent": {"generationComplete": True}}
END = {"serverContent": {"turnComplete": True}}
CUT = {"serverContent": {"interrupted": True}}


class FakeWS:
    """Plays a script per clientContent turn it receives."""

    def __init__(self, scripts):
        self.scripts = deque(scripts)
        self.sent = []
        self.close_code = None
        self.q: asyncio.Queue = asyncio.Queue()

    async def send(self, raw):
        m = json.loads(raw)
        self.sent.append(m)
        cc = m.get("clientContent")
        if cc and cc.get("turnComplete") and self.scripts:
            for item in self.scripts.popleft():
                await self.q.put(item)

    async def close(self):
        self.close_code = 1000
        await self.q.put(None)

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.q.get()
        if item is None:
            raise StopAsyncIteration
        if isinstance(item, (int, float)):
            await asyncio.sleep(item)
            return json.dumps({})
        return json.dumps(item)


async def main():
    talker = types.SimpleNamespace(key="k", history=deque(maxlen=24),
                                   _system="sys", _refresh_system=lambda: None)
    lt = live_talk.LiveTalk(talker)
    ws = FakeWS([
        [text_msg("Sir, "), audio_msg(), text_msg("it's four."), audio_msg(), GEN, 0.6, END],
        [{"toolCall": {"functionCalls": [{"id": "c1", "name": "do_now",
                                           "args": {"command": "open notepad"}}]}}, GEN, END,
         0.3, text_msg("Sir, opening Notepad."), audio_msg(), GEN, 0.6, END],
        # a long answer he cuts off: its tail is still on the wire
        [text_msg("Once upon"), audio_msg(), 0.4, text_msg(" a time"), audio_msg()],
        # ...and his next turn: Google closes the old one first
        [CUT, END, text_msg("Nine."), audio_msg(), GEN, 0.6, END],
    ])

    async def fake_connect():
        lt.ws = ws
        lt._voice = lt._wanted_voice()   # as _setup would
        lt._reader = asyncio.create_task(lt._read(ws))
    lt._connect = fake_connect

    got = {"text": [], "audio": [], "calls": []}
    on_t = lambda s: got["text"].append(s)
    on_a = lambda a: got["audio"].append(len(a))
    on_c = lambda n, a: got["calls"].append((n, a))

    import time as _t
    t_a = _t.monotonic()
    res = await lt.reply([{"text": "The user: two plus two"}], on_t, on_c, on_a)
    check("the turn ends when the sound does, not 2-4 s later at turnComplete",
          _t.monotonic() - t_a < 0.4, _t.monotonic() - t_a)
    check("a text turn comes back as transcript + 16 kHz audio",
          res["ok"] and "".join(got["text"]) == "Sir, it's four." and sum(got["audio"]) >= 3000,
          (res, got))
    check("first sound is timed", res["ttft"] is not None)

    got = {"text": [], "audio": [], "calls": []}
    res = await lt.reply([{"text": "The user: open notepad"}], on_t, on_c, on_a)
    tr = [m for m in ws.sent if "toolResponse" in m]
    check("a tool call reaches Aeon's hands", got["calls"] == [("do_now", {"command": "open notepad"})],
          got["calls"])
    check("...and the spoken follow-up after it belongs to the same turn",
          "".join(got["text"]) == "Sir, opening Notepad." and got["audio"], got)
    check("...and is answered at once, SILENT",
          tr and tr[-1]["toolResponse"]["functionResponses"][0]["response"]["scheduling"] == "SILENT",
          tr[-1:])

    got = {"text": [], "audio": [], "calls": []}
    task = asyncio.create_task(lt.reply([{"text": "The user: tell me a story"}], on_t, on_c, on_a))
    await asyncio.sleep(0.1)
    task.cancel()                      # his words cut it off
    try:
        await task
    except asyncio.CancelledError:
        pass
    story = list(got["text"])
    check("a turn cut before Google answered marks the socket for a clean redial",
          getattr(lt, "_recycle", False))
    # The scripted socket below can't be redialled; what follows checks the
    # in-socket path, which still covers a turn cut AFTER it started.
    lt._recycle = False
    got = {"text": [], "audio": [], "calls": []}
    res = await lt.reply([{"text": "The user: three times three"}], on_t, on_c, on_a)
    check("the cut-off story never leaks into the next answer",
          "".join(got["text"]) == "Nine." and " a time" not in story, (story, got["text"]))
    check("...and the old turn's 'interrupted' doesn't end the new one (no silence)",
          res["ok"] and got["audio"], (res, got))

    # a session that dies before answering: the turn fails, the app falls back
    lt2 = live_talk.LiveTalk(talker)
    async def no_connect():
        raise OSError("no network")
    lt2._connect = no_connect
    res = await lt2.reply([{"text": "The user: hi"}], on_t, on_c, on_a)
    check("no connection -> ok False (the REST voice takes the turn)", not res["ok"], res)
    await lt2.reply([{"text": "The user: hi"}], on_t, on_c, on_a)
    check("two failures in a row rest Live for a while", not lt2.usable())

    # 2026-10-26 08:22: the first turn after ~37 min idle went into a dead
    # session ("no answer in 6s"). Idle or told goAway -> redialled when he
    # starts talking, before his turn.
    lt3 = live_talk.LiveTalk(talker)
    dials = []
    socks = []

    async def counting_connect():
        w = FakeWS([[text_msg("Hi."), audio_msg(), GEN, 0.1, END]] * 3)
        socks.append(w)
        dials.append(1)
        lt3.ws = w
        lt3._voice = lt3._wanted_voice()
        lt3._goaway = False
        lt3._rx_t = _t.monotonic()
        lt3._reader = asyncio.create_task(lt3._read(w))
    lt3._connect = counting_connect
    await lt3.warm()
    await lt3.warm()
    check("a fresh session is not redialled", len(dials) == 1, len(dials))
    lt3._rx_t -= live_talk.STALE_S + 1
    await lt3.warm()
    check("silent past STALE_S: redialled as he starts talking",
          len(dials) == 2 and socks[0].close_code is not None, len(dials))
    await socks[1].q.put({"goAway": {"timeLeft": "10s"}})
    await asyncio.sleep(0.05)
    await lt3.warm()
    check("Google's goAway: the next turn gets a fresh session", len(dials) == 3, len(dials))
    got = {"text": [], "audio": [], "calls": []}
    res = await lt3.reply([{"text": "The user: hi"}], on_t, on_c, on_a)
    check("...which answers", res["ok"] and "".join(got["text"]) == "Hi.", (res, got))

    # 2026-11-05: gemini-3.8-live refused any thinkingConfig at setup, so
    # every connect failed and Live never answered. Refused once -> the
    # session opens without it, and stays without it.
    lt4 = live_talk.LiveTalk(talker)
    lt4.model = "fake-live-no-think"
    setups, tries = [], []

    async def picky_once():
        s = lt4._setup()["setup"]
        setups.append(s)
        tries.append(1)
        if "thinkingConfig" in s["generationConfig"]:
            raise RuntimeError("received 1007 (invalid frame payload data) "
                               "Thinking budget is not supported for this model.")
        w = FakeWS([[text_msg("Sir, Canberra."), audio_msg(), GEN, 0.1, END]])
        lt4.ws, lt4._voice = w, lt4._wanted_voice()
        lt4._reader = asyncio.create_task(lt4._read(w))
    lt4._connect_once = picky_once
    got = {"text": [], "audio": [], "calls": []}
    res = await lt4.reply([{"text": "The user: capital of Australia"}], on_t, on_c, on_a)
    check("a model that refuses thinkingConfig still answers the same turn",
          res["ok"] and "".join(got["text"]) == "Sir, Canberra." and len(tries) == 2,
          (res, got, len(tries)))
    check("...and later sessions open without it",
          "fake-live-no-think" in live_talk._NO_THINK
          and "thinkingConfig" not in lt4._setup()["setup"]["generationConfig"])
    lt_ok = live_talk.LiveTalk(talker)
    lt_ok.model = "fake-live-takes-think"
    check("a model that takes it keeps thinkingBudget 0",
          lt_ok._setup()["setup"]["generationConfig"]
          .get("thinkingConfig") == {"thinkingBudget": live_talk.THINK_BUDGET})
    check("gemini-3.8-live (refuses it since 2026-11-05) opens without it at once",
          "gemini-3.8-live" in live_talk._NO_THINK)
    check("other connect errors are not retried as a thinking refusal",
          not live_talk._think_refused("received 1008 quota exceeded"))

    # No silent turns: nothing from Google within FIRST_S -> ok False fast,
    # so the app's REST voice (then Claude) answers instead.
    check("Live gives a silent turn at most ~4 s", live_talk.FIRST_S <= 4.0, live_talk.FIRST_S)
    lt5 = live_talk.LiveTalk(talker)
    mute = FakeWS([[]])

    async def mute_connect():
        lt5.ws, lt5._voice = mute, lt5._wanted_voice()
        lt5._reader = asyncio.create_task(lt5._read(mute))
    lt5._connect = mute_connect
    keep, live_talk.FIRST_S = live_talk.FIRST_S, 0.3
    t_m = _t.monotonic()
    res = await lt5.reply([{"text": "The user: how far is the moon"}], on_t, on_c, on_a)
    live_talk.FIRST_S = keep
    check("Live silent -> the turn fails at FIRST_S, not later",
          not res["ok"] and _t.monotonic() - t_m < 1.0, res)

    # A turn that only reached for a hand and never spoke reports sound=None
    # (the app then lets the next brain answer instead of staying quiet).
    lt6 = live_talk.LiveTalk(talker)
    lt6.tool_runner = None
    callonly = FakeWS([[{"toolCall": {"functionCalls": [
        {"id": "c9", "name": "web_search", "args": {"query": "EUR GEL"}}]}}, GEN, END]])

    async def call_connect():
        lt6.ws, lt6._voice = callonly, lt6._wanted_voice()
        lt6._reader = asyncio.create_task(lt6._read(callonly))
    lt6._connect = call_connect
    keep_tail, live_talk.TOOL_TAIL_S = live_talk.TOOL_TAIL_S, 0.2
    got = {"text": [], "audio": [], "calls": []}
    res = await lt6.reply([{"text": "The user: 434 euros in lari"}], on_t, on_c, on_a)
    live_talk.TOOL_TAIL_S = keep_tail
    check("a call-only turn says it made no sound",
          res["ok"] and res.get("sound") is None and res.get("called"), res)

    if "--live" in sys.argv:
        import talk_brain
        real = live_talk.LiveTalk(talk_brain.GeminiTalk())
        got = {"text": [], "audio": [], "calls": []}
        res = await real.reply([{"text": talk_brain.clock_note() + "\n\nUser: what's two plus two?"}],
                               on_t, on_c, on_a)
        check("REAL Live turn on his key answers fast",
              res["ok"] and res["ttft"] is not None and res["ttft"] < 3.0 and sum(got["audio"]) > 8000,
              (res, "".join(got["text"])))
        print(f"[info] real: ttft {res['ttft']}, said {''.join(got['text'])!r}")

    print(f"\n{PASS} passed, {FAIL} failed")
    raise SystemExit(1 if FAIL else 0)


asyncio.run(main())

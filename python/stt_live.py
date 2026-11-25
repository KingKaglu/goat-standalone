"""Georgian ear on Gemini Live's own transcription (2026-10-25).

His Georgian by voice failed all day: Aeon was in English mode, so it went
through the English-pinned Whisper; Gladia (the old Georgian ear) takes 5-9
s; ElevenLabs is out of credits. Gemini Live transcribes the audio it is
given ("inputAudioTranscription"), and on his own Georgian recording that
transcript was right where Gladia's was not ("გამარჯობა, მეგობარო. ეს ჩემი
ახალი ხმაა." vs "ეს ჩემია ხალიხმა"). Free on his key.

transcribe(audio) -> text | None. Blocking: run it in a thread. One short
session per utterance: the audio goes in between activityStart/End (Aeon's
own VAD already cut it), the transcript comes back, the session closes —
nothing it might say is ever played.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import threading
import time

import numpy as np

import talk_brain

MODEL = os.environ.get("GOAT_STT_LIVE_MODEL", "gemini-3.8-live")
URL = ("wss://generativelanguage.googleapis.com/ws/"
       "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
TIMEOUT_S = 8.0
QUIET_S = 0.6        # no new transcript words this long after the end: done
CHUNK = 3200         # 200 ms of 16 kHz PCM per message


WARM_S = 60.0        # a dialled session older than this isn't trusted

_loop = None
_loop_lock = threading.Lock()
_warm: list = []     # [(monotonic time, ws)] — one session dialled ahead

# Free-tier Live quota (2026-10-26 02:5x): with a new session for every
# sentence, Google refused most of them ("1011 ... exceeded your current
# quota") and his Georgian fell to Gladia's garbage. So a clean session is
# kept for the next sentences (REUSE_N, while fresh), and a refusal rests
# the ear (doubling, 1 -> 30 min) instead of costing every turn another
# doomed 0.6-0.8 s dial. GOAT_STT_LIVE_REUSE=1 = a session per sentence.
REUSE_N = int(os.environ.get("GOAT_STT_LIVE_REUSE", "30"))
REUSE_S = 240.0      # a session idle longer than this is closed, not reused
_REST_MIN, _REST_MAX = 60.0, 1800.0
_rest = {"until": 0.0, "next": _REST_MIN}
_reuse: list = []    # [[ws, uses, last used, clean]] — the session kept between turns


def resting() -> float:
    """Seconds left of the quota rest (0 = the ear may be asked)."""
    return max(0.0, _rest["until"] - time.monotonic())


def _note_quota(err: str) -> None:
    if "quota" not in err.lower():
        return
    _rest["until"] = time.monotonic() + _rest["next"]
    print(f"[stt-live-ka] Live quota refused — resting {_rest['next'] / 60:.0f} min "
          "(Gladia hears Georgian meanwhile)", flush=True)
    _rest["next"] = min(_REST_MAX, _rest["next"] * 2)


def _bg_loop():
    """One asyncio loop of our own (the sessions live on it)."""
    global _loop
    with _loop_lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True,
                             name="stt-live").start()
    return _loop


# 2026-11-05 gemini-3.8-live began refusing ANY thinkingConfig at setup
# ("1007 Thinking budget is not supported"); live_talk learned it then, this
# ear didn't, so every Live Georgian turn failed and fell to the 3 s REST ear
# (2026-11-08). Refused once = never sent again this run.
_think_ok = [MODEL != "gemini-3.8-live"]   # known refuser: don't pay the doomed first dial


async def _dial(key: str):
    try:
        return await _dial_once(key, _think_ok[0])
    except Exception as e:  # noqa: BLE001
        err = str(e).lower()
        if _think_ok[0] and "thinking" in err and "not supported" in err:
            _think_ok[0] = False
            print(f"[stt-live-ka] {MODEL} refuses thinkingConfig — dialling without it",
                  flush=True)
            return await _dial_once(key, False)
        raise


async def _dial_once(key: str, think: bool):
    import websockets
    ws = await websockets.connect(f"{URL}?key={key}", max_size=8 * 1024 * 1024,
                                  open_timeout=5)
    gen = {"responseModalities": ["AUDIO"]}
    if think:
        gen["thinkingConfig"] = {"thinkingBudget": 0}
    await ws.send(json.dumps({"setup": {
        "model": f"models/{MODEL}",
        "generationConfig": gen,
        "systemInstruction": {"parts": [{"text": "Listen only. Reply with one word: ok."}]},
        # His two languages named: without it short Georgian came back as
        # Hindi, Spanish or Latin letters ("Romelisatia"); with it "რომელი
        # საათია?" (2026-10-26, his Georgian-mode clips).
        "inputAudioTranscription": {"languageCodes": ["ka-GE", "en-US"]},
        "realtimeInputConfig": {"automaticActivityDetection": {"disabled": True}},
    }}))
    first = json.loads(await asyncio.wait_for(ws.recv(), 5))
    if "setupComplete" not in first:
        await ws.close()
        raise RuntimeError(f"setup refused: {str(first)[:120]}")
    return ws


async def _prime(key: str):
    now = time.monotonic()
    while _warm and now - _warm[0][0] > WARM_S:
        _, old = _warm.pop(0)
        try:
            await old.close()
        except Exception:  # noqa: BLE001
            pass
    if _warm:
        return
    try:
        _warm.append((time.monotonic(), await _dial(key)))
    except Exception:  # noqa: BLE001 — the turn dials its own
        pass


def prime():
    """He just started talking: dial a session now, so a Georgian turn
    doesn't pay the ~1 s of connecting. Non-blocking; unused ones expire."""
    key = talk_brain.api_key()
    if key:
        asyncio.run_coroutine_threadsafe(_prime(key), _bg_loop())


async def _close(ws):
    try:
        await ws.close()
    except Exception:  # noqa: BLE001
        pass


async def _take(key: str):
    """(session, times used): the kept one while it's fresh, else a dialled
    one ahead of time, else a new one."""
    now = time.monotonic()
    while _reuse:
        ws, uses, last, clean = _reuse.pop()
        if (uses < REUSE_N and now - last < REUSE_S
                and getattr(ws, "close_code", None) is None
                and (clean or await _drain(ws))):
            return ws, uses
        await _close(ws)
    while _warm:
        t, ws = _warm.pop(0)
        if now - t < WARM_S and getattr(ws, "close_code", None) is None:
            return ws, 0
        await _close(ws)
    return await _dial(key), 0


async def _listen(ws, audio: np.ndarray):
    """One utterance through an open session -> (transcript, clean). clean =
    the model's own unplayed reply has finished, so the session can take the
    next utterance without its words leaking in."""
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    await ws.send(json.dumps({"realtimeInput": {"activityStart": {}}}))
    for i in range(0, len(pcm), CHUNK * 2):
        await ws.send(json.dumps({"realtimeInput": {"audio": {
            "mimeType": "audio/pcm;rate=16000",
            "data": base64.b64encode(pcm[i:i + CHUNK * 2]).decode()}}}))
    await ws.send(json.dumps({"realtimeInput": {"activityEnd": {}}}))
    words, clean = "", False
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline:
        wait = QUIET_S if words else max(0.1, deadline - time.monotonic())
        try:
            m = json.loads(await asyncio.wait_for(ws.recv(), wait))
        except asyncio.TimeoutError:
            if words:
                break
            continue
        sc = m.get("serverContent") or {}
        t = (sc.get("inputTranscription") or {}).get("text")
        if t:
            words += t
        if sc.get("turnComplete"):
            clean = True
            break
        # the transcript is complete once the model starts its own turn
        if words and sc.get("modelTurn"):
            break
    return _one_script(words.strip()), clean


async def _drain(ws, budget: float = 1.0) -> bool:
    """The kept session's last reply, read off before the next utterance
    (seconds later, it has long finished). Waiting for it at the end of a
    turn instead held every Georgian transcript back up to 1.5 s and lost
    the session half the time (2026-10-26: reuse ran 0,1,0,1). True = clean."""
    end = time.monotonic() + budget
    try:
        while time.monotonic() < end:
            m = json.loads(await asyncio.wait_for(ws.recv(), max(0.05, end - time.monotonic())))
            if (m.get("serverContent") or {}).get("turnComplete"):
                return True
    except Exception:  # noqa: BLE001 — timeout or closed: not reusable
        pass
    return False


async def _run(audio: np.ndarray, key: str) -> str | None:
    ws, uses = await _take(key)
    try:
        text, clean = await _listen(ws, audio)
    except Exception:
        await _close(ws)
        if not uses:
            raise
        ws, uses = await _dial(key), 0     # a kept session went bad: once more fresh
        try:
            text, clean = await _listen(ws, audio)
        except Exception:
            await _close(ws)
            raise
    if REUSE_N > 1:
        _reuse.append([ws, uses + 1, time.monotonic(), clean])
    else:
        await _close(ws)
    return text


# Live now and then writes a Latin letter or two inside a Georgian word
# ("მითხari" for "მითხარი", 2026-10-25). Only words that mix both scripts
# are touched; a whole English word stays as it is.
_LAT2KA = str.maketrans({"a": "ა", "b": "ბ", "g": "გ", "d": "დ", "e": "ე", "v": "ვ",
                         "z": "ზ", "i": "ი", "k": "კ", "l": "ლ", "m": "მ", "n": "ნ",
                         "o": "ო", "p": "პ", "r": "რ", "s": "ს", "t": "ტ", "u": "უ",
                         "f": "ფ", "q": "ქ", "y": "ყ", "c": "ც", "j": "ჯ", "h": "ჰ",
                         "x": "ხ", "w": "წ"})


def _one_script(text: str) -> str:
    def fix(m):
        w = m.group(0)
        if re.search(r"[Ⴀ-ჿ]", w) and re.search(r"[A-Za-z]", w):
            return w.lower().translate(_LAT2KA)
        return w
    return re.sub(r"[\wჀ-ჿ]+", fix, text)


# 3.5-flash-lite: 6/6 of his Georgian clips right in 1.8-2.8 s (2026-10-26
# 21:4x); 3.1-flash-lite took 2.5-29 s and 503s, so it is only the retry —
# each model has its own quota.
REST_MODEL = os.environ.get("GOAT_STT_REST_MODEL", "gemini-3.5-flash-lite")
REST_MODELS = [REST_MODEL] + [m for m in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
                              if m != REST_MODEL]
REST_PROMPT = ("Transcribe this speech exactly, word for word, in the language spoken. "
               "Georgian must be written in Georgian script (Mkhedruli); English in "
               "English. Output only the transcript. If there is no speech, output nothing.")


def transcribe_rest(audio: np.ndarray, timeout: float = 6.0) -> str | None:
    """His Georgian through REST Gemini — a separate quota from Live, for
    when Live is resting. It wrote "კარგია, ხომ მომისმინე და მოგეხმარები,
    გთხოვ, დაეცი კლოდს…" where Gladia wrote "გარგია ხამომისმია…", but it took
    4-29 s at 03:00 (2026-10-26), so the caller only waits a few seconds."""
    key = talk_brain.api_key()
    if not key or len(audio) < 16000 * 0.3:
        return None
    import io
    import wave

    import httpx
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    body = {"contents": [{"role": "user", "parts": [
        {"inlineData": {"mimeType": "audio/wav",
                        "data": base64.b64encode(buf.getvalue()).decode()}},
        {"text": REST_PROMPT}]}]}
    deadline = time.monotonic() + timeout
    for model in REST_MODELS:
        left = deadline - time.monotonic()
        if left < 1.0:
            return None
        # 3.5 refuses thinkingBudget (HTTP 400); 3.1 thinks without it
        body["generationConfig"] = ({"temperature": 0} if "3.5" in model else
                                    {"temperature": 0, "thinkingConfig": {"thinkingBudget": 0}})
        try:
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/"
                           f"{model}:generateContent", params={"key": key},
                           json=body, timeout=left)
            if r.status_code != 200:
                print(f"[stt-rest-ka] {model} HTTP {r.status_code}", flush=True)
                continue                    # busy or out of quota: the next model
            parts = r.json()["candidates"][0]["content"].get("parts") or []
            return _one_script("".join(p.get("text", "") for p in parts
                                       if not p.get("thought")).strip())
        except Exception as e:  # noqa: BLE001 — Gladia's answer stands
            print(f"[stt-rest-ka] {model} {type(e).__name__}", flush=True)
            if isinstance(e, httpx.TimeoutException):
                return None
    return None


def transcribe(audio: np.ndarray, sample_rate: int = 16000) -> str | None:
    """His words, or None when Live couldn't be reached (caller falls back)."""
    key = talk_brain.api_key()
    if not key or len(audio) < sample_rate * 0.3:
        return None
    if sample_rate != 16000 or resting():
        return None
    try:
        fut = asyncio.run_coroutine_threadsafe(
            _run(audio.astype(np.float32), key), _bg_loop())
        text = fut.result(TIMEOUT_S + 6)
        _rest["next"] = _REST_MIN
        return text
    except Exception as e:  # noqa: BLE001 — the cloud ear takes over
        print(f"[stt-live-ka] failed: {type(e).__name__}: {str(e)[:120]}", flush=True)
        _note_quota(str(e))
        return None

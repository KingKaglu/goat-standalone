import queue
import threading
import time
from collections import deque

import importlib.util
import os
import sys

import numpy as np
import onnxruntime as ort
from livekit import rtc

# No sound server / no PortAudio (a headless box, a broken PipeWire): Aeon must
# still start and work by typing — never crash at import (2026-12-03 release).
try:
    import sounddevice as sd
    AUDIO_IMPORT_ERROR = ""
except (OSError, Exception) as _e:  # noqa: BLE001 — PortAudioError is an Exception
    sd = None
    AUDIO_IMPORT_ERROR = f"{type(_e).__name__}: {_e}"
NO_DEVICE_MSG = ("No microphone or speaker found — type to Aeon for now. Plug one in "
                 "(or check Sound settings) and Aeon picks it up by itself.")

SAMPLE_RATE = 16000
BLOCK_SAMPLES = 160          # 10ms frames, per spec
VAD_CHUNK = 512              # Silero's expected chunk size at 16kHz (~32ms)

VOTE_WINDOW = 20            # ~640ms of chunk history (chunk ~32ms) considered for
                             # both votes below (10 -> 20 on 2026-10-17: his order,
                             # 500ms of speech minimum before Aeon stops, so a
                             # "mm-hmm" or "and" no longer cuts the voice off)
BARGE_NEEDED = 16            # voiced (16/20, ~510ms) within VOTE_WINDOW confirms a
                             # real interrupt while playing — tolerates brief VAD
                             # dips (plosives, inter-word gaps) instead of the old
                             # any-single-quiet-chunk hard reset, which kept wiping
                             # out early progress and made the first ~1s of an
                             # interrupt attempt feel like it wasn't registering
# Aeon counts as still talking for this long after its buffer runs dry.
# 2026-10-24, his report "I can't interrupt Gemini": the voice streams clause
# by clause, the buffer empties for a few hundred ms between clauses, and
# every gap (a) wiped the barge vote and (b) let the 3-of-4 quiet vote start
# a capture WITHOUT stopping playback — the next clause then played right
# over him. Through a gap he is talking over Aeon, so the barge rules apply.
SPEAKING_HOLD_S = 0.9
QUIET_WINDOW = 4             # ~128ms window for plain speech detection when
                             # nothing is playing
QUIET_NEEDED = 3
PREROLL_MS = 300
# Duck harder when he may be cutting in (0.5 -> 0.3, 2026-10-25). His room,
# recorded: Aeon's echo reaches the laptop mic ~12 dB LOUDER than his own
# voice, and in double-talk the canceller suppresses him with it. -10 dB
# brings the two level, so his words get through to the vote — and Aeon
# audibly backs off the way a person does when someone starts talking.
# 2026-11-02: 0.3 -> 0.2 (-14 dB). Ducking is also what lets him through the
# canceller: AEC3 suppresses the mic hardest while Aeon's echo is loud, and
# erased his voice outright in loud passages (test_barge_doubletalk.py).
DUCK_GAIN = 0.2
DUCK_NEEDED = 2              # voiced chunks of the last 3 before ducking: one
                             # stray chunk (22 ducks / 10 min in his room)
                             # shouldn't dip the voice
VETO_NO_DUCK_S = 1.0         # after the voice lock vetoes a barge-in, someone
                             # else's chatter doesn't keep halving Aeon's voice
VAD_THRESHOLD = 0.35   # 2026-10-18: lowered from 0.5, he talks quietly
UTT_SILENCE_STOP_MS = 500    # quiet that ends a turn whose sentence SOUNDS
                             # FINISHED (or when nothing has been heard yet)
# Smart endpointing (2026-10-17, his order). A flat timer can't tell a thought
# from a pause, and the old "short utterance = command" 300ms rule chopped
# every mid-thought pause into its own message. Now the streaming ear's text
# decides (see endpoint.sounds_finished): a finished sentence ends at 500ms, a
# trailing one ("and...", "I want to", "Goat.") waits the long 1200ms. The
# callback is `sentence_state`; without it (batch ear) everything is 500ms.
UTT_SILENCE_STOP_OPEN_MS = 1200
# When to tell the streaming ear "he may be finished, start wrapping up".
# The hangover is a wait Aeon needs for turn-taking; the ear used to sit
# through all of it and only then begin finalising, so one pause cost two
# waits end to end. Committing part-way in overlaps them. If he was only
# drawing breath, the rest of the sentence still arrives and is joined on.
UTT_SOFT_COMMIT_MS = 200
UTT_MIN_VOICED_MS = 250      # discard blips shorter than this (coughs, clicks) —
                             # the STT junk filter catches what slips through
UTT_MAX_MS = 30000           # hard cap so a stuck-open capture can't grow forever
# Makeup gain for the EARS ONLY (2026-09-15 night, his report: "Aeon cannot
# hear me in Georgian"). His capture endpoint had been knocked down to 66%:
# speech arrived at -20 to -26 dBFS where the night before it was -1 to -6,
# and at that level both ears failed the same way — the Georgian one returned
# an empty transcript and the English one hallucinated confident English over
# his Georgian ("The term will be $10 a month" for a Georgian sentence). The
# same capture boosted x5 transcribed as Georgian again, so his words were in
# the audio all along, just too quiet for the models to read.
#
# This is NOT WebRTC's AGC — that stays off because it fights the noise-floor
# gate. The gate and the VAD keep seeing the raw signal; only the copy handed
# to the STT ears is scaled, so a quiet mic costs nothing and can never again
# turn into words he did not say.
# 2026-09-25: "sometimes it hears my Georgian, sometimes it cannot." Measured
# on 20 of his own saved utterances, re-run through scribe four ways. The
# settings made no difference; the LEVEL did. Every transcript that came back
# right sat at RMS 0.20-0.33. Everything outside that band failed, in both
# directions: RMS 0.09-0.14 came back mangled or empty, and RMS 0.47 with the
# samples railed (peak 1.000, up to 3.5% of samples at full scale — his mic
# endpoint was at 100%, clipping loud speech at the source) came back EMPTY
# under all four configs. English survives that distortion because the model
# can guess it back; Georgian has no such safety net, which is exactly why he
# only ever noticed this in Georgian.
#
# So the ear is levelled by RMS into that measured band, and — unlike the
# first version of this code — it is allowed to turn DOWN. "Only ever louder"
# was the bug: a shout after a whisper went to the models railed.
EAR_TARGET_RMS = 0.25        # middle of the band his good transcripts sat in
EAR_PEAK_CEILING = 0.95      # never let makeup gain drive a sample into the rail
EAR_TARGET_PEAK = 0.5        # where his good captures sat (-6 dBFS)
EAR_GAIN_MAX = 12.0
EAR_GAIN_MIN = 0.2           # can attenuate a hot mic, not just lift a quiet one
EAR_QUIET_PEAK = 0.12        # below this, say so on the status line: a Aeon
                             # that cannot hear must look like one
EAR_CLIP_FRACTION = 0.005    # >0.5% of samples at full scale = clipped at the
                             # source, which no amount of gain can undo
MUSIC_LEVEL = 0.01           # loopback RMS above this = something else is playing
NOISE_FLOOR_MARGIN = 3.0    # cleaned-block RMS must clear floor*margin to count as
                             # real speech — Silero alone judges speech SHAPE, not
                             # loudness, so quiet but speech-shaped residual echo
                             # (imperfect AEC cancellation) still scores as "voiced"
# While Aeon talks the bar is lower (2026-10-25, his report "I couldn't
# interrupt"). The canceller ducks HIS voice too when both talk at once: his
# barge-ins reached the VAD at rms 0.0009-0.0017 against a room-floor gate of
# 0.0014-0.0021, so most of his voiced chunks were thrown out as "residual
# echo" and the 16-of-20 vote never filled. 10 min of his real room recorded
# (mic + speaker) and replayed through this same canceller: residual echo sits
# at ~0.0001 rms; its speech-shaped bursts reach 0.01, his ducked voice
# 0.001 — loudness can't tell them apart, the VAD and the half-second vote
# do. Replayed through Aeon's own path (test_barge_room.py), 2x the floor
# with a 0.0008 minimum added no self-interrupt over the old 3x gate; 1.5x /
# 0.0005 added one. So: 2x.
PLAY_FLOOR_MARGIN = 2.0
PLAY_GATE_MIN = 0.0008
# Linux (2026-11-22, his USB headset, PipeWire): Aeon's own voice leaking from
# the ear cups reached the canceller's output at rms 0.003-0.012 with only
# 0-3 dB taken off (logged with every "confirmed interrupt"), against a
# headset-quiet room floor of ~0.0003 - so the 0.0008 laptop gate let echo
# confirm barge-ins and Aeon cut its own answers off ("A little what?"). His
# real barge-in in the same log: rms 0.058. 0.004 sits between the two.
# GOAT_PLAY_GATE_MIN tunes it on any system.
if sys.platform != "win32":
    PLAY_GATE_MIN = 0.004
PLAY_GATE_MIN = float(os.environ.get("GOAT_PLAY_GATE_MIN", PLAY_GATE_MIN))
# Once Aeon has ducked for a possible interrupt (2026-11-02, his report "I
# can't cut Aeon off on the laptop"). Root cause, measured offline through
# this same canceller (test_barge_doubletalk.py): his own voice is ~88% voiced
# chunks clean, but in double-talk AEC3's suppressor + noise suppression leave
# only ~43% of his chunks voiced (and some of those under PLAY_GATE_MIN: live
# log "p=0.80 rms=0.0006 <= 0.0008"). The 16-of-20 confirm vote asks for 80%,
# so he had to talk 2-3 s over Aeon, or it never stopped. Ducked, Aeon's echo
# is DUCK_GAIN quieter and so is its residual, so (a) the loudness floor
# scales with the duck, and (b) the confirm vote drops to DUCKED_NEEDED.
# Before the duck nothing changes: 2 of 3 voiced chunks still have to come
# first. Replayed against his real room echo (recorded 2026-11-02, 41 s at
# full volume) with Aeon held ducked the whole time: no self-interrupt.
DUCKED_NEEDED = 10           # of VOTE_WINDOW (~320 ms voiced in ~640 ms; through the
                             # canceller that is ~0.6 s of his real speech, so an
                             # 'mm-hm' still doesn't cut Aeon, his 2026-10-17 order)


class NullStream:
    """Stands in for sd.Stream when no device opens: calls the same callback
    every 10 ms with mic silence and discards what would be played, so every
    timing rule (TTS 'done', barge votes, the watchdog) keeps working and the
    app runs by typing. DuplexAudio swaps in a real stream when one opens."""

    def __init__(self, callback, blocksize=None):
        self._cb = callback
        self._n = blocksize or BLOCK_SAMPLES
        self._run = False
        self._t = None
        self.active = False

    def _loop(self):
        indata = np.zeros((self._n, 1), dtype=np.float32)
        outdata = np.zeros((self._n, 1), dtype=np.float32)
        step = self._n / SAMPLE_RATE
        nxt = time.monotonic()
        while self._run:
            self._cb(indata, outdata, self._n, None, None)
            nxt += step
            time.sleep(max(0.0, nxt - time.monotonic()))

    def start(self):
        if not self._run:
            self._run = True
            self.active = True
            self._t = threading.Thread(target=self._loop, daemon=True, name="null-audio")
            self._t.start()

    def stop(self):
        self._run = False
        self.active = False

    abort = stop

    def close(self):
        self.stop()


def _wasapi_devices():
    """MME (sounddevice's default host API here) can carry 100-300ms of its
    own latency before the AEC even sees a sample. WASAPI shared mode is
    normally 20-40ms and far more consistent, so pick it explicitly instead
    of trusting whatever the system default happens to be."""
    if sys.platform != "win32":
        return _linux_devices()
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return api["default_input_device"], api["default_output_device"]
    return None, None


def _linux_devices():
    """Linux (2026-11-22 port): PortAudio's ALSA "pipewire" (or "pulse")
    device. It follows the desktop's default mic and speaker — the ones in
    GNOME Settings > Sound, so switching there switches Aeon — and resamples
    to our 16 kHz. GOAT_AUDIO_DEVICE=<name part> pins another one."""
    want = os.environ.get("GOAT_AUDIO_DEVICE", "").strip().lower()
    names = [d["name"].lower() for d in sd.query_devices()]
    for cand in ([want] if want else []) + ["pipewire", "pulse", "default"]:
        for i, n in enumerate(names):
            if n == cand or (want and cand == want and want in n):
                return i, i
    return None, None



class SileroVAD:
    """Silero VAD run straight on onnxruntime (2026-09-27). The silero_vad
    package imports torch even for its ONNX model, and torch alone was
    ~300MB of Aeon's RAM plus ~1.4s of boot. Same model weights: on four
    recorded clips its probabilities matched the torch JIT build exactly,
    at ~0.13ms per chunk vs ~0.3-0.6ms."""

    CONTEXT = 64  # samples of the previous chunk the model expects prepended

    def __init__(self):
        spec = importlib.util.find_spec("silero_vad")
        path = os.path.join(os.path.dirname(spec.origin), "data", "silero_vad.onnx")
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._session = ort.InferenceSession(
            path, sess_options=opts, providers=["CPUExecutionProvider"])
        self._sr = np.array(SAMPLE_RATE, dtype=np.int64)
        self.reset_states()

    def reset_states(self):
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, self.CONTEXT), dtype=np.float32)

    def __call__(self, chunk: np.ndarray) -> float:
        x = np.concatenate(
            [self._context, chunk.astype(np.float32, copy=False).reshape(1, -1)], axis=1)
        out, self._state = self._session.run(
            None, {"input": x, "state": self._state, "sr": self._sr})
        self._context = x[:, -self.CONTEXT:]
        return float(out[0, 0])

class WebRtcCanceller:
    """WebRTC AEC3 via livekit-rtc's prebuilt AudioProcessingModule — the
    production echo canceller browsers use, with internal delay estimation
    and nonlinear echo suppression. Replaces the hand-rolled NLMS filter,
    which plateaued at 2-10dB ERLE live (leak bias, step-size misadjustment,
    onset divergence — see STATE.md history); AEC3 handles all of that.
    APM operates on 10ms int16 frames — exactly our BLOCK_SAMPLES."""

    def __init__(self):
        self.apm = rtc.AudioProcessingModule(
            echo_cancellation=True,
            noise_suppression=True,
            high_pass_filter=True,
            auto_gain_control=False,  # AGC would fight the RMS noise-floor gate
        )

    def process_block(self, ref_block: np.ndarray, mic_block: np.ndarray) -> np.ndarray:
        n = len(mic_block)
        ref_i16 = np.clip(ref_block * 32767.0, -32768, 32767).astype(np.int16)
        ref_frame = rtc.AudioFrame(data=ref_i16.tobytes(), sample_rate=SAMPLE_RATE,
                                    num_channels=1, samples_per_channel=n)
        self.apm.process_reverse_stream(ref_frame)

        mic_i16 = np.clip(mic_block * 32767.0, -32768, 32767).astype(np.int16)
        mic_frame = rtc.AudioFrame(data=mic_i16.tobytes(), sample_rate=SAMPLE_RATE,
                                    num_channels=1, samples_per_channel=n)
        self.apm.process_stream(mic_frame)  # cleans in place
        return (np.frombuffer(mic_frame.data, dtype=np.int16)
                  .astype(np.float32) / 32768.0)


class LoopbackTap:
    """Everything the speakers play, as heard by Windows (WASAPI loopback).

    2026-09-28, his report: "you've been hearing the music I've been
    playing". The canceller's reference was only Aeon's own voice, so music
    from Brave reached the mic as raw, un-cancelled sound — vocals and all —
    and kept tripping speech detection and cutting him off mid-sentence.
    Feeding this tap to AEC3 while Aeon is silent lets it cancel whatever
    else is playing.

    Kept deliberately shallow: a reference that lags the echo is useless to
    AEC3, so the buffer never holds more than MAX_MS; when it backs up, the
    oldest audio is dropped so the reference stays early, never late."""

    MAX_MS = 40
    BLOCK = BLOCK_SAMPLES

    def __init__(self):
        self._buf = np.zeros(0, dtype=np.float32)
        self._lock = threading.Lock()
        self._running = False
        self.level = 0.0       # smoothed RMS of what's playing (not Aeon)
        self.healthy = False
        self.reopens = 0

    def start(self):
        self._running = True
        threading.Thread(target=self._run, daemon=True, name="loopback").start()

    def stop(self):
        self._running = False

    def _run(self):
        import warnings
        try:
            import soundcard as sc
        except Exception as e:  # noqa: BLE001 — without it Aeon still hears,
            # just without music cancellation, exactly as before this existed
            print(f"[loopback] unavailable: {e!r}")
            return
        warnings.filterwarnings("ignore", category=getattr(
            sc, "SoundcardRuntimeWarning", RuntimeWarning))   # Windows backend only
        cap = int(SAMPLE_RATE * self.MAX_MS / 1000)
        while self._running:
            try:
                # Re-resolved on every (re)open: follows him from speakers to
                # headphones when the default output changes.
                spk = sc.default_speaker()
                mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
                with mic.recorder(samplerate=SAMPLE_RATE, channels=1,
                                  blocksize=self.BLOCK) as rec:
                    self.healthy = True
                    print(f"[loopback] tapping {spk.name}")
                    # soundcard's record(numframes=…) waits for packets by
                    # polling WASAPI with ~0.75ms sleeps and a GetDevicePeriod
                    # COM call per pass: this thread was HALF of Aeon's idle
                    # CPU (py-spy, 2026-10-01). Waiting 3ms between checks
                    # ourselves costs a third as much and delivers the same
                    # frames; a reference at most 3ms later stays well ahead
                    # of the echo, which crosses the room and the mic buffer.
                    poll = hasattr(rec, "_capture_available_frames")
                    while self._running:
                        if poll:
                            if rec._capture_available_frames() == 0:
                                time.sleep(0.003)
                                # No packets = silent speakers: the level
                                # must still fall (0.9 per 10ms, as when
                                # record() handed back zeros), or music_on
                                # would stick after the music stops.
                                self.level *= 0.969
                                continue
                            d = rec.record()[:, 0].astype(np.float32)
                            if not len(d):
                                continue
                        else:
                            d = rec.record(numframes=self.BLOCK)[:, 0].astype(np.float32)
                        r = float(np.sqrt(np.mean(d.astype(np.float64) ** 2)))
                        self.level = self.level * 0.9 + r * 0.1
                        with self._lock:
                            self._buf = np.concatenate([self._buf, d])[-cap:]
            except Exception as e:  # noqa: BLE001 — device swap, sleep, unplug
                self.healthy = False
                self.reopens += 1
                if self.reopens <= 5 or self.reopens % 50 == 0:
                    print(f"[loopback] lost ({e!r}) — reopening")
                time.sleep(2.0)
        self.healthy = False

    def take(self, n: int) -> np.ndarray | None:
        """n samples of reference, or None if the tap has nothing to give."""
        with self._lock:
            if not self.healthy or len(self._buf) < n:
                return None
            out, self._buf = self._buf[:n].copy(), self._buf[n:]
        return out


class DuplexAudio:
    """Owns the one shared duplex stream: every frame Aeon plays and every
    frame the mic hears pass through here, time-aligned by construction
    (same callback, same block) — that's what makes the echo reference real
    instead of predicted.

    The audio callback does AEC only and hands cleaned blocks off through a
    queue; VAD inference (a model forward pass, with real jitter risk on
    first calls) runs on a separate thread so it can never make the
    real-time audio callback miss its 10ms deadline and glitch."""

    _play_last_t = 0.0        # (class default: test harnesses skip __init__)

    def __init__(self, on_interrupt=None, on_status=None, on_utterance=None):
        self.aec = WebRtcCanceller()
        self.loopback = LoopbackTap()
        self.music_on = False  # other audio playing while Aeon is silent
        self._playback_buf = np.zeros(0, dtype=np.float32)
        self._playback_lock = threading.Lock()
        self.is_tts_playing = False
        self._play_last_t = 0.0   # monotonic time a real sample last went out
        self.duck_gain = 1.0
        self._duck_active = False
        self.out_level = 0.0  # smoothed speaker level, read by the UI orb
        self.played_samples = 0  # monotonic count of real samples actually
                                  # sent to the speaker — the clock the UI's
                                  # word-by-word text reveal is synced to

        self.on_interrupt = on_interrupt
        self.on_status = on_status
        # Streaming-ear hooks (2026-09-15). on_utt_start fires the moment
        # speech is confirmed, on_utt_audio for every block while it lasts,
        # and on_utt_abort when the capture turns out to be a cough. All three
        # run ON THE AUDIO CALLBACK THREAD with a 10ms deadline: queue the
        # work, never do it here.
        self.on_utt_start = None
        self.on_utt_audio = None
        self.on_utt_soft_end = None
        self.on_utt_abort = None
        # () -> True/False/None: does what the streaming ear has heard so far
        # sound like a finished sentence? False buys the long hangover.
        self.sentence_state = None
        # (audio) -> True when the voice lock is sure a barge-in is somebody
        # else (voice_id.clearly_not_him); Aeon then keeps talking. Runs on
        # the VAD thread, not the audio callback, so ~40ms is affordable.
        self.voice_veto = None
        self._recent = deque(maxlen=120)   # last 1.2s of cleaned mic, for it
        self._veto_quiet_until = 0.0
        self._utt_soft_sent = False
        self.last_hangover_ms = 0.0
        # Makeup gain for the ears, learned from the last utterance he spoke,
        # and the raw peak it was learned from (what the mic really delivered).
        self.ear_gain = 1.0
        self.last_peak = 1.0
        self.on_utterance = on_utterance  # gets one float32 utterance (preroll
                                          # included) once the speaker goes quiet

        self._utt_chunks: list | None = None   # None = not capturing
        self._utt_voiced_ms = 0.0
        self._utt_silence_ms = 0.0

        preroll_blocks = int(PREROLL_MS / 10) + 1
        self._preroll = deque(maxlen=preroll_blocks)

        self._vote_hist: deque = deque(maxlen=VOTE_WINDOW)
        self._vote_hist_state = None  # tracks last was_playing seen, to reset the
                                       # vote on state transitions — otherwise stale
                                       # votes from the quiet gap between rounds
                                       # carry into the next playback and prime it
                                       # to confirm almost instantly
        self._vad_leftover = np.zeros(0, dtype=np.float32)
        self._vad_model = SileroVAD()
        self._noise_floor = 0.003
        self._raw_rms_ema = None
        self._calibrating = False
        self._calib_samples: list = []
        self._diag_counter = 0
        self._cb_errors = 0    # survived audio-callback exceptions
        self._vad_errors = 0   # survived VAD-thread exceptions
        self.warming_up = False
        self._cleaned_q: queue.Queue = queue.Queue()
        self._vad_thread = threading.Thread(target=self._vad_loop, daemon=True)
        self._running = False

        self._last_cb = time.monotonic()
        self.stream_reopens = 0
        self.no_device = ""          # why audio is off ("" = a real device is open)
        try:
            self._stream = self._open_stream()
        except Exception as e:  # noqa: BLE001 — no mic/speaker/sound server
            self.no_device = AUDIO_IMPORT_ERROR or f"{type(e).__name__}: {e}"
            print(f"[audio] no device ({self.no_device}) — running silent, typing works",
                  flush=True)
            self._stream = NullStream(self._callback)

    def _open_stream(self):
        if sd is None:
            raise OSError(AUDIO_IMPORT_ERROR or "sounddevice unavailable")
        in_dev, out_dev = _wasapi_devices()
        # These devices are 48kHz-native — WASAPI shared mode rejects a bare
        # request for 16kHz (PaErrorCode -9997). auto_convert lets PortAudio
        # do the resampling so the rest of this class can stay at 16kHz.
        return sd.Stream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=BLOCK_SAMPLES,
            device=(in_dev, out_dev),
            extra_settings=(sd.WasapiSettings(auto_convert=True)
                            if sys.platform == "win32" else None),
            callback=self._callback,
        )

    def start(self):
        self._running = True
        self.loopback.start()
        self._vad_thread.start()
        self._last_cb = time.monotonic()
        self._stream.start()
        threading.Thread(target=self._stream_watchdog, daemon=True).start()

    def stop(self):
        self._running = False
        self.loopback.stop()
        self._stream.stop()
        self._stream.close()
        self._cleaned_q.put(None)

    # Deaf after sleep (2026-09-27): the laptop slept at 21:18 with Aeon up,
    # woke at 23:52, and Aeon never heard another word — "hello Aeon" got no
    # reply and he had to relaunch me by hand. Resume invalidates the WASAPI
    # endpoint; PortAudio just stops calling back, raises nothing, and the
    # duplex stream sits dead forever. The callback fires every 10ms even in
    # silence, so a gap of seconds means the stream is gone: reopen it, with
    # PortAudio re-initialised so it re-scans devices (its list is frozen at
    # init — a resumed or swapped headset would otherwise never be found).
    STALL_S = 3.0

    def _stream_watchdog(self):
        last_try = time.monotonic()
        while self._running:
            time.sleep(1.0)
            if not self._running:
                return
            if isinstance(self._stream, NullStream):
                # Silent stand-in: look for a real device every 10 s.
                if time.monotonic() - last_try >= 10.0 and sd is not None:
                    last_try = time.monotonic()
                    try:
                        sd._terminate()
                        sd._initialize()
                        real = self._open_stream()
                        real.start()
                    except Exception:  # noqa: BLE001 — still nothing plugged in
                        continue
                    self._stream.stop()
                    self._stream = real
                    self.no_device = ""
                    self._last_cb = time.monotonic()
                    print("[audio] a microphone/speaker appeared — voice is on", flush=True)
                    self._status("microphone found — I can hear you now")
                continue
            gap = time.monotonic() - self._last_cb
            if gap < self.STALL_S and self._stream.active:
                continue
            print(f"[audio] stream silent {gap:.1f}s "
                  f"(active={self._stream.active}) — reopening mic/speaker")
            self._status("ears went quiet — reopening the mic")
            try:
                self._reopen_stream()
                self.stream_reopens += 1
                print(f"[audio] stream reopened (#{self.stream_reopens})")
            except Exception as e:  # noqa: BLE001 — device may not be back
                # yet right after resume; keep trying every few seconds
                print(f"[audio] reopen failed, retrying: {e!r}")
                self._last_cb = time.monotonic()

    def _reopen_stream(self):
        old = self._stream
        try:
            old.abort()
        except Exception:  # noqa: BLE001 — a dead stream may refuse; fine
            pass
        try:
            old.close()
        except Exception:  # noqa: BLE001
            pass
        if sd is not None:
            sd._terminate()
            sd._initialize()
        self.clear_playback()
        self._stream = self._open_stream()
        self._last_cb = time.monotonic()
        self._stream.start()

    def calibrate(self, seconds: float = 2.0):
        """Measure the room's real quiet-mic RMS instead of trusting a
        guessed default — the guessed 0.003 floor may be nowhere near this
        mic's actual noise level, which would make the noise-floor gate a
        no-op (or too strict) until the slow EMA eventually caught up."""
        import time as _time
        self._calibrating = True
        self._calib_samples = []
        self._status(f"calibrating room noise floor — stay quiet for {seconds:.0f}s...")
        _time.sleep(seconds)
        self._calibrating = False
        if self._calib_samples:
            self._noise_floor = float(np.median(self._calib_samples))
        self._status(f"noise floor calibrated: {self._noise_floor:.5f} "
                      f"(from {len(self._calib_samples)} samples)")

    def queue_playback(self, samples: np.ndarray):
        with self._playback_lock:
            self._playback_buf = np.concatenate([self._playback_buf, samples])
            self.is_tts_playing = True

    def clear_playback(self):
        with self._playback_lock:
            self._playback_buf = np.zeros(0, dtype=np.float32)
            self.is_tts_playing = False
            self._play_last_t = 0.0   # cut off: Aeon is silent now, no hold
            self.duck_gain = 1.0
            self._duck_active = False

    def _callback(self, indata, outdata, frames, time_info, status):
        self._last_cb = time.monotonic()
        try:
            with self._playback_lock:
                available = len(self._playback_buf)
                take = min(available, frames)
                block = self._playback_buf[:take]
                self._playback_buf = self._playback_buf[take:]
                self.played_samples += take
                if take:
                    self._play_last_t = self._last_cb
                if take < frames:
                    block = np.concatenate([block, np.zeros(frames - take, dtype=np.float32)])
                    if take == 0:
                        self.is_tts_playing = False
                block = block * self.duck_gain
                outdata[:, 0] = block

            mic_block = indata[:, 0].copy()
            # While Aeon talks, its own block stays the reference — that path
            # is exact and its barge-in tuning was earned. Otherwise the
            # loopback tap is the reference, so music and videos cancel too.
            # Always drained, so it is fresh the moment Aeon goes quiet.
            tap = self.loopback.take(frames)
            ref = tap if (tap is not None and not self.is_tts_playing) else block
            cleaned = self.aec.process_block(ref, mic_block)
            self.music_on = (not self.is_tts_playing
                             and self.loopback.level > MUSIC_LEVEL)
            raw_rms = float(np.sqrt(np.mean(mic_block.astype(np.float64) ** 2)))
            # Output level, for the UI only (orb pulses with Aeon's own voice).
            out_rms = float(np.sqrt(np.mean(block.astype(np.float64) ** 2)))
            self.out_level = self.out_level * 0.6 + out_rms * 0.4
            self._cleaned_q.put((cleaned, self.is_tts_playing, raw_rms))
        except Exception as e:  # noqa: BLE001 — an exception escaping this
            # callback makes PortAudio ABORT the stream: one bad block would
            # leave Aeon deaf and mute for the night. Emit silence for this
            # 10ms block and keep the stream alive.
            outdata.fill(0)
            self._cb_errors += 1
            if self._cb_errors <= 5 or self._cb_errors % 500 == 0:
                print(f"[audio] callback error #{self._cb_errors}: {e!r}")

    def _vad_loop(self):
        while self._running or not self._cleaned_q.empty():
            item = self._cleaned_q.get()
            if item is None:
                break
            try:
                cleaned, was_playing, raw_rms = item
                self._preroll.append(cleaned)
                self._recent.append(cleaned)
                # EMA of pre-AEC mic level, purely for the diagnostic meter —
                # lets us see raw vs cleaned side by side to tell whether the
                # AEC is actually suppressing anything, instead of only ever
                # seeing the post-AEC number and guessing.
                self._raw_rms_ema = (
                    raw_rms if self._raw_rms_ema is None
                    else self._raw_rms_ema * 0.7 + raw_rms * 0.3
                )
                self._run_vad(cleaned, was_playing)
            except Exception as e:  # noqa: BLE001 — one poisoned chunk must
                # not kill this thread: with it dies all voice detection,
                # while the app keeps looking alive. Skip the chunk.
                self._vad_errors += 1
                if self._vad_errors <= 5 or self._vad_errors % 500 == 0:
                    print(f"[vad] error #{self._vad_errors}: {e!r} — chunk skipped")

    def _run_vad(self, cleaned_block: np.ndarray, was_playing: bool):
        buf = np.concatenate([self._vad_leftover, cleaned_block])
        i = 0
        while i + VAD_CHUNK <= len(buf):
            chunk = buf[i:i + VAD_CHUNK]
            i += VAD_CHUNK
            rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))

            if self._calibrating:
                self._calib_samples.append(rms)
                continue

            prob = self._vad_model(chunk)

            # Noise floor only adapts on genuinely quiet ground truth (not
            # playing, not already flagged voiced) — same reasoning as the
            # browser fix: don't let Aeon's own residual bleed teach itself
            # that bleed is "normal room noise."
            if not was_playing and prob < VAD_THRESHOLD:
                self._noise_floor = (
                    self._noise_floor * 0.99 + rms * 0.01 if rms > self._noise_floor
                    else self._noise_floor * 0.97 + rms * 0.03
                )

            talking = was_playing or (
                self._play_last_t
                and time.monotonic() - self._play_last_t < SPEAKING_HOLD_S)
            if talking:
                margin = PLAY_FLOOR_MARGIN
                # ducked: the echo (and its residual) is DUCK_GAIN quieter
                gate_min = PLAY_GATE_MIN * (self.duck_gain if self._duck_active else 1.0)
                gate = max(self._noise_floor * margin, gate_min)
            else:
                margin = NOISE_FLOOR_MARGIN
                gate = self._noise_floor * margin
            loud_enough = rms > gate
            voiced = prob >= VAD_THRESHOLD and loud_enough
            # the evidence a barge-in decision is made on, for its log line
            self._last_ev = (rms, self._raw_rms_ema or 0.0, prob, gate)
            if prob >= VAD_THRESHOLD and not loud_enough:
                self._status(f"vad said speech (p={prob:.2f}) but rms={rms:.4f} <= "
                              f"floor*{margin}={gate:.4f} — "
                              f"treating as residual echo, not you")

            # Live meter — throttled so it's watchable, not a firehose. Talk
            # at normal volume while this prints and read off what the
            # numbers actually are instead of me guessing thresholds blind.
            self._diag_counter += 1
            if self._diag_counter % 10 == 0:
                raw = self._raw_rms_ema or 0.0
                # ERLE-ish: how much the AEC actually knocked the mic level
                # down, in dB. Near 0dB while playing means it isn't
                # cancelling anything; the old meter had no way to show this.
                erle_db = 20 * np.log10(max(raw, 1e-9) / max(rms, 1e-9))
                self._status(f"meter: rms={rms:.4f} raw={raw:.4f} erle={erle_db:.1f}dB "
                              f"gate={gate:.4f} vad_p={prob:.2f} floor={self._noise_floor:.4f} "
                              f"playing={was_playing}")

            if self.warming_up:
                # Let the filter adapt on this known-safe scripted audio —
                # h is zero at process start and needs real ref/mic pairs to
                # learn from — but never duck/interrupt off of it. This is
                # what closes the cold-start gap: without a warm-up, the
                # very first ~300ms of the very first utterance in a fresh
                # process is raw, uncancelled echo — loud and unmistakably
                # speech-shaped — which is enough to trip a false interrupt
                # before the filter has seen a single sample to learn from.
                continue

            self._on_vad_chunk(chunk, voiced,
                                chunk_ms=VAD_CHUNK / SAMPLE_RATE * 1000,
                                was_playing=was_playing)
        self._vad_leftover = buf[i:]

    def _on_vad_chunk(self, chunk: np.ndarray, voiced: bool, chunk_ms: float,
                       was_playing: bool):
        if not was_playing and self._play_last_t:
            was_playing = time.monotonic() - self._play_last_t < SPEAKING_HOLD_S
        if was_playing != self._vote_hist_state:
            self._vote_hist.clear()
            self._vote_hist_state = was_playing
        self._vote_hist.append(voiced)

        if was_playing or self.music_on:
            # Music leaves a speech-shaped residual even after cancellation;
            # the barge-in vote (7 of ~320ms) ignores it where 3-of-4 won't.
            window, needed = VOTE_WINDOW, BARGE_NEEDED
            if was_playing and self._duck_active:
                needed = DUCKED_NEEDED
        else:
            window, needed = QUIET_WINDOW, QUIET_NEEDED
        vote = sum(list(self._vote_hist)[-window:])

        if was_playing:
            if (voiced and not self._duck_active
                    and sum(list(self._vote_hist)[-3:]) >= DUCK_NEEDED
                    and time.monotonic() >= self._veto_quiet_until):
                self._duck_active = True
                self.duck_gain = DUCK_GAIN
                self._status("possible interrupt — ducking volume")
            elif self._duck_active and vote == 0:
                # only back off once the whole window has gone quiet, not on
                # a single dip — a single dip is what caused the old flapping
                self._duck_active = False
                self.duck_gain = 1.0
                self._status("echo, not you — back to full volume")

        if self._utt_chunks is not None:
            # Streaming ear: hand every block on as it is captured, so the
            # transcript can be finished by the time he stops talking instead
            # of started then. Must never block — the listener only queues.
            if self.on_utt_audio:
                try:
                    self.on_utt_audio(self._ear_level(chunk))
                except Exception:  # noqa: BLE001 — audio callback deadline
                    pass
            if was_playing and vote >= needed and not self._vetoed():
                # He was already talking and Aeon started (or went on)
                # speaking over him: the same half-second rule stops it.
                self._vote_hist.clear()
                self._status("confirmed interrupt — stopping playback" + self._evidence())
                self.clear_playback()
                if self.on_interrupt:
                    self.on_interrupt(self.preroll_audio())
            self._append_utt(chunk, voiced, chunk_ms)
        elif vote >= needed:
            self._vote_hist.clear()
            if was_playing and self._vetoed():
                # Somebody else talking over Aeon: keep the voice going. If it
                # was him after all, the next vote re-checks fresh audio.
                self._duck_active = False
                self.duck_gain = 1.0
                self._veto_quiet_until = time.monotonic() + VETO_NO_DUCK_S
                self._status("someone else talking — not stopping")
                return
            if was_playing:
                self._status("confirmed interrupt — stopping playback" + self._evidence())
                self.clear_playback()
                if self.on_interrupt:
                    self.on_interrupt(self.preroll_audio())
            else:
                self._status("speech detected — capturing utterance")
            # Either way a human just started talking: capture the utterance,
            # seeded with the preroll so the first word isn't clipped.
            self._utt_chunks = [self.preroll_audio()]
            self._utt_voiced_ms = 0.0
            self._utt_silence_ms = 0.0
            self._utt_soft_sent = False
            if self.on_utt_start:
                try:
                    self.on_utt_start(self._ear_level(self._utt_chunks[0]))
                except Exception:  # noqa: BLE001
                    pass

    def _evidence(self) -> str:
        """What the last chunk looked like: cleaned and raw mic level, the
        canceller's reduction and the VAD - so a self-interrupt in the log
        says whether the echo got through the canceller or the VAD misjudged."""
        ev = getattr(self, "_last_ev", None)
        if not ev:
            return ""
        rms, raw, prob, gate = ev
        erle = 20 * np.log10(max(raw, 1e-9) / max(rms, 1e-9))
        return (f" (rms={rms:.4f} raw={raw:.4f} erle={erle:.0f}dB p={prob:.2f} "
                f"gate={gate:.4f} veto={'on' if self.voice_veto else 'off'})")

    def _vetoed(self) -> bool:
        fn = self.voice_veto
        if fn is None or not self._recent:
            return False
        try:
            return bool(fn(np.concatenate(list(self._recent))))
        except Exception:  # noqa: BLE001 — a broken check must never block barge-in
            return False

    def _ear_level(self, chunk: np.ndarray) -> np.ndarray:
        """A block at the level the ears want. Audio-thread hot path: when
        there is no gain to apply (the normal case on a healthy mic) the same
        array goes straight through, uncopied."""
        g = self.ear_gain
        if 0.999 <= g <= 1.001:
            return chunk
        return np.clip(chunk * g, -1.0, 1.0)

    def _learn_ear_gain(self, audio: np.ndarray) -> np.ndarray:
        """Scale one finished utterance for the ears, and remember the gain so
        the NEXT utterance's live blocks go out already corrected.

        Levelled by RMS into the band his good transcripts came from, in both
        directions, with the peak kept off the rail. Smoothed, so one shouted
        word cannot slam the level of the following turn."""
        peak = float(np.abs(audio).max()) if len(audio) else 0.0
        self.last_peak = peak
        if peak <= 1e-6:
            return audio
        rms = float(np.sqrt(np.mean(np.square(audio))))
        gain = EAR_TARGET_RMS / max(rms, 1e-6)
        # never push a sample into the rail: distortion costs more than volume
        gain = min(gain, EAR_PEAK_CEILING / peak)
        gain = max(EAR_GAIN_MIN, min(EAR_GAIN_MAX, gain))
        self.ear_gain = max(EAR_GAIN_MIN, min(EAR_GAIN_MAX,
                                              0.5 * self.ear_gain + 0.5 * gain))
        clipped = float(np.mean(np.abs(audio) >= 0.99))
        if clipped > EAR_CLIP_FRACTION:
            # clipped BEFORE Aeon ever saw it — the only cure is a lower
            # Windows mic level, so say so instead of pretending gain helps
            self._status(f"mic is too hot — {clipped * 100:.1f}% of that "
                         f"clipped; lower the input level")
        elif peak < EAR_QUIET_PEAK:
            self._status(f"mic is very quiet ({20 * np.log10(peak):.0f} dBFS) "
                         f"— lifting it x{gain:.1f} for the ear")
        return np.clip(audio * gain, -1.0, 1.0) if abs(gain - 1.0) > 0.001 else audio

    def _append_utt(self, chunk: np.ndarray, voiced: bool, chunk_ms: float):
        self._utt_chunks.append(chunk)
        if voiced:
            self._utt_voiced_ms += chunk_ms
            self._utt_silence_ms = 0.0
        else:
            self._utt_silence_ms += chunk_ms

        total_ms = sum(len(c) for c in self._utt_chunks) / SAMPLE_RATE * 1000
        hangover = UTT_SILENCE_STOP_MS
        fn = self.sentence_state
        if fn is not None and not voiced:
            try:
                if fn() is False:         # trails off — give him the long wait
                    hangover = UTT_SILENCE_STOP_OPEN_MS
            except Exception:  # noqa: BLE001 — audio callback deadline
                pass
        if voiced:
            self._utt_soft_sent = False
        elif (not self._utt_soft_sent
                and self._utt_silence_ms >= UTT_SOFT_COMMIT_MS
                and self._utt_voiced_ms >= UTT_MIN_VOICED_MS):
            self._utt_soft_sent = True
            if self.on_utt_soft_end:
                try:
                    self.on_utt_soft_end()
                except Exception:  # noqa: BLE001 — audio callback deadline
                    pass
        if self._utt_silence_ms < hangover and total_ms < UTT_MAX_MS:
            return
        # What the ledger needs: he actually stopped making sound `hangover`
        # milliseconds ago, not now. Reporting from here would flatter every
        # measurement by exactly the wait he sat through.
        self.last_hangover_ms = self._utt_silence_ms

        audio = np.concatenate(self._utt_chunks)
        voiced_ms = self._utt_voiced_ms
        self._utt_chunks = None
        if voiced_ms >= UTT_MIN_VOICED_MS:
            # Only real speech teaches the level. A cough is quiet by nature,
            # and learning from one would shout the next sentence.
            audio = self._learn_ear_gain(audio)
            self._status(f"utterance captured ({len(audio) / SAMPLE_RATE:.1f}s, "
                          f"{voiced_ms:.0f}ms voiced)")
            if self.on_utterance:
                self.on_utterance(audio)
        else:
            self._status(f"utterance discarded — only {voiced_ms:.0f}ms voiced")
            if self.on_utt_abort:
                try:
                    self.on_utt_abort()   # tear the streaming session down
                except Exception:  # noqa: BLE001
                    pass

    def preroll_audio(self) -> np.ndarray:
        if not self._preroll:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(list(self._preroll))

    def _status(self, msg: str):
        if self.on_status:
            self.on_status(msg)
        else:
            print(f"[audio] {msg}")

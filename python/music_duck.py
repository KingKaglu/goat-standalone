"""Music ducking: while GOAT speaks, other apps' audio drops to a fraction and
comes back when it stops. Per-app session volume (pycaw), never the master, so
GOAT's own voice and his system volume are untouched. Every change is
remembered and restored — on silence, on stop(), and at interpreter exit."""
import atexit
import os
import sys
import threading
import time

DUCK_TO = 0.25        # other apps play at 25% of their own level while GOAT talks
RELEASE_DELAY = 0.6   # stay ducked this long after speech ends (no pumping between sentences)
POLL = 0.1
# Linux: apps' pre-duck levels, kept on disk while ducked so a crash/kill
# mid-sentence is undone at next start (WirePlumber remembers per-app volume,
# so a lost restore left Brave at 25% for good, 2026-11-27).
_STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      ".goat-duck.json")


class MusicDucker:
    def __init__(self, is_speaking, enabled=True):
        self.is_speaking = is_speaking   # callable -> bool
        self.enabled = enabled
        self._saved = {}                 # pid -> (SimpleAudioVolume, original level)
        self._stop = threading.Event()
        self._thread = None
        self._quiet_since = None
        # Linux: apps whose restore found no live stream (playback stopped while
        # ducked). WirePlumber hands their NEXT stream the ducked level, and the
        # next duck took that as the original: 100 -> 25 -> 6 -> 2% (Audacity
        # went silent, 2026-11-27). Kept here until a stream of the app shows up.
        self._pending = {}
        self._next_check = 0.0

    def start(self):
        if self._thread is None:
            self._pending = recover()
            self._thread = threading.Thread(target=self._run, daemon=True,
                                            name="music-duck")
            self._thread.start()
            atexit.register(self.stop)

    def stop(self):
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            # SimpleAudioVolume is a COM interface created on the worker.
            # Let that same COM apartment restore it before it exits.
            thread.join(timeout=2.0)

    def _sessions(self):
        if sys.platform != "win32":
            yield from _pa_sessions()
            return
        from pycaw.pycaw import AudioUtilities
        me = os.getpid()
        for s in AudioUtilities.GetAllSessions():
            p = s.Process
            if p is None or p.pid == me:
                continue
            if p.name().lower() in ("audiodg.exe",):
                continue
            yield p.pid, s.SimpleAudioVolume

    def duck(self):
        if sys.platform != "win32":
            return self._duck_pa()
        try:
            for pid, vol in self._sessions():
                if pid in self._saved:
                    continue
                cur = vol.GetMasterVolume()
                if cur <= 0.02:
                    continue
                self._saved[pid] = (vol, cur)
                vol.SetMasterVolume(cur * DUCK_TO, None)
        except Exception as e:  # noqa: BLE001 — ducking is a nicety, never a crash
            print(f"[duck] {type(e).__name__}: {str(e)[:100]}")

    # Linux: keyed by APP name, not stream index. A browser opens a new stream
    # per video/ad; the new one inherits the ducked level (stream-restore), and
    # restoring the old, gone index did nothing — Brave stayed quiet.
    def _duck_pa(self):
        try:
            changed = False
            for _key, vol in _pa_sessions():
                app = vol.app
                cur = vol.GetMasterVolume()
                if app not in self._saved:
                    pend = getattr(self, "_pending", {})
                    if app in pend:
                        cur = pend.pop(app)   # its true level, not the ducked one
                    elif cur <= 0.02:
                        continue
                    self._saved[app] = (None, cur)
                    changed = True
                orig = self._saved[app][1]
                target = orig * DUCK_TO
                if abs(cur - target) > 0.015:
                    vol.SetMasterVolume(target, None)
            if changed:
                _save_state({**getattr(self, "_pending", {}),
                             **{a: o for a, (_v, o) in self._saved.items()}})
        except Exception as e:  # noqa: BLE001 — ducking is a nicety, never a crash
            print(f"[duck] {type(e).__name__}: {str(e)[:100]}")

    def _restore_on_owner_thread(self):
        if sys.platform != "win32":
            saved, self._saved = self._saved, {}
            pend = getattr(self, "_pending", {})
            if saved or pend:
                self._pending = _restore_apps({**pend,
                                               **{a: o for a, (_v, o) in saved.items()}})
            return
        saved, self._saved = self._saved, {}
        for vol, orig in saved.values():
            try:
                vol.SetMasterVolume(orig, None)
            except Exception:  # noqa: BLE001 — the app closed meanwhile
                pass

    def _run(self):
        if sys.platform != "win32":
            comtypes = None
        else:
            import comtypes
            comtypes.CoInitialize()
        try:
            while not self._stop.is_set():
                time.sleep(POLL)
                try:
                    speaking = bool(self.enabled and self.is_speaking())
                except Exception:  # noqa: BLE001
                    speaking = False
                if speaking:
                    self._quiet_since = None
                    self.duck()
                elif getattr(self, "_pending", None) and not self._saved \
                        and time.monotonic() >= self._next_check:
                    self._next_check = time.monotonic() + 2.0
                    self._restore_on_owner_thread()
                elif self._saved:
                    if self._quiet_since is None:
                        self._quiet_since = time.monotonic()
                    elif time.monotonic() - self._quiet_since >= RELEASE_DELAY:
                        self._restore_on_owner_thread()
                        self._quiet_since = None
        finally:
            self._restore_on_owner_thread()
            if comtypes is not None:
                comtypes.CoUninitialize()


# ---- Linux (2026-11-22 port): PipeWire/PulseAudio streams via pactl --------

class _PaVol:
    """pycaw SimpleAudioVolume's two methods over one sink-input."""

    def __init__(self, index: int, level: float, app: str = ""):
        self.index, self.level, self.app = index, level, app

    def GetMasterVolume(self) -> float:  # noqa: N802 — pycaw's name
        return self.level

    def SetMasterVolume(self, v: float, _ctx=None) -> None:  # noqa: N802
        import plat_linux
        self.level = max(0.0, min(1.5, float(v)))
        plat_linux.ok(["pactl", "set-sink-input-volume", str(self.index),
                       f"{int(round(self.level * 100))}%"])


def _pa_sessions():
    import json
    import plat_linux
    out = plat_linux.run(["pactl", "-f", "json", "list", "sink-inputs"])
    try:
        items = json.loads(out) if out else []
    except ValueError:
        items = []
    me = os.getpid()
    for it in items:
        pr = it.get("properties", {})
        try:
            pid = int(pr.get("application.process.id") or 0)
        except ValueError:
            pid = 0
        # Our own voice: PortAudio's ALSA plugin streams carry no process id,
        # only "PipeWire ALSA [python3.13]" — never duck those (it ducked
        # its own voice to 25%, 2026-11-22).
        app = str(pr.get("application.name", "")).lower()
        if pid == me or (not pid and "python" in app):
            continue
        try:
            level = float(next(iter(it["volume"].values()))["value_percent"].rstrip("%")) / 100
        except (KeyError, StopIteration, ValueError, AttributeError):
            continue
        # key by stream index: one app can play several streams
        yield 10_000_000 + int(it["index"]), _PaVol(int(it["index"]), level,
                                                    str(pr.get("application.name", "")))


def _save_state(levels: dict) -> None:
    import json
    try:
        if levels:
            with open(_STATE, "w", encoding="utf-8") as f:
                json.dump(levels, f)
        elif os.path.exists(_STATE):
            os.remove(_STATE)
    except OSError:
        pass


def _restore_apps(levels: dict) -> dict:
    """Every live stream of each app back to its pre-duck level. Returns the
    apps that had no live stream (still owed a restore), also kept on disk."""
    done = set()
    try:
        for _key, vol in _pa_sessions():
            if vol.app in levels:
                vol.SetMasterVolume(levels[vol.app], None)
                done.add(vol.app)
    except Exception as e:  # noqa: BLE001
        print(f"[duck] restore {type(e).__name__}: {str(e)[:100]}")
    left = {a: o for a, o in levels.items() if a not in done}
    _save_state(left)
    return left


def recover() -> dict:
    """Undo a duck a crash/kill left behind (called at start). Returns the
    apps with no live stream yet, still owed their level."""
    import json
    if sys.platform == "win32" or not os.path.exists(_STATE):
        return {}
    try:
        with open(_STATE, encoding="utf-8") as f:
            levels = {str(k): float(v) for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        levels = {}
    return _restore_apps(levels)

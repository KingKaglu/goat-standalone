"""Linux stand-ins for the Windows calls GOAT/Aeon makes (2026-11-22 Linux port).

Every function here is the Linux half of a `sys.platform == "win32"` branch
somewhere else; the Windows code stays where it was. Each one degrades to a
quiet failure (None / False / "") when its tool is missing, so one absent
package never takes the app down. Tools come from apt (see SETUP-linux.md):
wpctl/pactl (PipeWire/PulseAudio), playerctl (MPRIS), notify-send, xdg-open,
loginctl, gsettings, gdbus, ydotool, wl-clipboard, tesseract.

No shell=True anywhere: model-written text only ever reaches argv lists.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading

IS_LINUX = os.name == "posix"


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def run(argv: list[str], timeout: float = 5.0, input: str | None = None) -> str:
    """stdout of argv, "" on any failure (missing tool, timeout, non-zero)."""
    if not argv or not have(argv[0]):
        return ""
    try:
        r = subprocess.run(argv, capture_output=True, text=True,
                           timeout=timeout, input=input)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def ok(argv: list[str], timeout: float = 5.0) -> bool:
    if not argv or not have(argv[0]):
        return False
    try:
        return subprocess.run(argv, capture_output=True, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def spawn(argv: list[str], **kw) -> subprocess.Popen | None:
    """Detached child that outlives nothing of ours (own session)."""
    try:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True, **kw)
    except OSError:
        return None


# ---- volume (default sink) -------------------------------------------------
_SINK = "@DEFAULT_AUDIO_SINK@"


def volume() -> dict:
    """{"vol": 0-100, "muted": bool}, or Nones."""
    out = run(["wpctl", "get-volume", _SINK])
    m = re.search(r"Volume:\s*([\d.]+)", out)
    if m:
        return {"vol": round(float(m.group(1)) * 100), "muted": "MUTED" in out}
    out = run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
    m = re.search(r"(\d+)%", out)
    if m:
        mute = run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
        return {"vol": int(m.group(1)), "muted": "yes" in mute}
    return {"vol": None, "muted": None}


def set_volume(pct: int) -> dict:
    pct = max(0, min(100, int(pct)))
    if not ok(["wpctl", "set-volume", _SINK, f"{pct / 100:.2f}"]):
        ok(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"])
    if pct > 0 and volume().get("muted"):
        set_mute(False)
    return volume()


def set_mute(on: bool | None = None) -> dict:
    arg = "toggle" if on is None else ("1" if on else "0")
    if not ok(["wpctl", "set-mute", _SINK, arg]):
        ok(["pactl", "set-sink-mute", "@DEFAULT_SINK@", arg])
    return volume()


def app_volume(name_part: str, scale: float | None = None) -> list[float]:
    """Per-app stream volume (music ducking). Returns current levels of the
    matching streams; with `scale` set, sets them to that 0-1 level first."""
    out = run(["pactl", "-f", "json", "list", "sink-inputs"])
    levels = []
    if not out:
        return levels
    import json
    try:
        items = json.loads(out)
    except ValueError:
        return levels
    want = name_part.lower()
    for it in items:
        props = it.get("properties", {})
        label = " ".join(str(props.get(k, "")) for k in
                         ("application.name", "application.process.binary",
                          "media.name")).lower()
        if want not in label:
            continue
        if scale is not None:
            ok(["pactl", "set-sink-input-volume", str(it["index"]),
                f"{int(max(0.0, min(1.5, scale)) * 100)}%"])
        try:
            v = next(iter(it.get("volume", {}).values()))["value_percent"]
            levels.append(float(v.rstrip("%")) / 100)
        except (StopIteration, KeyError, ValueError, AttributeError):
            pass
    return levels


# ---- now playing (MPRIS through playerctl) ---------------------------------
def media() -> dict | None:
    out = run(["playerctl", "metadata", "--format",
               "{{playerName}}\t{{status}}\t{{title}}\t{{artist}}"], timeout=3)
    if not out.strip():
        return None
    parts = (out.strip().splitlines()[0].split("\t") + ["", "", "", ""])[:4]
    app, status, title, artist = parts
    return {"app": app[:1].upper() + app[1:], "title": title[:120],
            "artist": artist[:80], "playing": status == "Playing"}


def media_key(action: str) -> bool:
    """play_pause | next | previous | stop."""
    cmd = {"play_pause": "play-pause", "playpause": "play-pause",
           "next": "next", "previous": "previous", "prev": "previous",
           "stop": "stop", "play": "play", "pause": "pause"}.get(action, action)
    return ok(["playerctl", cmd])


# ---- brightness (laptop panel) ---------------------------------------------
def _backlight() -> str | None:
    base = "/sys/class/backlight"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    return os.path.join(base, names[0]) if names else None


def brightness() -> int | None:
    d = _backlight()
    if not d:
        return None
    try:
        cur = int(open(os.path.join(d, "brightness")).read())
        top = int(open(os.path.join(d, "max_brightness")).read())
        return round(cur * 100 / top) if top else None
    except (OSError, ValueError):
        return None


def set_brightness(pct: int) -> int:
    pct = max(0, min(100, int(pct)))
    if have("brightnessctl"):
        ok(["brightnessctl", "set", f"{pct}%"])
    else:  # GNOME's settings daemon owns the panel without root
        ok(["gdbus", "call", "--session", "--dest", "org.gnome.SettingsDaemon.Power",
            "--object-path", "/org/gnome/SettingsDaemon/Power", "--method",
            "org.freedesktop.DBus.Properties.Set", "org.gnome.SettingsDaemon.Power.Screen",
            "Brightness", f"<int32 {pct}>"])
    return pct


# ---- desktop odds and ends -------------------------------------------------
def notify(title: str, body: str = "", icon: str | None = None) -> bool:
    argv = ["notify-send", "--app-name=Aeon"]
    if icon:
        argv += ["--icon", icon]
    return ok(argv + ["--", title[:200], body[:1000]])


def launch(argv: list[str]) -> bool:
    """Start an app FOR HIM: in its own systemd scope, outside aeon.service's
    cgroup, so restarting or stopping Aeon never closes what it opened
    (Windows: the job's SILENT_BREAKAWAY_OK)."""
    if have("systemd-run"):
        return spawn(["systemd-run", "--user", "--scope", "--quiet", "--collect",
                      "--", *argv]) is not None
    return spawn(argv) is not None


def open_path(target: str) -> bool:
    """What os.startfile does: open with the user's default handler."""
    for argv in (["xdg-open", target], ["gio", "open", target]):
        if have(argv[0]):
            return launch(argv)
    return False


def lock_screen() -> bool:
    return ok(["loginctl", "lock-session"]) or ok(
        ["xdg-screensaver", "lock"])


def set_dark(dark: bool) -> bool:
    return ok(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme",
               "prefer-dark" if dark else "default"])


def idle_seconds() -> float | None:
    """Seconds since the last keyboard/mouse input (Mutter idle monitor)."""
    out = run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor",
               "--object-path", "/org/gnome/Mutter/IdleMonitor/Core", "--method",
               "org.gnome.Mutter.IdleMonitor.GetIdletime"], timeout=2)
    m = re.search(r"(\d+)", out)
    return int(m.group(1)) / 1000.0 if m else None


_inhibit: subprocess.Popen | None = None
_inhibit_lock = threading.Lock()


def keep_awake(on: bool = True) -> bool:
    """SetThreadExecutionState(ES_CONTINUOUS|ES_SYSTEM_REQUIRED): hold a
    systemd-inhibit child for as long as we want the machine up."""
    global _inhibit
    with _inhibit_lock:
        if not on:
            if _inhibit and _inhibit.poll() is None:
                _inhibit.terminate()
            _inhibit = None
            return True
        if _inhibit and _inhibit.poll() is None:
            return True
        if not have("systemd-inhibit"):
            return False
        _inhibit = spawn(["systemd-inhibit", "--what=sleep:idle", "--who=Aeon",
                          "--why=Assistant listening", "--mode=block",
                          "sleep", "infinity"])
        return _inhibit is not None


def battery() -> dict | None:
    try:
        import psutil
        b = psutil.sensors_battery()
    except Exception:  # noqa: BLE001
        return None
    if b is None:
        return None
    return {"percent": int(b.percent), "plugged": bool(b.power_plugged)}


def known_folder(name: str) -> str:
    """Desktop / Downloads / Documents ... through xdg-user-dir."""
    out = run(["xdg-user-dir", name.upper()]).strip()
    return out or os.path.join(os.path.expanduser("~"), name.capitalize())


# ---- clipboard (Wayland first, X11 after) ----------------------------------
def clip_set(text: str) -> bool:
    for argv in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if have(argv[0]):
            try:
                p = subprocess.Popen(argv, stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
                p.communicate(text.encode("utf-8"), timeout=3)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def clip_get() -> str:
    return run(["wl-paste", "--no-newline"]) or run(
        ["xclip", "-selection", "clipboard", "-o"])


def wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or \
        os.environ.get("XDG_SESSION_TYPE") == "wayland"


def _browse(url, new=0, autoraise=True) -> bool:
    return open_path(url)


def route_webbrowser() -> None:
    """webbrowser.open -> open_path: Python's webbrowser starts the browser
    inside aeon.service's cgroup with our stdout (2026-11-22: Chrome's zygote
    errors in goat-app.log), so a browser Aeon started would die with Aeon's
    restart. Through xdg-open in its own scope it outlives us, silently."""
    import webbrowser
    webbrowser.open = _browse

"""Just enough AT-SPI (the Linux accessibility tree) over plain D-Bus.

The Linux half of Windows UI Automation for GOAT/Aeon (2026-11-22 Linux
port): list the desktop's top-level windows, tell which one is active, and
find a clickable control by its accessible name and press it. Pure Python on
jeepney, so it needs no PyGObject build in the venv.

Roles are compared by name (GetRoleName), never by enum number, so a new
AT-SPI release that inserts a role can't shift what we match.

On Wayland the screen coordinates an app reports are often window-relative
or zero, so callers should prefer press() (the control's own action) over
moving the mouse to its centre.
"""
from __future__ import annotations

import threading
import time

ACC = "org.a11y.atspi.Accessible"
COMP = "org.a11y.atspi.Component"
ACT = "org.a11y.atspi.Action"
ROOT = ("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root")

# AtspiStateType bit positions
S_ACTIVE, S_ICONIFIED, S_SENSITIVE, S_SHOWING, S_VISIBLE = 1, 15, 24, 25, 30

CLICKABLE = {"push button", "button", "toggle button", "link", "menu item",
             "check menu item", "radio menu item", "page tab", "list item",
             "check box", "radio button", "combo box", "tree item", "table cell",
             "image", "menu", "icon", "split button"}
TOP = {"frame", "window", "dialog", "alert", "file chooser"}

_conn = None
_lock = threading.RLock()


class Unavailable(RuntimeError):
    pass


def _connection():
    global _conn
    if _conn is None:
        try:
            from jeepney import DBusAddress, new_method_call
            from jeepney.io.blocking import open_dbus_connection
        except ImportError as e:
            raise Unavailable("jeepney missing") from e
        with open_dbus_connection(bus="SESSION") as s:
            addr = DBusAddress("/org/a11y/bus", bus_name="org.a11y.Bus",
                               interface="org.a11y.Bus")
            reply = s.send_and_get_reply(new_method_call(addr, "GetAddress"),
                                         timeout=2)
        _conn = open_dbus_connection(reply.body[0])
    return _conn


def _call(ref, iface, method, sig=None, body=(), timeout=1.5):
    from jeepney import DBusAddress, new_method_call
    from jeepney.low_level import MessageType
    with _lock:
        msg = new_method_call(DBusAddress(ref[1], bus_name=ref[0], interface=iface),
                              method, sig, body)
        try:
            reply = _connection().send_and_get_reply(msg, timeout=timeout)
        except Exception as e:  # noqa: BLE001 — app gone, hung, or bus down
            raise Unavailable(str(e)) from e
    if reply.header.message_type == MessageType.error:
        raise Unavailable(str(reply.body))
    return reply.body


def _prop(ref, iface, name):
    v = _call(ref, "org.freedesktop.DBus.Properties", "Get", "ss", (iface, name))[0]
    return v[1] if isinstance(v, tuple) else v


def name(ref) -> str:
    try:
        return str(_prop(ref, ACC, "Name") or "")
    except Unavailable:
        return ""


def role(ref) -> str:
    try:
        return str(_call(ref, ACC, "GetRoleName")[0])
    except Unavailable:
        return ""


def children(ref) -> list:
    try:
        return [tuple(c) for c in _call(ref, ACC, "GetChildren")[0]]
    except Unavailable:
        return []


def states(ref) -> set[int]:
    try:
        words = _call(ref, ACC, "GetState")[0]
    except Unavailable:
        return set()
    out = set()
    for i, w in enumerate(words):
        for b in range(32):
            if w >> b & 1:
                out.add(i * 32 + b)
    return out


def pid(ref) -> int:
    try:
        return int(_call(("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                         "org.freedesktop.DBus", "GetConnectionUnixProcessID",
                         "s", (ref[0],))[0])
    except Unavailable:
        return 0


def extents(ref) -> tuple[int, int, int, int]:
    """(x, y, w, h) in screen pixels when the toolkit knows them."""
    try:
        x, y, w, h = _call(ref, COMP, "GetExtents", "u", (0,))[0]
        return int(x), int(y), int(w), int(h)
    except Unavailable:
        return 0, 0, 0, 0


def press(ref) -> bool:
    """Run the control's first action (click / press / jump / activate)."""
    try:
        n = int(_prop(ref, ACT, "NActions"))
    except Unavailable:
        return False
    if n <= 0:
        return False
    try:
        return bool(_call(ref, ACT, "DoAction", "i", (0,))[0])
    except Unavailable:
        return False


def focus(ref) -> bool:
    try:
        return bool(_call(ref, COMP, "GrabFocus")[0])
    except Unavailable:
        return False


def available() -> bool:
    try:
        _connection()
        return True
    except Exception:  # noqa: BLE001
        return False


def windows() -> list[dict]:
    """Top-level windows of every accessible app, active one flagged."""
    out = []
    import os
    me = os.getpid()
    for app in children(ROOT):
        # Never query our own process: Qt answers AT-SPI on its GUI thread,
        # so asking ourselves from it (or while it waits) blocks until timeout.
        app_pid = pid(app)
        if app_pid == me:
            continue
        app_name = name(app)
        for win in children(app):
            r = role(win)
            if r not in TOP:
                continue
            st = states(win)
            x, y, w, h = extents(win)
            out.append({"ref": win, "title": name(win), "app": app_name,
                        "pid": app_pid, "role": r, "active": S_ACTIVE in st,
                        "minimized": S_ICONIFIED in st,
                        "left": x, "top": y, "width": w, "height": h})
    return out


def active() -> dict | None:
    for w in windows():
        if w["active"]:
            return w
    return None


def find(root, want_score, timeout: float = 2.5, limit: int = 4000):
    """Best clickable descendant by want_score(name) -> int (0 = no match).
    Breadth-first, skips hidden subtrees, gives up at timeout/limit."""
    t0 = time.monotonic()
    best, best_sc, seen = None, 0, 0
    queue = list(children(root))
    while queue and seen < limit and time.monotonic() - t0 < timeout:
        ref = queue.pop(0)
        seen += 1
        st = states(ref)
        if st and S_SHOWING not in st:
            continue
        r = role(ref)
        if r in CLICKABLE:
            nm = name(ref)
            sc = want_score(nm)
            if sc > best_sc:
                best, best_sc = {"ref": ref, "name": nm.strip(), "role": r}, sc
                if sc >= 100:
                    break
        queue.extend(children(ref))
    if best:
        x, y, w, h = extents(best["ref"])
        best.update(x=x + w // 2, y=y + h // 2, has_xy=w > 1 and h > 1)
    return best

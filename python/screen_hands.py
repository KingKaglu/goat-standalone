"""GOAT's eyes and hands on the screen: picks the half for this OS.

screen_hands_win.py  — Win32 SendInput, mss/GDI capture, EnumWindows.
screen_hands_linux.py — ydotool input, portal/mss capture, AT-SPI windows
                        (2026-11-22 Linux port).

Both export the same functions; this module *becomes* the chosen one, so
`import screen_hands` callers (and tests that monkeypatch it) see one module.
"""
import sys

if sys.platform == "win32":
    import screen_hands_win as _impl
else:
    import screen_hands_linux as _impl

if __name__ == "__main__":
    raise SystemExit(_impl._cli(sys.argv[1:]) if hasattr(_impl, "_cli") else 2)
sys.modules[__name__] = _impl

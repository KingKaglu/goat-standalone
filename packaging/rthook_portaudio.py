# PyInstaller runtime hook (Linux): sounddevice finds PortAudio only through
# ctypes.util.find_library. Prefer the system's libportaudio (best PipeWire /
# Pulse support); if the machine has none, use the copy bundled with Aeon.
import ctypes.util
import os
import sys

if sys.platform.startswith("linux"):
    _orig_find_library = ctypes.util.find_library

    def _aeon_find_library(name):
        found = _orig_find_library(name)
        if found is None and name == "portaudio":
            p = os.path.join(getattr(sys, "_MEIPASS", ""), "libportaudio.so.2")
            if os.path.exists(p):
                return p
        return found

    ctypes.util.find_library = _aeon_find_library

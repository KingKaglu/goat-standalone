"""Aeon's human face — a realistic 3D head in place of the orb.

His ask (2026-11-25): "a human avatar instead of this sphere in the middle.
Realistic, 3D and talks while you speak". The head is three.js's facecap
model (a scanned human face with the 52 ARKit blendshapes), rendered with
WebGL in a QWebEngineView over the home presence. The mouth, jaw, brows,
eyes and head move from `audio.out_level` and Aeon's state, the same feed the
floating avatar uses: `FaceView.feed(level, state)`.

Files: python/avatar3d/ (index.html, three.js r170 vendored, facecap.glb),
served from 127.0.0.1 on a free port (module scripts don't load from file://).

  GOAT_AVATAR_STYLE=human   (default) the head replaces the home orb
  GOAT_AVATAR_STYLE=sphere  keep the orb

Run alone: `.venv/bin/python python/avatar_human.py [out.png]` — demo talk,
saves a frame to out.png if given.
"""
from __future__ import annotations

import functools
import json
import http.server
import os
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(_HERE, "avatar3d")
_server = {"port": 0}


def wanted() -> bool:
    return (os.environ.get("GOAT_AVATAR_STYLE", "human").lower() == "human"
            and os.path.exists(os.path.join(ROOT, os.environ.get("GOAT_AVATAR_MODEL", "woman.glb"))))


class _Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".wasm": "application/wasm",
                      ".glb": "model/gltf-binary"}

    def log_message(self, *a):
        pass


def serve() -> int:
    """Start (once) a loopback-only static server for avatar3d/; return port."""
    if not _server["port"]:
        h = functools.partial(_Quiet, directory=ROOT)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True,
                         name="avatar-http").start()
        _server["port"] = srv.server_address[1]
    return _server["port"]


def make_view(parent=None, demo: bool = False, model: str = ""):
    """A transparent QWebEngineView showing the head, with .feed()."""
    from PySide6.QtCore import Qt
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtWebEngineWidgets import QWebEngineView

    class FaceView(QWebEngineView):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.page().setBackgroundColor(QColor(0, 0, 0, 0))
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setContextMenuPolicy(Qt.NoContextMenu)
            self._last = (None, None)
            model_ = model or os.environ.get("GOAT_AVATAR_MODEL", "woman.glb")
            q = f"?model={model_}" + ("&demo=1" + os.environ.get("AEON_DEMO_Q", "") if demo else "")
            self.load(QUrl(f"http://127.0.0.1:{serve()}/index.html{q}"))

        def feed(self, level: float, state: str, bright: float = 0.0, lip: dict | None = None):
            v = (round(float(level or 0.0), 3), state or "idle", round(float(bright or 0.0), 2))
            if v == self._last and v[0] == 0.0 and not lip:
                return                      # nothing new, skip the JS hop
            self._last = v
            js = json.dumps(lip) if lip else "null"
            self.page().runJavaScript(f"window.aeon&&aeon.feed({v[0]},{v[1]!r},{v[2]},{js})")

    return FaceView(parent)


if __name__ == "__main__":
    import base64
    import sys

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    v = make_view(demo=True, model=sys.argv[2] if len(sys.argv) > 2 else "")
    v.resize(520, 640)
    v.setWindowTitle("Aeon face")
    v.show()
    out = sys.argv[1] if len(sys.argv) > 1 else ""

    def done():
        print("title:", v.title(), flush=True)
        if not out:
            return
        def save(url):
            if url and "," in url:
                open(out, "wb").write(base64.b64decode(url.split(",", 1)[1]))
                print("saved", out, flush=True)
            app.quit()
        v.page().runJavaScript("aeon.snap()", 0, save)

    QTimer.singleShot(7000, done)
    sys.exit(app.exec())

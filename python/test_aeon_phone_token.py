"""Phone client token, per install (release self-test 5).

  * a fresh install makes its own token + self-signed cert in <data>/.phone
  * that token logs in over HTTPS; a wrong one is refused
  * "New phone token" (rotate): the old token is refused at once, the new works
  * two installs never share a token

Starts the real PhoneServer (app mode, throwaway data dir, free port). No
network beyond 127.0.0.1, no API cost.
"""
from __future__ import annotations

import asyncio
import os
import socket
import ssl
import subprocess
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="aeon-phone-")
os.environ["AEON_APP_MODE"] = "1"
os.environ["AEON_HOME"] = HOME
os.environ["GOAT_PHONE_TOKEN_MIN"] = "20"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    print(("[PASS] " if ok else "[FAIL] ") + name + (f"  — {detail}" if detail and not ok else ""),
          flush=True)
    if ok:
        passed += 1
    else:
        failed += 1


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class _FakeTts:
    on_sentence = on_cancel = None
    local_mute = False

    def cancel(self):
        pass


class _FakeApp:
    """Just what PhoneServer reads from goat_app (see test_phone_server.FakeApp)."""
    def __init__(self):
        self.tts = _FakeTts()
        self.phone_live = False
        self.busy = False
        self._say_buf = ""
        self.reply_to = "laptop"
        self.on_route = None

    def emit(self, kind, data=""):
        pass

    def _lat_start(self):
        pass


def _fake_app():
    return _FakeApp()


async def login(port: int, token: str) -> int:
    import aiohttp
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    async with aiohttp.ClientSession() as s:
        async with s.post(f"https://127.0.0.1:{port}/login", data={"k": token},
                          ssl=ctx, allow_redirects=False) as r:
            return r.status


async def main() -> int:
    import phone_server as ps
    check("phone data lives in the user data dir", ps.DIR == os.path.join(HOME, ".phone"), ps.DIR)
    ps.ensure_firewall = lambda port: None          # Windows-only, needs admin
    port = free_port()
    srv = ps.PhoneServer(_fake_app(), port=port)
    try:
        await asyncio.wait_for(srv.start(), 60)
    except Exception as e:  # noqa: BLE001
        check("phone server starts", False, f"{type(e).__name__}: {e}")
        return 1
    check("phone server starts", True)
    tok = open(os.path.join(ps.DIR, "token.txt"), encoding="utf-8").read().strip()
    check("token made on first run (26 chars)", len(tok) == ps.TOKEN_LEN)
    check("self-signed cert made on first run",
          any(f.endswith((".crt", ".pem")) for f in os.listdir(ps.DIR)), os.listdir(ps.DIR))
    st = await login(port, tok)
    check("new token logs in", st in (200, 302, 303), st)
    st = await login(port, "x" * ps.TOKEN_LEN)
    check("wrong token refused", st == 401, st)
    new = srv.rotate()
    check("rotate makes a different token", new != tok and len(new) == ps.TOKEN_LEN)
    st = await login(port, tok)
    check("old token refused after rotate", st == 401, st)
    st = await login(port, new)
    check("rotated token logs in", st in (200, 302, 303), st)
    check("rotate ended browser sessions", srv.sessions.rows() == [] or len(srv.sessions.rows()) <= 1)
    try:
        if srv._runner:
            await srv._runner.cleanup()
    except Exception:  # noqa: BLE001
        pass
    # a second install (its own data dir) gets its own token
    other = tempfile.mkdtemp(prefix="aeon-phone2-")
    code = ("import phone_server as ps; print(ps.load_token())")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         cwd=os.path.dirname(os.path.abspath(__file__)),
                         env=dict(os.environ, AEON_HOME=other)).stdout.strip().splitlines()
    tok2 = out[-1] if out else ""
    check("another install has its own token", len(tok2) == ps.TOKEN_LEN and tok2 not in (tok, new),
          tok2[:4])
    return 0


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        import shutil
        shutil.rmtree(HOME, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)

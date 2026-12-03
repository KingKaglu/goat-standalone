"""Phone client smoke test: real HTTPS + WebSocket against a fake GOAT.
Run: py -3.13 test_phone_server.py"""
import asyncio
import time
import json
import os
import ssl
import sys
import tempfile

import numpy as np

import phone_server as ps

PORT = 8798
fails = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


class FakeTts:
    def __init__(self):
        self.on_sentence = self.on_cancel = None
        self.local_mute = False
        self.cancelled = 0

    def cancel(self):
        self.cancelled += 1
        if self.on_cancel:
            self.on_cancel()


class FakeApp:
    def __init__(self):
        self.tts = FakeTts()
        self.phone_live = False
        self._say_buf = ""
        self.texts, self.audio, self.events = [], [], []
        self.busy = False
        self.cuts = 0
        self._exchanges = [("what's up", "Not much."), ("[warm-up] x", "OK")]
        self.reply_to = "laptop"
        self.on_route = None

    def _route(self, origin):          # same contract as GoatApp._route
        self.reply_to = "phone" if origin == "phone" else "laptop"
        if self.on_route:
            self.on_route()

    def emit(self, kind, data=""):
        self.events.append((kind, data))

    def submit_text(self, text, origin="laptop"):
        self._route(origin)
        self.texts.append(text)
        self.emit("you", text)

    def _lat_start(self):
        pass

    async def _handle_utterance(self, audio, rt=None, gap=None, source="laptop"):
        assert source == "phone"   # the voice lock keeps a print per mic
        self.audio.append(audio)
        self.cut_ins = getattr(self, "cut_ins", []) + [getattr(self, "_cut_in", None)]

    async def _cut_turn(self, then):
        self.cuts += 1
        self.busy = False


async def recv(ws, kind, skip=("vitals", "snapshot", "route", "idle")):
    """Next JSON message, stepping over the periodic/catch-up ones."""
    while True:
        m = await asyncio.wait_for(ws.receive(), 5)
        if m.type != 1:            # binary
            return m
        d = json.loads(m.data)
        if d.get("type") == kind or d.get("type") not in skip:
            return d


async def ws_refused(s, url, sslc, origin=None):
    import aiohttp
    try:
        async with s.ws_connect(url, ssl=sslc, origin=origin):
            return False
    except aiohttp.WSServerHandshakeError as e:
        return e.status == 403


async def main():
    import aiohttp
    check("tailnet allowed", ps.allowed_remote("100.101.2.3"))
    check("LAN allowed", ps.allowed_remote("192.168.8.20"))
    check("internet refused", not ps.allowed_remote("8.8.8.8"))
    check("garbage refused", not ps.allowed_remote("nope"))

    app = FakeApp()
    ps.VITALS_S = 0.3
    ps.ts_cert = lambda: None   # never touch the real tailnet from a test
    ps._read_pref = lambda: "auto"     # nor his saved voice setting
    ps._write_pref = lambda v: None
    # nor the real .phone/url.txt: the APK build bakes its address from it
    # (2026-10-18: a test run left port 8798 + a fake ts name in there)
    ps.PhoneServer._write_urls = lambda self: None
    # nor his real login token (2026-11-06: load_token now REPLACES a short
    # token file, so a test reading the real one would rotate it)
    # ...and nothing in his real .phone/ at all (sessions, pairing codes,
    # certificates go to a throwaway folder)
    ps.DIR = tempfile.mkdtemp()
    real_load_token, srv_retired = ps.load_token, ps._retired
    ps.load_token = lambda: "testtokentesttokentesttokn"
    ps._retired = lambda: set()
    srv = ps.PhoneServer(app, port=PORT)
    # A fake view of the laptop's networks (2026-11-06 audit S4): his home
    # Wi-Fi is "Public" in Windows but trusted by name; a cafe isn't.
    import ipaddress as _ip
    fake_nets = [(_ip.ip_network("192.168.8.0/24"), "Wi-Fi", "HOME", "Public"),
                 (_ip.ip_network("10.1.0.0/16"), "Wi-Fi 2", "CAFE", "Public"),
                 (_ip.ip_network("172.20.0.0/16"), "Ethernet", "OFFICE", "Private")]
    srv._lan = ps.LanGate(os.path.join(ps.DIR, "lan.json"), probe=lambda: fake_nets)
    ps.trust_lan(["HOME"])
    urls = await srv.start()
    check("server up with LAN url", any("192.168." in u or "10." in u for u in urls))
    base = f"https://127.0.0.1:{PORT}"
    sslc = ssl.create_default_context()
    sslc.check_hostname = False
    sslc.verify_mode = ssl.CERT_NONE
    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(cookie_jar=jar) as s:
        async with s.get(base + "/", ssl=sslc) as r:
            body = await r.text()
            check("no cookie -> login page", "login token" in body)
        check("ws without login refused", await ws_refused(s, base + "/ws", sslc))
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
        async with s.post(base + "/login", data={"k": "wrongtoken1"}, ssl=sslc) as r:
            check("wrong token refused", r.status == 401)
        async with s.post(base + "/login", data={"k": srv.token.upper()},
                          ssl=sslc) as r:
            body = await r.text()
            check("right token -> app page", r.status == 200 and 'id="orb"' in body)
        sid = next((c.value for c in s.cookie_jar if c.key == "goat_k"), "")
        check("browser gets a session id, not the master token",
              len(sid) >= 40 and sid != srv.token and srv.sessions.valid(sid))
        async with s.ws_connect(base + "/ws", ssl=sslc,
                                origin=f"https://127.0.0.1:{PORT}") as ws:
            m = json.loads((await ws.receive()).data)
            check("ws connected", m.get("type") == "status")
            m = await recv(ws, "snapshot")
            check("snapshot on connect, warm-up hidden",
                  m["type"] == "snapshot" and m["history"] == [["what's up", "Not much."]])
            await ws.send_str(json.dumps({"type": "live", "on": True}))
            for _ in range(40):   # poll, not a fixed 0.1 s: flaky on a loaded machine
                await asyncio.sleep(0.05)
                if app.phone_live and app.tts.local_mute:
                    break
            check("live -> laptop mic+speaker off",
                  app.phone_live and app.tts.local_mute)
            await ws.send_str(json.dumps({"type": "text", "text": "hello goat"}))
            m = await recv(ws, "you")
            check("typed text reaches Aeon and echoes",
                  app.texts == ["hello goat"] and m == {"type": "you", "text": "hello goat"})
            pcm = (np.sin(np.arange(16000) / 5) * 8000).astype("<i2").tobytes()
            await ws.send_bytes(pcm)
            await asyncio.sleep(0.2)
            check("phone audio reaches the ear",
                  len(app.audio) == 1 and len(app.audio[0]) == 16000)
            # A clip that produces no message (junk/silence) must hand the
            # phone back to "listening" instead of leaving it on "thinking".
            m = await recv(ws, "idle")
            check("clip with no message -> phone told to go idle",
                  m == {"type": "idle"})
            # Barge-in (2026-10-18): the page paused my voice for him; his next
            # clip is a cut-in carrying what he'd heard, and when it yields no
            # message the page is told to carry on.
            await ws.send_str(json.dumps({"type": "barge", "heard": "Tori was a keeper."}))
            await asyncio.sleep(0.1)
            srv._voice_end = time.time() + 30      # my voice "still playing"
            await ws.send_bytes(pcm)
            m = await recv(ws, "idle")
            check("cut-in clip reaches the ear with what he heard",
                  len(app.audio) == 2 and app.cut_ins[-1] is not None
                  and app.cut_ins[-1][1] == "Tori was a keeper.")
            check("cut-in mark cleared after the clip",
                  getattr(app, "_cut_in", None) is None and srv._barge is None)
            check("cut-in with no message -> page carries on (idle)",
                  m == {"type": "idle"})
            async with s.post(base + "/phone/utt", data=pcm,
                              headers={"X-Barge": "1"}, ssl=sslc) as r:
                check("bubble cut-in POST accepted", r.status == 200)
            await recv(ws, "idle")
            check("bubble cut-in skips the echo-overlap drop",
                  len(app.audio) == 3 and app.cut_ins[-1] is not None)
            srv._voice_end = 0.0
            app.tts.on_sentence("Hi there.", np.zeros(800, dtype=np.float32) + 0.25)
            m = await recv(ws, "say")
            b = await recv(ws, "-")
            check("Aeon's sentence arrives as text then audio",
                  m["type"] == "say" and m["text"] == "Hi there."
                  and len(b.data) == 1600)
            # One device speaks, never both.
            await ws.send_str(json.dumps({"type": "live", "on": False}))
            await asyncio.sleep(0.1)
            check("mic off, last input phone -> laptop stays silent",
                  not app.phone_live and app.tts.local_mute)
            app._route("laptop")       # he talks/types on the laptop
            check("laptop input -> laptop speaks", not app.tts.local_mute)
            app.tts.on_sentence("Laptop reply.", np.zeros(800, dtype=np.float32) + 0.25)
            m = await recv(ws, "say")
            app.emit("status", "marker")
            nxt = await recv(ws, "status")
            check("laptop turn -> phone gets text, no audio",
                  m["text"] == "Laptop reply." and m["audio"] is False
                  and not isinstance(nxt, aiohttp.WSMessage)
                  and nxt.get("text") == "marker")
            await ws.send_str(json.dumps({"type": "text", "text": "typed on phone"}))
            await recv(ws, "you")
            check("phone typing -> laptop silent again",
                  app.reply_to == "phone" and app.tts.local_mute)
            app.tts.on_sentence("Phone reply.", np.zeros(800, dtype=np.float32) + 0.25)
            m = await recv(ws, "say")
            b = await recv(ws, "-")
            check("phone turn -> phone gets audio",
                  m["audio"] is True and len(b.data) == 1600)
            # The Control tab can pin the voice; the phone hears where it went.
            async with s.post(base + "/act", json={"a": "speaks", "v": "laptop"},
                              ssl=sslc) as r:
                j = await r.json()
            m = await recv(ws, "route", skip=("vitals",))
            check("pin to laptop -> laptop speaks, phone told",
                  j["speaks"] == "laptop" and not app.tts.local_mute
                  and m == {"type": "route", "speaks": "laptop", "pref": "laptop"})
            app.tts.speaking = lambda: True
            n0 = len(app.audio)
            await ws.send_bytes(pcm)
            await asyncio.sleep(0.2)
            check("pinned to laptop mid-sentence -> phone mic echo dropped",
                  len(app.audio) == n0)
            app.tts.speaking = lambda: False
            async with s.post(base + "/act", json={"a": "speaks", "v": "auto"},
                              ssl=sslc) as r:
                j = await r.json()
            check("back to auto -> follows the last device (phone)",
                  j["speaks"] == "phone" and app.tts.local_mute)
            async with s.post(base + "/act", json={"a": "speaks", "v": "both"},
                              ssl=sslc) as r:
                check("bad voice setting refused", (await r.json())["ok"] is False)
            async with s.get(base + "/ctl", ssl=sslc) as r:
                j = await r.json()
            check("/ctl carries volume, windows and route",
                  "vol" in j and isinstance(j.get("windows"), list)
                  and j["speaks"] == "phone" and j["pref"] == "auto")
            async with s.post(base + "/act", json={"a": "key", "k": "alt+f4"},
                              ssl=sslc) as r:
                check("remote can't send Alt+F4", (await r.json())["ok"] is False)
            # Two pages open: only the one he used gets the voice.
            async with s.ws_connect(base + "/ws", ssl=sslc,
                                    origin=f"https://127.0.0.1:{PORT}") as ws2:
                while (await recv(ws2, "snapshot")).get("type") != "snapshot":
                    pass
                app.tts.on_sentence("Only you.", np.zeros(800, dtype=np.float32) + 0.25)
                m1 = await recv(ws, "say")
                b1 = await recv(ws, "-")
                m2 = await recv(ws2, "say", skip=("vitals", "route", "status"))
                check("second page gets the words, not the voice",
                      m1["audio"] is True and len(b1.data) == 1600
                      and m2["audio"] is False)
            await ws.send_str(json.dumps({"type": "cut"}))
            m = await recv(ws, "cancel")
            check("tap-to-stop cancels the voice",
                  app.tts.cancelled == 1 and m["type"] == "cancel"
                  and app.cuts == 0)
            app.emit("brain", "Opus 5.5|deep|high")
            m = await recv(ws, "brain")
            check("brain pick mirrored", m == {"type": "brain", "model": "Opus 5.5",
                                               "tier": "deep", "effort": "high"})
            app.busy = True
            app.emit("work_start", "Opus 5.5|fix the phone page")
            m = await recv(ws, "work")
            check("work start mirrored", m["ev"] == "start"
                  and m["task"]["text"] == "fix the phone page")
            app.emit("work_tool", "Read phone.html")
            m = await recv(ws, "work")
            check("work step mirrored", m["ev"] == "step" and m["step"][0] == "Read phone.html")
            app.emit("work_think", "Looking at ")
            app.emit("work_think", "the page.")
            m = await recv(ws, "work")
            check("thinking coalesced", m["ev"] == "think" and m["text"] == "Looking at the page.")
            app.emit("work_ctx", "21000|44000")
            m = await recv(ws, "ctx")
            check("context mirrored", m["used"] == 21000 and m["trim"] == 44000)
            m = await recv(ws, "vitals", skip=("snapshot",))
            check("vitals arrive", m["type"] == "vitals" and "ram" in m and "cpu" in m)
            await ws.send_str(json.dumps({"type": "cut"}))
            await asyncio.sleep(0.1)
            check("phone Stop cuts the running turn", app.cuts == 1)
            app.emit("work_done", "")
            m = await recv(ws, "work", skip=("vitals", "cancel"))
            check("work done mirrored", m["ev"] == "done" and len(srv.done_tasks) == 1)
        async with s.get(base + "/screen", ssl=sslc) as r:
            data = await r.read()
            check("fresh screen capture is a jpeg", r.status == 200 and data[:2] == bytes([255, 216]))
        async with s.get(base + "/screen?w=640&q=50", ssl=sslc) as r:
            small = await r.read()
            check("sized capture is smaller", r.status == 200 and len(small) < len(data))
        await asyncio.sleep(0.2)
        check("phone gone -> laptop mic back", not app.phone_live and not app.tts.local_mute)
        check("foreign origin refused", await ws_refused(
            s, base + "/ws", sslc, origin="https://evil.example"))
    async with aiohttp.ClientSession() as s:
        async with s.get(base + "/screen", ssl=sslc) as r:
            check("screen without login refused", r.status == 403)
        # Installable app: Chrome wants PNG icons, a service worker, a manifest.
        async with s.get(base + "/manifest.json", ssl=sslc) as r:
            man = await r.json(content_type=None)
            sizes = {i["sizes"] for i in man["icons"] if i["type"] == "image/png"}
            check("manifest has 192+512 PNG icons and an id",
                  {"192x192", "512x512"} <= sizes and man.get("id") == "/")
        for path in ("/icon-192.png", "/icon-512.png", "/icon-512-maskable.png"):
            async with s.get(base + path, ssl=sslc) as r:
                data = await r.read()
                check(f"{path} is a PNG", r.status == 200 and data[:4] == b"\x89PNG")
        async with s.get(base + "/icon-64.png", ssl=sslc) as r:
            check("odd icon size 404s", r.status == 404)
        async with s.get(base + "/sw.js", ssl=sslc) as r:
            body = await r.text()
            check("service worker served as JS with a fetch handler",
                  "javascript" in r.headers.get("Content-Type", "")
                  and '"fetch"' in body)

    # One rate limiter for every token check (2026-11-06 audit S2: ?k= and
    # cookies were never limited).
    srv._limit = ps.Limiter()
    srv._retired = {ps._sha("oldword")}
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
        for _ in range(8):
            async with s.get(base + "/ctl", ssl=sslc,
                             headers={"Cookie": "goat_k=oldword"}) as r:
                pass
        check("replaced token refused but never counted as a guess",
              r.status == 403 and not srv._limit.locked("127.0.0.1"))
        for i in range(ps.Limiter.PER_IP):
            async with s.get(base + f"/?k=guess{i}", ssl=sslc) as r:
                pass
        check("wrong ?k= links count", srv._limit.locked("127.0.0.1") > 0)
        async with s.get(base + "/?k=" + srv.token, ssl=sslc,
                         allow_redirects=False) as r:
            check("locked address: even the right ?k= is refused", r.status == 429)
        async with s.post(base + "/login", data={"k": srv.token}, ssl=sslc) as r:
            check("locked address: login refused", r.status == 429)
        async with s.get(base + "/goat.apk?k=" + srv.token, ssl=sslc) as r:
            check("locked address: apk refused", r.status == 401)
    srv._limit = ps.Limiter()
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
        for i in range(ps.Limiter.PER_IP):
            async with s.get(base + "/ctl", ssl=sslc,
                             headers={"Cookie": f"goat_k=guess{i}"}) as r:
                pass
        check("wrong cookies count", srv._limit.locked("127.0.0.1") > 0)
    srv._limit = ps.Limiter()
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
        async with s.get(base + "/?k=" + srv.token, ssl=sslc,
                         allow_redirects=False) as r:
            check("right ?k= logs in", r.status == 303
                  and "goat_k" in r.headers.get("Set-Cookie", ""))

    # Sessions and pairing codes (2026-11-06 audit S3).
    srv._limit = ps.Limiter()
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
        code = ps.make_pair_code()
        async with s.get(base + "/?k=" + code, ssl=sslc, allow_redirects=False) as r:
            check("pairing code logs in", r.status == 303)
        sid = next((c.value for c in s.cookie_jar if c.key == "goat_k"), "")
        async with s.get(base + "/ctl", ssl=sslc) as r:
            check("its session works", r.status == 200)
        check("a pairing code works once", not ps.take_pair_code(code))
        n = srv.sessions.clear()
        async with s.get(base + "/ctl", ssl=sslc) as r:
            check("logout-all ends it", n >= 1 and r.status == 403)
        for _ in range(8):
            async with s.get(base + "/ctl", ssl=sslc) as r:
                pass
        check("an ended session is never counted as a guess",
              not srv._limit.locked("127.0.0.1"))
    srv._limit = ps.Limiter()
    async with aiohttp.ClientSession() as s:
        async with s.get(base + "/ctl", ssl=sslc,
                         headers={"Cookie": "goat_k=" + srv.token}) as r:
            check("bubble app's master-token cookie still works", r.status == 200)
        async with s.get(base + "/goat.apk?k=" + ps.make_pair_code(), ssl=sslc) as r:
            check("pairing code opens the apk route", r.status == 404)  # not built here
    with open(os.path.join(ps.DIR, "pair.json"), "w", encoding="utf-8") as f:
        json.dump({ps._sha("abcdefghjkmn"): time.time() - 1}, f)
    check("expired pairing code refused", not ps.take_pair_code("abcdefghjkmn"))
    now = [5_000_000.0]
    spath = os.path.join(ps.DIR, "s-test.json")
    a = ps.Sessions(spath, clock=lambda: now[0])
    sid = a.new("test")
    b = ps.Sessions(spath, clock=lambda: now[0])
    check("a session is seen by another process (CLI and server)", b.valid(sid))
    check("only its hash is on disk", sid not in open(spath).read())
    now[0] += 29 * 86400
    check("29 days idle: still valid", a.valid(sid))
    now[0] += 29 * 86400
    check("used on day 29, so day 58 is still valid (sliding)", a.valid(sid))
    now[0] += 31 * 86400
    check("31 days idle: expired", not a.valid(sid))
    check("short or empty cookie is not a session", not a.valid("") and not a.valid("x" * 10))

    # Which networks may reach the server (2026-11-06 audit S4).
    check("is_lan: home address", ps.is_lan("192.168.8.20"))
    check("is_lan: tailnet and loopback are not LAN",
          not ps.is_lan("100.90.1.2") and not ps.is_lan("127.0.0.1")
          and not ps.is_lan("fd7a:115c:a1e0::5"))
    g = srv._lan
    check("trusted home Wi-Fi allowed (Public in Windows)", g.allows("192.168.8.20"))
    check("untrusted cafe Wi-Fi refused", not g.allows("10.1.2.3"))
    check("a Private network allowed", g.allows("172.20.4.5"))
    check("an address on no network of ours refused", not g.allows("192.168.99.9"))
    check("GOAT_PHONE_LAN=on lets every LAN in",
          ps.LanGate(g.path, probe=lambda: fake_nets, mode="on").allows("10.1.2.3"))
    check("GOAT_PHONE_LAN=off keeps the LAN out",
          not ps.LanGate(g.path, probe=lambda: fake_nets, mode="off").allows("192.168.8.20"))

    class _Req:
        def __init__(self, remote):
            self.remote = remote

    async def _ok(_req):
        return "handled"
    mw = srv._gate
    r = await mw(_Req("10.1.2.3"), _ok)
    check("middleware: cafe client gets 403 before any handler",
          getattr(r, "status", None) == 403)
    check("middleware: home client reaches the handler",
          await mw(_Req("192.168.8.20"), _ok) == "handled")
    check("middleware: tailnet always reaches the handler",
          await mw(_Req("100.90.1.2"), _ok) == "handled")
    check("middleware: internet refused", getattr(await mw(_Req("8.8.8.8"), _ok),
                                                  "status", None) == 403)
    real = ps._net_profiles()
    check("real network probe answers", isinstance(real, list) and all(
        len(row) == 4 for row in real))

    # Limiter on its own, with a fake clock.
    now = [1000.0]
    lim = ps.Limiter(clock=lambda: now[0])
    for _ in range(4):
        lim.fail("a")
    check("4 wrong: not locked", lim.locked("a") == 0)
    lim.fail("a")
    check("5 wrong: locked 60 s", 59 < lim.locked("a") <= 60)
    check("other address unaffected", lim.locked("b") == 0)
    now[0] += 61
    for _ in range(5):
        lim.fail("a")
    check("second lock doubles", 119 < lim.locked("a") <= 120)
    now[0] += 200
    for _ in range(3):
        lim.fail("a")
    now[0] += 61                 # window passed: count starts over
    lim.fail("a")
    check("old fails forgotten after the window", lim.locked("a") == 0)
    lim.ok("a")
    check("right token clears the record", "a" not in lim._ip)

    # load_token: short tokens are replaced, the old one kept only as a hash.
    tdir = tempfile.mkdtemp()
    old_dir, ps.DIR = ps.DIR, tdir
    ps._retired = srv_retired
    try:
        with open(os.path.join(tdir, "token.txt"), "w", encoding="utf-8") as f:
            f.write("short")
        t = real_load_token()
        check("short token replaced by a 26-char one",
              len(t) == ps.TOKEN_LEN and set(t) <= set(ps._TOKEN_ABC))
        with open(os.path.join(tdir, "token.txt"), encoding="utf-8") as f:
            check("new token saved", f.read().strip() == t)
        check("old token kept only as its hash",
              ps._retired() == {ps._sha("short")}
              and "short" not in open(os.path.join(tdir, "retired.json")).read())
        check("a strong token is kept", real_load_token() == t)
        with open(os.path.join(tdir, "token.txt"), "w", encoding="utf-8") as f:
            f.write("my-own-long-pass-phrase-here")
        check("his own long token is kept",
              real_load_token() == "my-own-long-pass-phrase-here")
        os.remove(os.path.join(tdir, "token.txt"))
        check("missing token made", len(real_load_token()) == ps.TOKEN_LEN)
    finally:
        ps.DIR = old_dir

    # Real-cert address: SNI with the Tailscale name gets that certificate,
    # a bare IP keeps the self-signed one.
    tmp = tempfile.mkdtemp()
    name = "goat.tailtest.ts.net"
    crt, key = make_cert(tmp, name)
    check("fresh cert recognised", ps._cert_fresh(crt, key, name))
    check("wrong-name cert not fresh", not ps._cert_fresh(crt, key, "other.ts.net"))
    srv.use_ts_cert(name, crt, key)
    check("ts url listed first", srv.urls[0] == f"https://{name}:{PORT}")
    check("SNI with ts name -> real cert", name in await served_names(name))
    check("bare IP -> self-signed cert", name not in await served_names(None))
    await srv.stop()


def make_cert(d, name):
    import datetime
    import os
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n)
         .public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1))
         .not_valid_after(now + datetime.timedelta(days=89))
         .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), False)
         .sign(k, hashes.SHA256()))
    crt, key = os.path.join(d, "c.pem"), os.path.join(d, "k.pem")
    with open(crt, "wb") as f:
        f.write(c.public_bytes(serialization.Encoding.PEM))
    with open(key, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM,
                                serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()))
    return crt, key


async def served_names(sni):
    from cryptography import x509
    c = ssl.create_default_context()
    c.check_hostname = False
    c.verify_mode = ssl.CERT_NONE
    _r, w = await asyncio.open_connection("127.0.0.1", PORT, ssl=c,
                                          server_hostname=sni)
    der = w.get_extra_info("ssl_object").getpeercert(binary_form=True)
    w.close()
    cert = x509.load_der_x509_certificate(der)
    return cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)


if __name__ == "__main__":
    asyncio.run(main())
    print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
    sys.exit(1 if fails else 0)

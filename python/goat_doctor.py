"""GOAT self-diagnostic — run by GOAT's own brain when Giorgi asks how it's
doing ("are you okay", "status", "run diagnostics"). Read-only probes, safe
while the app is live. Prints a compact report; the brain speaks ONE line.

Run:  python C:/Users/giorg/projects/goat-standalone-master/python/goat_doctor.py
"""
import sys
import glob
import json
import os
import socket
import subprocess
import time

import httpx

PY_DIR = os.path.dirname(os.path.abspath(__file__))
# Normally goat-app.log; when a leftover process held it at launch, the
# launcher logs that run to goat-app.<stamp>.log instead — read the newest.
LOG = max(glob.glob(os.path.join(PY_DIR, "goat-app*.log")),
          key=os.path.getmtime, default=os.path.join(PY_DIR, "goat-app.log"))
ROOT = os.path.dirname(PY_DIR)          # follows the install (2026-11-01)
SESSION = os.path.join(ROOT, ".goat-session-py")
FIXES = os.path.join(ROOT, "stt-fixes.json")
STT_PORT = 3781

checks = []


def check(name, ok, detail=""):
    checks.append((name, ok, detail))
    print(f"[{' OK ' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


# 1. Is the app itself running (exactly one instance)?
def _linux_app_count() -> int:
    import psutil
    n = 0
    for p in psutil.process_iter(["cmdline"]):
        cmd = " ".join(p.info.get("cmdline") or [])
        if "ui_qt" in cmd and "python" in cmd:
            n += 1
    return n


try:
    if sys.platform != "win32":
        n = _linux_app_count()
        check("app process", n == 1, f"{n} instance(s)")
        raise StopIteration
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\""
         " | Where-Object { $_.CommandLine -match 'ui_qt' } | Measure-Object).Count"],
        capture_output=True, text=True, timeout=20)
    n = int((out.stdout or "0").strip() or 0)
    check("app process", n == 1, f"{n} instance(s)")
except StopIteration:
    pass
except Exception as e:  # noqa: BLE001
    check("app process", False, repr(e))

# 2. Hearing: whisper-server on 3781.
try:
    httpx.get(f"http://127.0.0.1:{STT_PORT}/", timeout=2.0)
    check("hearing (whisper :3781)", True, "responding")
except httpx.HTTPError as e:
    # Any HTTP-level grumble still means something is listening.
    ok = not isinstance(e, (httpx.ConnectError, httpx.TimeoutException))
    check("hearing (whisper :3781)", ok, type(e).__name__)

# 3. Ava voice route (edge-tts endpoint reachability; Piper covers offline).
try:
    socket.create_connection(("speech.platform.bing.com", 443), timeout=3).close()
    check("ava voice route", True, "reachable")
except OSError as e:
    check("ava voice route", False, f"{e} (Piper fallback would carry the voice)")

# 4. Recent log health: survived-error counters and crash lines.
try:
    with open(LOG, encoding="utf-8", errors="ignore") as f:
        tail = f.readlines()[-80:]
    bad = [ln.strip() for ln in tail
           if any(k in ln.lower() for k in
                  ("callback error", "vad] error", "crash", "traceback", "failed"))]
    check("log (last 80 lines)", len(bad) == 0,
          f"{len(bad)} suspicious line(s)" + (f"; latest: {bad[-1][:90]}" if bad else ""))
except OSError:
    check("log (last 80 lines)", True, "no log file (fresh boot?)")

# 5. Session continuity file.
if os.path.exists(SESSION):
    age_h = (time.time() - os.path.getmtime(SESSION)) / 3600
    check("session file", True, f"present, touched {age_h:.1f}h ago")
else:
    check("session file", False, "missing — next boot starts a fresh brain")

# 6. STT learned-fixes file parses.
try:
    with open(FIXES, encoding="utf-8") as f:
        n_fix = len([k for k in json.load(f) if not k.startswith("_")])
    check("stt fixes", True, f"{n_fix} learned corrections")
except (OSError, json.JSONDecodeError) as e:
    check("stt fixes", False, type(e).__name__)

# 7. Self-knowledge: memory and skills must not describe removed parts of GOAT.
# (2026-10-24: Gemini is GOAT's voice again and the two brains are real, so
# "gemini" / "two brains" / "talking brain" are current words, not stale.)
STALE_TERMS = ("front desk", "front-desk", "fast brain", "talk lane")
WS = os.path.join(ROOT, "workspace")
notes = [os.path.join(WS, "memory.md")]
skills = os.path.join(WS, ".claude", "skills")
if os.path.isdir(skills):
    notes += [os.path.join(skills, d, "SKILL.md") for d in os.listdir(skills)]
stale = []
for path in notes:
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                low = ln.lower()
                # A note that says a thing was removed is current, not stale.
                # "AI Front Desk" is his side-hustle business, not the old
                # GOAT part (false alarm found 2026-11-01).
                low = low.replace("ai front desk", "")
                if any(t in low for t in STALE_TERMS) and "deleted" not in low \
                        and "removed" not in low:
                    stale.append(os.path.relpath(path, WS))
                    break
    except OSError:
        pass
check("self-knowledge", not stale,
      "current" if not stale else "stale notes: " + ", ".join(stale))

# 8. Engine: the SDK's bundled claude.exe must exist and run. Without it the
# SDK falls back to npm's claude.CMD, which it refuses — the brain dies on
# connect and nothing he says is heard (2026-09-27, SDK 0.2.160).
try:
    import self_update
    ver = self_update.sdk_installed()
    check("engine (bundled claude.exe)", self_update.engine_works(),
          f"claude-agent-sdk {ver}")
except Exception as e:  # noqa: BLE001
    check("engine (bundled claude.exe)", False, repr(e))

fails = [c for c in checks if not c[1]]
print()
if fails:
    print(f"verdict: {len(fails)} issue(s) — " + "; ".join(c[0] for c in fails))
else:
    print("verdict: all systems nominal")

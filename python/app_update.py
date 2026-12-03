"""Auto-update for installed copies (packaged app, 2026-12-03).

An installed Aeon (the installer leaves a .aeon-installed marker) is a shallow
git checkout of the public repo. Once a day, at launch, this fetches the
branch; if it moved, it resets the app files to it (untracked files, keys,
memory and the venv are never touched) and installs any new Python packages.
Never runs in a developer checkout (no marker).

    python app_update.py           update if due (24 h clock), quiet
    python app_update.py --now     check now, print what happened
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = os.path.join(ROOT, ".aeon-installed")
STATE = os.path.join(ROOT, "python", ".app-update.json")
DAY = 24 * 3600


def _git(*a, timeout=60):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True,
                          text=True, timeout=timeout)


def _enabled():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import user_settings
        return user_settings.opt("auto_update") != "off"
    except Exception:  # noqa: BLE001
        return True


def run(force=False):
    if not os.path.exists(MARK):
        return "not an installed copy (developer checkout) - skipped"
    if not force and not _enabled():
        return "auto-update is off in Settings"
    try:
        last = json.load(open(STATE)).get("t", 0)
    except (OSError, ValueError):
        last = 0
    if not force and time.time() - last < DAY:
        return "checked recently"
    branch = (open(MARK).read().strip() or "main")
    try:
        f = _git("fetch", "-q", "--depth", "1", "origin", branch)
        if f.returncode:
            return "fetch failed: " + f.stderr.strip()[:200]
        head = _git("rev-parse", "HEAD").stdout.strip()
        new = _git("rev-parse", "FETCH_HEAD").stdout.strip()
        with open(STATE, "w") as fh:
            json.dump({"t": time.time()}, fh)
        if head == new:
            return "up to date"
        req_old = _git("show", "HEAD:python/requirements.txt").stdout
        r = _git("reset", "-q", "--hard", new)
        if r.returncode:
            return "update failed: " + r.stderr.strip()[:200]
        req_new = open(os.path.join(ROOT, "python", "requirements.txt"),
                       encoding="utf-8").read()
        if req_new != req_old:
            _pip()
        return f"updated {head[:7]} -> {new[:7]}"
    except (OSError, subprocess.SubprocessError) as e:
        return f"update error: {e}"


def _pip():
    req = os.path.join(ROOT, "python", "requirements.txt")
    lines = [l for l in open(req, encoding="utf-8") if not l.startswith("silero-vad")]
    tmp = req + ".nosilero"
    open(tmp, "w", encoding="utf-8").writelines(lines)
    uv = os.path.expanduser("~/.local/bin/uv" + (".exe" if os.name == "nt" else ""))
    cmd = ([uv, "pip", "install", "--python", sys.executable, "-r", tmp]
           if os.path.exists(uv) else [sys.executable, "-m", "pip", "install", "-r", tmp])
    subprocess.run(cmd, timeout=1800)
    os.remove(tmp)


if __name__ == "__main__":
    print(run(force="--now" in sys.argv))

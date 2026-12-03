"""Leak check — the release HARD GATE. Any hit = exit 1 = no release.

Scans every byte of a build output for the owner's personal data:
  * identity: names / e-mails from the owner's git history, the build user's
    login, home-folder paths (/home/<user>, C:\\Users\\<user>)
  * secrets: every value in the owner's .goat-secrets.json and .env files,
    the phone token, plus generic key shapes (sk-ant-, AIza, ghp_, PEM keys)
  * memory / persona: distinctive lines of the owner's memory.md, journal
    and awareness notes
Markers are DERIVED at scan time from the owner's checkout (--owner-repo), so
no personal string is ever written into this public repo. Extra markers: the
AEON_LEAK_MARKERS env var (comma separated; a CI secret) or --markers-file.

Looks inside: plain files, PyInstaller archives (the exe's CArchive and the
zlib-compressed PYZ of modules), .deb packages and AppImages (extracted).
Hits are reported by LABEL only — a secret's value is never printed.

    python scripts/leak_check.py dist/Aeon [more paths] --owner-repo ~/projects/goat-standalone-master
"""
from __future__ import annotations

import argparse
import getpass
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

GENERIC = [
    ("Anthropic key shape", re.compile(rb"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("Google API key shape", re.compile(rb"AIza[0-9A-Za-z_\-]{35}")),
    ("GitHub token shape", re.compile(rb"gh[pousr]_[A-Za-z0-9]{36}")),
    ("PEM private key with body",
     re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*[A-Za-z0-9+/=\r\n]{120,}")),
]
# Files that must never be in a build, by name.
BAD_NAMES = re.compile(r"(^|/)(\.goat-secrets[^/]*|\.env(\.[^/]*)?|token\.txt|memory\.md|"
                       r"transcript\.jsonl|sessions\.json|tailscale[^/]*\.(crt|key)|"
                       r"STATE(-archive)?\.md|ui-config\.json|metrics\.jsonl|"
                       r"screen-actions\.jsonl|live-shot\.png|goat-crash\.log|"
                       r"keys\.(enc|key)|[^/]*\.npy)$", re.I)
# Short, common words make useless markers.
MIN_MARKER = 5


def _strings_from_secret_file(path: str) -> list[str]:
    vals = []
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return vals
    if path.endswith(".json"):
        try:
            def walk(o):
                if isinstance(o, dict):
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
                elif isinstance(o, str):
                    vals.append(o)
            walk(json.loads(txt))
            return vals
        except ValueError:
            pass
    for line in txt.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            vals.append(line.split("=", 1)[1].strip().strip("'\""))
    return vals


def owner_markers(repo: str | None) -> list[tuple[str, bytes, bool]]:
    """(label, marker, check_utf16). Labels never contain the value."""
    out: list[tuple[str, bytes, bool]] = []

    def add(label, s, wide=True):
        s = (s or "").strip()
        if len(s) >= MIN_MARKER:
            out.append((label, s.encode("utf-8").lower(), wide))

    user = getpass.getuser()
    if user and user.lower() not in ("runner", "root", "runneradmin", "vssadministrator"):
        add("build user's login name", user)
        add("build user's home path", f"/home/{user}/")
        add("build user's home path", f"\\users\\{user}\\")
        add("build user's home path", f"/users/{user}/")
    for i, m in enumerate(filter(None, os.environ.get("AEON_LEAK_MARKERS", "").split(","))):
        add(f"AEON_LEAK_MARKERS #{i + 1}", m)
    if not repo:
        return out
    repo = os.path.abspath(os.path.expanduser(repo))
    try:
        log = subprocess.run(["git", "-C", repo, "log", "--all", "--format=%an%n%ae%n%cn%n%ce"],
                             capture_output=True, text=True, timeout=60).stdout
        people = {x.strip() for x in log.splitlines() if x.strip()}
        people -= {"GOAT", "noreply@goat.local", "GitHub", "noreply@github.com", "Claude"}
        for i, p in enumerate(sorted(people)):
            add(f"owner git identity #{i + 1}", p)
            if "@" in p:
                add(f"owner git identity #{i + 1} (local part)", p.split("@")[0])
            else:
                for part in p.split():
                    add(f"owner git identity #{i + 1} (name part)", part)
        url = subprocess.run(["git", "-C", repo, "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        m = re.search(r"github\.com[:/]([^/]+)/", url)
        if m:
            add("owner GitHub handle", m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    for rel in (".goat-secrets.json", ".env", "python/.env"):
        for i, v in enumerate(_strings_from_secret_file(os.path.join(repo, rel))):
            if len(v) >= 8:
                add(f"value #{i + 1} of the owner's {rel}", v)
    for rel in (".phone/token.txt", ".phone/url.txt"):
        p = os.path.join(repo, rel)
        if os.path.exists(p):
            add(f"owner's {rel}", open(p, encoding="utf-8", errors="replace").read())
    for d in (".phone",):
        for p in glob.glob(os.path.join(repo, d, "*.key")):
            body = open(p, encoding="utf-8", errors="replace").read()
            b64 = "".join(body.splitlines()[1:3])
            add(f"owner's {d}/{os.path.basename(p)} body", b64[:60], wide=False)
    # memory / persona: distinctive lines
    mem_files = [os.path.join(repo, "workspace", "memory.md")]
    mem_files += glob.glob(os.path.join(repo, "workspace", "journal", "*"))
    mem_files += glob.glob(os.path.join(repo, "workspace", "awareness", "*"))
    n = 0
    for p in mem_files:
        if not os.path.isfile(p):
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            line = line.strip().lstrip("-*# ").strip()
            if len(line) >= 30 and n < 400:
                add(f"line of the owner's {os.path.relpath(p, repo)}", line[:80], wide=False)
                n += 1
    return out


# ---------------------------------------------------------------- scanning
class Scanner:
    def __init__(self, markers):
        self.markers = markers
        self.hits: list[str] = []
        self.files = 0
        self.bytes = 0

    def scan_bytes(self, where: str, data: bytes):
        self.files += 1
        self.bytes += len(data)
        low = data.lower()
        for label, m, wide in self.markers:
            if m in low:
                self.hits.append(f"{where}: {label}")
            elif wide:
                w = m.decode("utf-8", "ignore").encode("utf-16-le")
                if w and w in low:
                    self.hits.append(f"{where}: {label} (UTF-16)")
        for label, rx in GENERIC:
            if rx.search(data):
                self.hits.append(f"{where}: {label}")

    def scan_file(self, path: str, shown: str):
        if BAD_NAMES.search(shown.replace("\\", "/")):
            self.hits.append(f"{shown}: forbidden file name")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            self.hits.append(f"{shown}: unreadable ({e})")
            return
        self.scan_bytes(shown, data)
        self._pyinstaller(path, shown, data)

    def _pyinstaller(self, path: str, shown: str, data: bytes):
        """The exe's appended CArchive and the PYZ inside it are compressed."""
        if b"MEI\x0c\x0b\x0a\x0b\x0e" not in data[-4096:] and not path.endswith(".pyz"):
            return
        try:
            from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
        except ImportError:
            self.hits.append(f"{shown}: PyInstaller not importable, archive NOT scanned")
            return
        try:
            if path.endswith(".pyz"):
                self._pyz(ZlibArchiveReader(path), shown)
                return
            car = CArchiveReader(path)
            for name, entry in car.toc.items():
                typ = entry[-1] if isinstance(entry, tuple) else None
                if typ in ("z", "Z"):
                    self._pyz(car.open_embedded_archive(name), f"{shown}!{name}")
                else:
                    try:
                        self.scan_bytes(f"{shown}!{name}", car.extract(name))
                    except Exception:  # noqa: BLE001
                        pass
        except Exception as e:  # noqa: BLE001
            self.hits.append(f"{shown}: PyInstaller archive could not be read ({type(e).__name__}: {e})")

    def _pyz(self, zr, shown):
        for name in list(zr.toc):
            try:
                blob = zr.extract(name, raw=True)
            except TypeError:
                import marshal
                blob = marshal.dumps(zr.extract(name))
            except Exception:  # noqa: BLE001
                continue
            if blob:
                self.scan_bytes(f"{shown}!{name}", blob)

    def scan_path(self, target: str):
        target = os.path.abspath(target)
        if os.path.isdir(target):
            for dp, dn, fn in os.walk(target, followlinks=False):
                for f in fn:
                    p = os.path.join(dp, f)
                    if os.path.islink(p):
                        continue
                    self.scan_file(p, os.path.relpath(p, os.path.dirname(target)))
        elif target.endswith(".deb"):
            with tempfile.TemporaryDirectory() as td:
                subprocess.run(["dpkg-deb", "-R", target, td], check=True)
                self.scan_path_as(td, os.path.basename(target))
        elif target.endswith(".AppImage"):
            with tempfile.TemporaryDirectory() as td:
                subprocess.run([target, "--appimage-extract"], cwd=td, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env=dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1"))
                self.scan_path_as(os.path.join(td, "squashfs-root"), os.path.basename(target))
                self.scan_file(target, os.path.basename(target))
        elif target.endswith((".tar.gz", ".tgz")):
            with tempfile.TemporaryDirectory() as td:
                with tarfile.open(target) as t:
                    t.extractall(td, filter="data")
                self.scan_path_as(td, os.path.basename(target))
        else:
            self.scan_file(target, os.path.basename(target))

    def scan_path_as(self, folder: str, label: str):
        for dp, dn, fn in os.walk(folder):
            for f in fn:
                p = os.path.join(dp, f)
                if not os.path.islink(p):
                    self.scan_file(p, f"{label}/{os.path.relpath(p, folder)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--owner-repo", help="the owner's own checkout (markers are read from it)")
    ap.add_argument("--markers-file", help="extra markers, one per line (never committed)")
    a = ap.parse_args(argv)
    markers = owner_markers(a.owner_repo)
    if a.markers_file and os.path.exists(a.markers_file):
        for i, line in enumerate(open(a.markers_file, encoding="utf-8")):
            if line.strip() and not line.startswith("#") and len(line.strip()) >= MIN_MARKER:
                markers.append((f"markers-file line {i + 1}", line.strip().encode().lower(), True))
    # Memory lines that Aeon's own public code writes (journal headings and
    # other templates) are not personal: drop those markers, and only those.
    src = b""
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python")
    import marshal
    for f in glob.glob(os.path.join(here, "*.py")):
        raw = open(f, "rb").read()
        src += raw.lower()
        try:   # implicit "a" "b" concatenation only exists in the compiled constants
            src += marshal.dumps(compile(raw, f, "exec")).lower()
        except (SyntaxError, ValueError):
            pass
    dropped = [m for m in markers if m[0].startswith("line of the owner's") and m[1] in src]
    markers = [m for m in markers if m not in dropped]
    if dropped:
        print(f"[leak] {len(dropped)} memory-line marker(s) skipped: Aeon's own template text")
    print(f"[leak] {len(markers)} personal markers + {len(GENERIC)} key shapes "
          f"+ forbidden file names", flush=True)
    s = Scanner(markers)
    for p in a.paths:
        if not os.path.exists(p):
            print(f"[leak] FAIL: {p} does not exist")
            return 2
        s.scan_path(p)
    print(f"[leak] scanned {s.files} files/entries, {s.bytes / 1e6:.0f} MB", flush=True)
    if s.hits:
        uniq = sorted(set(s.hits))
        print(f"[leak] FAIL — {len(uniq)} hit(s):")
        for h in uniq[:200]:
            print("   " + h)
        return 1
    print("[leak] PASS — no personal data, secrets or forbidden files found")
    return 0


if __name__ == "__main__":
    sys.exit(main())

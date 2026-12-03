"""Aeon desktop app entry point (the PyInstaller executable runs this).

    Aeon                       start the app (first run: setup wizard)
    Aeon --startup             start minimized as the dot (login item)
    Aeon --run <module> [...]  run one of Aeon's helper modules (doctor,
                               phone_hands, phone_qr, awareness...) — the
                               working brain uses this; there is no Python
                               in the installed app
    Aeon --restart             stop the running Aeon and start a new one
    Aeon --version
    Aeon --self-test           headless checks for CI (no window, no audio)
    Aeon --voice-check         offline voice path, no API key: downloads the
                               required speech models (checksum), Piper speaks a
                               sentence, the bundled whisper-server hears it back
    Aeon --check-key [--lang ka] key on stdin -> the wizard's friendly verdict
                               (one tiny Haiku call; the key is never printed)
    Aeon --delete-my-data [--yes]
                               remove this user's Aeon data folder and stored
                               API keys (the uninstallers offer this; never
                               automatic)
"""
from __future__ import annotations

import os
import sys
import time

# Frozen builds: make the bundle's own folder importable first.
if getattr(sys, "frozen", False):
    sys.path.insert(0, getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))

import goat_paths  # noqa: E402  (must run before anything reads paths)
from aeon_version import VERSION  # noqa: E402

# Helper modules the working brain may run through `Aeon --run <name>`.
RUNNABLE = {"goat_doctor", "phone_hands", "phone_qr", "awareness", "goals",
            "metrics", "phone_ctl", "episodes", "lo_sheet", "aeon_models"}


def _setup_logging() -> None:
    """stdout/stderr -> <logs>/aeon.log (one .old kept), keys redacted."""
    import aeon_keys
    os.makedirs(goat_paths.LOG_DIR, exist_ok=True)
    log = goat_paths.log("aeon.log")
    if goat_paths.APP_MODE:
        try:
            if os.path.exists(log):
                os.replace(log, log + ".old")
        except OSError:
            log = goat_paths.log(f"aeon.{int(time.time())}.log")
        f = open(log, "a", buffering=1, encoding="utf-8", errors="replace")
        # pythonw / windowed exe: there may be no console streams at all
        sys.stdout = f
        sys.stderr = f
    aeon_keys.install_log_redaction()
    print(f"==== Aeon {VERSION} {time.strftime('%Y-%m-%d %H:%M:%S')} "
          f"pid {os.getpid()} app_mode={goat_paths.APP_MODE} data={goat_paths.GOAT_ROOT}",
          flush=True)


def _pidfile() -> str:
    return goat_paths.state("aeon.pid")


def _running_pid() -> int | None:
    try:
        pid = int(open(_pidfile()).read().strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid():
        return None
    try:
        import psutil
        p = psutil.Process(pid)
        exe = (p.name() or "").lower()
        if p.is_running() and ("aeon" in exe or "python" in exe):
            return pid
    except Exception:  # noqa: BLE001 — gone
        return None
    return None


def _write_pid() -> None:
    os.makedirs(goat_paths.STATE_DIR, exist_ok=True)
    with open(_pidfile(), "w") as f:
        f.write(str(os.getpid()))


def seed_data_dir() -> list[str]:
    """First run (and after updates): create the per-user files Aeon expects.
    Never overwrites the user's own files. Returns what was created."""
    import shutil
    made = []
    root = goat_paths.GOAT_ROOT
    goat_paths.ensure_dirs()
    fixes = os.path.join(root, "stt-fixes.json")
    if not os.path.exists(fixes):
        src = goat_paths.asset("stt-fixes.json")
        if os.path.exists(src):
            shutil.copyfile(src, fixes)
        else:
            with open(fixes, "w", encoding="utf-8") as f:
                f.write("{}")
        made.append("stt-fixes.json")
    mem = os.path.join(goat_paths.WORKSPACE, "memory.md")
    if not os.path.exists(mem):
        with open(mem, "w", encoding="utf-8") as f:
            f.write("# Memory\n\nWhat Aeon remembers about you. Aeon keeps this file itself; "
                    "you can edit or empty it any time.\n")
        made.append("workspace/memory.md")
    # Starter skills (the content-studio set and friends): copied once each.
    src_skills = goat_paths.asset("skills")
    dst_skills = os.path.join(goat_paths.WORKSPACE, ".claude", "skills")
    if os.path.isdir(src_skills):
        os.makedirs(dst_skills, exist_ok=True)
        for name in sorted(os.listdir(src_skills)):
            s = os.path.join(src_skills, name)
            d = os.path.join(dst_skills, name)
            if os.path.isdir(s) and not os.path.exists(d):
                shutil.copytree(s, d)
                made.append(f"skill {name}")
    return made


def _run_module(name: str, args: list[str]) -> int:
    import runpy
    if name not in RUNNABLE:
        print(f"unknown helper: {name}. Available: {', '.join(sorted(RUNNABLE))}")
        return 2
    sys.argv = [name] + args
    try:
        runpy.run_module(name, run_name="__main__", alter_sys=True)
    except SystemExit as e:
        return int(e.code or 0) if isinstance(e.code, int) else 0
    return 0


def _spawn_self(extra: list[str]) -> None:
    import subprocess
    if getattr(sys, "frozen", False):
        cmd = [sys.executable] + extra
    else:
        cmd = [sys.executable, os.path.abspath(__file__)] + extra
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **kw)


def _restart() -> int:
    pid = _running_pid()
    if pid:
        try:
            import psutil
            p = psutil.Process(pid)
            for c in p.children(recursive=True):
                c.kill()
            p.kill()
            p.wait(10)
        except Exception:  # noqa: BLE001
            pass
    time.sleep(0.5)
    _spawn_self([])
    return 0


def self_test() -> int:
    """Headless smoke test used by CI and the release report: imports every
    shipped module, checks paths are writable, keys round-trip, no personal
    data is bundled. Prints PASS/FAIL lines; exit code = failures."""
    import importlib
    import tempfile
    fails = 0

    def check(name, ok, detail=""):
        nonlocal fails
        print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""),
              flush=True)
        fails += 0 if ok else 1

    check("app mode on a frozen build", goat_paths.APP_MODE or not goat_paths.FROZEN)
    check("data dir writable", os.access(goat_paths.GOAT_ROOT, os.W_OK), goat_paths.GOAT_ROOT)
    if goat_paths.FROZEN:
        check("data dir outside the install dir",
              not os.path.abspath(goat_paths.GOAT_ROOT).startswith(os.path.abspath(goat_paths.INSTALL_DIR)))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    mods = ["aeon_keys", "aeon_engine", "aeon_keytest", "aeon_settings", "aeon_i18n",
            "aeon_models", "action_policy", "guards", "secret_paths", "brain_route",
            "task_router", "reflex", "endpoint", "stt", "stt_whisper", "tts_edge", "tts_piper",
            "talk_brain", "live_talk", "phone_server", "screen_tools", "voice_hands",
            "desk_hands", "goat_app", "ui_qt", "aeon_wizard", "aeon_help"]
    for m in mods:
        try:
            importlib.import_module(m)
            check(f"import {m}", True)
        except Exception as e:  # noqa: BLE001
            check(f"import {m}", False, f"{type(e).__name__}: {e}")
    # key store round trip in a throwaway home
    import aeon_keys
    old = os.environ.get("AEON_KEYRING")
    try:
        os.environ["AEON_KEYRING"] = "file"
        aeon_keys._backend_state.clear()
        with tempfile.TemporaryDirectory() as td:
            real_root = aeon_keys.GOAT_ROOT
            aeon_keys.GOAT_ROOT = td
            aeon_keys.set("gladia", "selftest-value-1234")
            ok = aeon_keys._stored("gladia") == "selftest-value-1234"
            raw = open(os.path.join(td, "keys.enc"), "rb").read()
            check("encrypted key file round trip", ok)
            check("key not stored in plain text", b"selftest-value" not in raw)
            aeon_keys.GOAT_ROOT = real_root
    finally:
        if old is None:
            os.environ.pop("AEON_KEYRING", None)
        else:
            os.environ["AEON_KEYRING"] = old
        aeon_keys._backend_state.clear()
    check("redaction masks a key", "selftest-value-1234" not in aeon_keys.redact("x selftest-value-1234 y"))
    import aeon_engine
    os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        aeon_engine.engine_env() if not aeon_keys.get("anthropic") else None
        check("engine refuses to start without an API key", bool(aeon_keys.get("anthropic")))
    except aeon_engine.NoApiKey:
        check("engine refuses to start without an API key", True)
    import aeon_keytest
    check("format check rejects a non-key", aeon_keytest.check_key("hello").code == "format")
    # bundled-data leak markers (the build's leak_check scans every byte too)
    if goat_paths.FROZEN:
        for bad in ("workspace/memory.md", ".phone/token.txt", ".goat-secrets.json",
                    "STATE.md", "voiceid"):
            check(f"not bundled: {bad}", not os.path.exists(goat_paths.asset(*bad.split("/"))))
    print(f"self-test: {fails} failed", flush=True)
    return fails


def voice_check() -> int:
    """The voice path end to end without any API key or microphone."""
    import re
    import aeon_models
    t0 = time.monotonic()
    last = [0.0]

    def prog(have, size, m):
        if time.monotonic() - last[0] > 5:
            last[0] = time.monotonic()
            print(f"  downloading {m.name}: {have * 100 // max(size, 1)}%", flush=True)
    errs = aeon_models.ensure_required(progress=prog)
    if errs:
        print("FAIL model download: " + "; ".join(errs))
        return 1
    print(f"PASS required speech models present + sha256 verified ({time.monotonic() - t0:.1f}s)")
    import tts_piper
    import stt_whisper
    said = "Hello Aeon, please open the calculator."
    t1 = time.monotonic()
    try:
        audio = tts_piper.synth_to_16k(said)
    except Exception as e:  # noqa: BLE001
        print(f"FAIL Piper offline voice: {type(e).__name__}: {e}")
        return 1
    print(f"PASS Piper offline voice: {len(audio) / 16000:.1f}s of speech in "
          f"{time.monotonic() - t1:.2f}s ({os.path.basename(tts_piper.PIPER_EXE)})")
    t2 = time.monotonic()
    if not stt_whisper.ensure_server():
        print("FAIL whisper-server did not start")
        return 1
    print(f"PASS whisper-server up in {time.monotonic() - t2:.1f}s")
    t3 = time.monotonic()
    heard = stt_whisper.transcribe(audio) or ""
    stt_whisper.shutdown()
    words = set(re.findall(r"[a-z]+", heard.lower()))
    ok = {"hello", "open", "calculator"} <= words
    print(("PASS" if ok else "FAIL") + f" speech recognition heard {heard!r} "
          f"in {time.monotonic() - t3:.2f}s")
    try:
        import tts_edge
        n = len(tts_edge.synth("Online voice check."))
        print(f"PASS online voice (Edge): {n} samples")
    except Exception as e:  # noqa: BLE001 — needs the internet; Piper covers it
        print(f"WARN online voice unavailable ({type(e).__name__}); Piper takes over")
    return 0 if ok else 1


def delete_my_data(assume_yes: bool = False) -> int:
    """Remove the per-user data folder and every stored key. Only in app mode:
    a source checkout's data folder is the repo itself."""
    import shutil
    import aeon_keys
    if not goat_paths.APP_MODE:
        print("refusing: not the installed app (the data folder here is the source checkout)")
        return 2
    root = os.path.abspath(goat_paths.GOAT_ROOT)
    if not assume_yes:
        try:
            ans = input(f"Delete Aeon's data in {root} and its stored API keys? [y/N] ")
        except EOFError:
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print("nothing deleted")
            return 1
    if _running_pid():
        print("Aeon is running — close it first")
        return 3
    aeon_keys.delete_all()
    if os.path.isdir(root):
        shutil.rmtree(root, ignore_errors=True)
    print(f"deleted {root} and the stored keys")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # The Windows exe is windowed (no console): --out <file> captures what a
    # command prints (--self-test, --check-key, --version) for CI and support.
    if "--out" in argv and argv.index("--out") + 1 < len(argv):
        i = argv.index("--out")
        out = open(argv[i + 1], "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = out
        del argv[i:i + 2]
    if argv[:1] == ["--version"]:
        print(f"Aeon {VERSION}")
        return 0
    if argv[:1] == ["--run"] and len(argv) >= 2:
        import aeon_keys
        aeon_keys.install_log_redaction()
        aeon_keys.export_env()
        return _run_module(argv[1], argv[2:])
    if argv[:1] == ["--self-test"]:
        return self_test()
    if argv[:1] == ["--restart"]:
        return _restart()
    if argv[:1] == ["--voice-check"]:
        import aeon_keys
        aeon_keys.install_log_redaction()
        return voice_check()
    if argv[:1] == ["--check-key"]:
        import aeon_keys
        import aeon_keytest
        aeon_keys.install_log_redaction()
        key = sys.stdin.readline().strip() if not sys.stdin.isatty() else ""
        aeon_keys.register_redaction(key)
        lang = argv[argv.index("--lang") + 1] if "--lang" in argv[:-1] else "en"
        try:
            r = aeon_keytest.check_key(key)
        except Exception as e:  # noqa: BLE001 — must never crash, that's the point
            print(f"unknown: {type(e).__name__}")
            return 1
        print(f"{r.code}: {r.text(lang)}")
        return 0 if r.ok else 1
    if argv[:1] == ["--delete-my-data"]:
        return delete_my_data("--yes" in argv)

    _setup_logging()
    if goat_paths.APP_MODE and _running_pid():
        print("[main] Aeon is already running", flush=True)
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.information(None, "Aeon", "Aeon is already running.")
        except Exception:  # noqa: BLE001
            pass
        return 0
    _write_pid()
    made = seed_data_dir()
    if made:
        print(f"[main] first-run files: {', '.join(made)}", flush=True)

    import aeon_keys
    import aeon_settings
    aeon_settings.apply_env()

    from PySide6.QtWidgets import QApplication, QMessageBox
    if sys.platform != "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb" if os.environ.get("DISPLAY") else "wayland")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Aeon")
    app.setApplicationVersion(VERSION)

    import aeon_wizard
    if aeon_wizard.needs_wizard():
        if not aeon_wizard.run_wizard(app):
            lang = aeon_settings.load().get("ui_lang", "en")
            QMessageBox.information(
                None, "Aeon",
                "Aeon needs a working Anthropic API key to start. Open Aeon again when you "
                "have one — setup continues where you left off."
                if lang != "ka" else
                "Aeon-ის გასაშვებად საჭიროა მოქმედი Anthropic API გასაღები. როცა გექნებათ, "
                "Aeon ხელახლა გახსენით — დაყენება იქიდან გაგრძელდება, სადაც შეჩერდით.")
            return 0
    aeon_settings.apply_env()
    aeon_keys.export_env()
    # Speech models: downloaded once, checksum-verified (aeon_models).
    try:
        import aeon_models
        if aeon_models.missing(True):
            lang = aeon_settings.load().get("ui_lang", "en")
            errs = aeon_models.download_dialog(None, lang=lang)
            if errs:
                print("[models] " + "; ".join(errs), flush=True)
                QMessageBox.warning(
                    None, "Aeon",
                    ("Some speech models could not be downloaded:\n" + "\n".join(errs) +
                     "\n\nAeon still works by typing, and with the internet voice. It will try "
                     "again next start.") if lang != "ka" else
                    ("მეტყველების ზოგიერთი მოდელი ვერ ჩამოიტვირთა:\n" + "\n".join(errs) +
                     "\n\nAeon მაინც მუშაობს წერით და ინტერნეტის ხმით. შემდეგ გაშვებაზე "
                     "თავიდან ცდის."))
    except Exception as e:  # noqa: BLE001 — never block the window on this
        print(f"[models] {type(e).__name__}: {e}", flush=True)
    import ui_qt
    return ui_qt.main(app=app) or 0


if __name__ == "__main__":
    sys.exit(main())

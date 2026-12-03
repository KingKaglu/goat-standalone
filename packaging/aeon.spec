# PyInstaller spec for Aeon — onedir, one per OS (no cross-compiling).
#   pyinstaller packaging/aeon.spec --noconfirm --distpath dist --workpath build/pyi
# build.sh / build.ps1 call this. Only an ALLOWLIST of files is bundled: the
# owner's memory, logs, phone token, keys, STATE.md etc. can never get in
# (leak_check.py scans every output byte afterwards anyway).
import glob
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
PY = os.path.join(ROOT, "python")
WIN = sys.platform == "win32"
# Prebuilt engines (whisper-server, piper) fetched/built by the build script.
VENDOR = os.environ.get("AEON_VENDOR", os.path.join(ROOT, "build", "vendor"))

# Every shipped module (tests, probes and dev tools stay out).
_SKIP_PREFIX = ("test_", "probe_")
_SKIP = {"make_icon.py", "run_tests.py", "local_llm.py", "thinking_sound.py"}
modules = sorted(os.path.splitext(os.path.basename(p))[0]
                 for p in glob.glob(os.path.join(PY, "*.py"))
                 if not os.path.basename(p).startswith(_SKIP_PREFIX)
                 and os.path.basename(p) not in _SKIP)
if WIN:
    modules = [m for m in modules if m not in ("screen_hands_linux", "plat_linux", "atspi_lite")]
else:
    modules = [m for m in modules if m not in ("screen_hands_win",)]

# The build interpreter's _sysconfigdata records where Python was installed
# (with uv: under the builder's home folder). Bundle a copy with that prefix
# rewritten so no home path ships; pathex puts it ahead of the original.
SANITIZED = os.path.join(ROOT, "build", "sanitized")
pathex = [PY]
if not WIN:
    import sysconfig
    _name = sysconfig._get_sysconfigdata_name()
    _mod = __import__(_name)
    _home = os.path.expanduser("~")
    _txt = open(_mod.__file__, encoding="utf-8").read()
    if _home and _home != "/" and _home in _txt:
        os.makedirs(SANITIZED, exist_ok=True)
        with open(os.path.join(SANITIZED, _name + ".py"), "w", encoding="utf-8") as f:
            f.write(_txt.replace(_home, "/opt/aeon-build"))
        pathex.insert(0, SANITIZED)
        print(f"[aeon.spec] sanitized {_name} (home path removed)")

datas = [
    (os.path.join(ROOT, "VERSION"), "."),
    (os.path.join(ROOT, "stt-fixes.json"), "."),
    (os.path.join(ROOT, "goat.ico"), "."),
    (os.path.join(ROOT, "aeon.png"), "."),
    (os.path.join(ROOT, "fonts"), "fonts"),
    (os.path.join(ROOT, "skills"), "skills"),
    (os.path.join(PY, "phone.html"), "."),
    (os.path.join(PY, "tts_voice.json"), "."),
    (os.path.join(PY, "goat-icon-preview.png"), "."),
    (os.path.join(PY, "goat-icon-preview-small.png"), "."),
]
if not WIN:
    datas.append((os.path.join(ROOT, "linux", "aeon-hands@aeon-app"),
                  os.path.join("linux", "aeon-hands@aeon-app")))

binaries = []
for sub in ("whisper", "piper"):
    d = os.path.join(VENDOR, sub)
    if os.path.isdir(d):
        datas.append((d, os.path.join("bin", sub)))
    else:
        print(f"[aeon.spec] WARNING: {d} missing — that engine will not be bundled")

if not WIN:
    for cand in ("/usr/lib/x86_64-linux-gnu/libportaudio.so.2", "/usr/lib64/libportaudio.so.2",
                 "/usr/lib/libportaudio.so.2"):
        if os.path.exists(cand):
            binaries.append((cand, "."))
            break
    else:
        print("[aeon.spec] WARNING: libportaudio.so.2 not found — install libportaudio2")

hiddenimports = list(modules)
hiddenimports += collect_submodules("keyring.backends")
hiddenimports += ["platformdirs", "cryptography.hazmat.primitives.kdf.scrypt"]
if not WIN:
    hiddenimports += ["secretstorage", "jeepney", "pytesseract"]
else:
    hiddenimports += ["win32timezone", "pythoncom", "comtypes.stream"]

# Packages with data files / native libs the hooks may not see.
for pkg in ("claude_agent_sdk", "silero_vad", "livekit", "edge_tts", "sounddevice",
            "soundcard", "onnxruntime", "segno", "pywebpush", "py_vapid", "certifi"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as e:  # noqa: BLE001
        print(f"[aeon.spec] collect_all({pkg}) skipped: {e}")
if WIN:
    for pkg in ("winrt", "pycaw", "dxcam"):
        try:
            d, b, h = collect_all(pkg)
            datas += d
            binaries += b
            hiddenimports += h
        except Exception as e:  # noqa: BLE001
            print(f"[aeon.spec] collect_all({pkg}) skipped: {e}")

excludes = ["torch", "torchaudio", "tkinter", "scipy", "matplotlib", "IPython",
            "pytest", "notebook", "PySide6.Qt3DCore", "PySide6.QtWebEngineCore",
            "PySide6.QtWebEngineWidgets", "PySide6.QtQuick3D", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtPdf"]

a = Analysis(
    [os.path.join(PY, "aeon_main.py")],
    pathex=pathex,
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    runtime_hooks=[os.path.join(SPECPATH, "rthook_portaudio.py")],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Aeon" if WIN else "aeon",
    console=False,
    icon=os.path.join(ROOT, "goat.ico") if WIN else None,
    version=os.path.join(ROOT, "build", "win_version.txt") if WIN and os.path.exists(
        os.path.join(ROOT, "build", "win_version.txt")) else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Aeon", strip=False, upx=False)

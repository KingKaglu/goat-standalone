"""One place that knows where Aeon's files live.

Two modes:

* **Dev mode** (running from a source checkout, not frozen): everything stays
  where it always was. GOAT_ROOT is the repo root (or the GOAT_ROOT env var),
  state files sit next to the code in python/, models in stt/ and tts/.
  The owner's own install keeps working unchanged.
* **App mode** (a PyInstaller build, or AEON_APP_MODE=1 for tests): the install
  folder is read-only. Everything Aeon writes — settings, workspace, phone
  token and certificate, logs, downloaded models — lives in the per-user data
  folder from platformdirs:
      Windows  %APPDATA%\\Aeon
      Linux    ~/.local/share/aeon
  AEON_HOME overrides that folder (tests, portable installs).

Names:
  GOAT_ROOT   Aeon's home: repo root (dev) or the user data folder (app).
              Kept under its old name because ~30 modules join paths onto it.
  DATA_DIR    same as GOAT_ROOT.
  STATE_DIR   small runtime files (quota, metrics, update flags):
              python/ in dev, <data>/state in app mode.
  LOG_DIR     python/ in dev, <data>/logs in app mode.
  INSTALL_DIR read-only bundled assets (fonts, icons, skill templates):
              repo root (dev) or the PyInstaller bundle folder.
  CODE_DIR    where the modules and phone.html live.
"""
import os
import sys

APP_NAME = "Aeon"
_HERE = os.path.dirname(os.path.abspath(__file__))

FROZEN = bool(getattr(sys, "frozen", False))
APP_MODE = FROZEN or os.environ.get("AEON_APP_MODE", "").strip().lower() in ("1", "on", "true")
DEV_MODE = not APP_MODE


def _user_data_dir() -> str:
    if os.environ.get("AEON_HOME"):
        return os.path.abspath(os.environ["AEON_HOME"])
    try:
        import platformdirs
        if sys.platform == "win32":
            # roaming=True -> %APPDATA%\Aeon (not %LOCALAPPDATA%)
            return platformdirs.user_data_dir(APP_NAME, appauthor=False, roaming=True)
        return platformdirs.user_data_dir(APP_NAME.lower(), appauthor=False)
    except ImportError:  # platformdirs ships in the app build; this is a safety net
        if sys.platform == "win32":
            return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        return os.path.join(base, APP_NAME.lower())


if FROZEN:
    # PyInstaller onedir: data files sit next to the modules in sys._MEIPASS.
    INSTALL_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    CODE_DIR = INSTALL_DIR
else:
    INSTALL_DIR = os.path.dirname(_HERE)
    CODE_DIR = _HERE

if APP_MODE:
    GOAT_ROOT = _user_data_dir()
    STATE_DIR = os.path.join(GOAT_ROOT, "state")
    LOG_DIR = os.path.join(GOAT_ROOT, "logs")
else:
    GOAT_ROOT = os.environ.get("GOAT_ROOT") or INSTALL_DIR
    STATE_DIR = _HERE
    LOG_DIR = _HERE

DATA_DIR = GOAT_ROOT
WORKSPACE = os.path.join(GOAT_ROOT, "workspace")


def asset(*parts: str) -> str:
    """A read-only file shipped with Aeon (fonts, icons, templates)."""
    return os.path.join(INSTALL_DIR, *parts)


def state(*parts: str) -> str:
    """A small runtime file Aeon writes (quota, flags, metrics)."""
    return os.path.join(STATE_DIR, *parts)


def log(*parts: str) -> str:
    return os.path.join(LOG_DIR, *parts)


def ensure_dirs() -> None:
    """Create the writable folders. Safe to call often."""
    for d in (GOAT_ROOT, STATE_DIR, LOG_DIR, WORKSPACE,
              os.path.join(GOAT_ROOT, "inbox")):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass


if APP_MODE:
    ensure_dirs()

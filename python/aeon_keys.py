"""API keys for Aeon: stored in the OS keychain, never in plain text.

Storage, in order:
  1. keyring — Windows Credential Manager / Linux Secret Service (GNOME
     Keyring, KWallet). Service name "Aeon".
  2. If no usable keyring backend exists (headless Linux, no Secret Service):
     an encrypted file <data>/keys.enc (Fernet). Its key sits in
     <data>/keys.key with owner-only permissions. This is weaker than a real
     keychain (anyone who can read your user files can read it) and the UI
     says so (`backend_warning()`).

Reading a key (`get`):
  * Environment variable (ANTHROPIC_API_KEY etc.) always wins — power users and CI.
  * Dev mode only (running from a source checkout): the repo's .env file and
    the old .goat-secrets.json are read too, so the owner's setup keeps working.
  * Then the keychain / encrypted file.

Keys are never logged: `register_redaction()` is called for every key we
load, and `redact(text)` masks them; `install_log_redaction()` wraps
stdout/stderr so a key that slips into a print is masked anyway.
The UI shows only `masked(name)` = "••••" + last 4 characters.
Keys are never sent to the phone (phone_server has no route that reads them).
"""
from __future__ import annotations

import json
import os
import sys
import threading

from goat_paths import DEV_MODE, GOAT_ROOT, INSTALL_DIR

SERVICE = "Aeon"

# slot -> (env var, legacy .goat-secrets.json field, required, what it is for)
SLOTS: dict[str, dict] = {
    "anthropic": {"env": "ANTHROPIC_API_KEY", "legacy": "anthropic_api_key",
                  "required": True,
                  "label": "Anthropic (Claude) API key",
                  "url": "https://console.anthropic.com/settings/keys"},
    "gemini": {"env": "GEMINI_API_KEY", "legacy": "gemini_api_key",
               "required": False,
               "label": "Google Gemini API key (optional: faster live voice)",
               "url": "https://aistudio.google.com/apikey"},
    "gladia": {"env": "GLADIA_API_KEY", "legacy": "gladia_api_key",
               "required": False,
               "label": "Gladia API key (optional: cloud Georgian speech recognition)",
               "url": "https://app.gladia.io/"},
    "elevenlabs": {"env": "ELEVENLABS_API_KEY", "legacy": "elevenlabs_api_key",
                   "required": False,
                   "label": "ElevenLabs API key (optional: cloud speech recognition)",
                   "url": "https://elevenlabs.io/app/settings/api-keys"},
}

_lock = threading.RLock()
_known_values: set[str] = set()
_backend_state: dict = {}


# ---------------------------------------------------------------------------
# redaction
# ---------------------------------------------------------------------------

def register_redaction(value: str | None) -> None:
    if value and len(value) >= 8:
        _known_values.add(value)


def redact(text: str) -> str:
    if not text or not _known_values:
        return text
    for v in _known_values:
        if v in text:
            text = text.replace(v, "••••" + v[-4:])
    return text


class _RedactingStream:
    def __init__(self, inner):
        self._inner = inner

    def write(self, s):
        try:
            return self._inner.write(redact(s))
        except Exception:  # noqa: BLE001 — logging must never crash the app
            return 0

    def __getattr__(self, name):
        return getattr(self._inner, name)


def install_log_redaction() -> None:
    for name in ("stdout", "stderr"):
        cur = getattr(sys, name, None)
        if cur is not None and not isinstance(cur, _RedactingStream):
            setattr(sys, name, _RedactingStream(cur))


def masked(name: str) -> str:
    v = get(name)
    if not v:
        return ""
    return "••••" + v[-4:]


# ---------------------------------------------------------------------------
# backends
# ---------------------------------------------------------------------------

def _keyring():
    """The keyring module if a real (secure) backend is available, else None."""
    if "keyring" in _backend_state:
        return _backend_state["keyring"]
    kr = None
    if os.environ.get("AEON_KEYRING", "").lower() not in ("off", "file"):
        try:
            import keyring
            be = keyring.get_keyring()
            parts = list(getattr(be, "backends", None) or [be])  # ChainerBackend

            def _secure(b) -> bool:
                n = (type(b).__module__ + "." + type(b).__name__).lower()
                return not any(w in n for w in ("fail", "null", "plaintext", "keyrings.alt"))
            if parts and all(_secure(b) for b in parts):
                # Probe: a locked/absent Secret Service raises here, not at import.
                be.get_password(SERVICE, "__probe__")
                kr = keyring
        except Exception:  # noqa: BLE001 — no keyring = fall back to the file
            kr = None
    _backend_state["keyring"] = kr
    return kr


def backend_name() -> str:
    kr = _keyring()
    if kr is not None:
        try:
            return type(kr.get_keyring()).__name__
        except Exception:  # noqa: BLE001
            return "keyring"
    return "encrypted-file"


def backend_warning() -> str:
    """Non-empty when keys can't go into a real OS keychain."""
    if _keyring() is not None:
        return ""
    return ("No system keychain was found (Windows Credential Manager or "
            "Linux Secret Service), so your key is stored in an encrypted file in "
            "Aeon's data folder. That is safer than plain text but weaker than a keychain: "
            "anyone who can read your user files could recover it.")


def _enc_paths():
    return (os.path.join(GOAT_ROOT, "keys.enc"), os.path.join(GOAT_ROOT, "keys.key"))


def _fernet():
    from cryptography.fernet import Fernet
    _enc, keyfile = _enc_paths()
    os.makedirs(GOAT_ROOT, exist_ok=True)
    if not os.path.exists(keyfile):
        k = Fernet.generate_key()
        fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(k)
    with open(keyfile, "rb") as f:
        return Fernet(f.read().strip())


def _file_load() -> dict:
    enc, _ = _enc_paths()
    if not os.path.exists(enc):
        return {}
    try:
        with open(enc, "rb") as f:
            return json.loads(_fernet().decrypt(f.read()).decode("utf-8"))
    except Exception:  # noqa: BLE001 — corrupt/unreadable = no keys
        return {}


def _file_save(d: dict) -> None:
    enc, _ = _enc_paths()
    data = _fernet().encrypt(json.dumps(d).encode("utf-8"))
    tmp = enc + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, enc)


# ---------------------------------------------------------------------------
# dev-mode sources
# ---------------------------------------------------------------------------

def _dotenv() -> dict:
    out: dict = {}
    for p in (os.path.join(INSTALL_DIR, ".env"), os.path.join(GOAT_ROOT, ".env")):
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip().removeprefix("export ").strip()
                    out.setdefault(k, v.strip().strip('"').strip("'"))
        except OSError:
            continue
    return out


def _legacy_secrets() -> dict:
    try:
        with open(os.path.join(GOAT_ROOT, ".goat-secrets.json"), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------

def get(name: str) -> str | None:
    slot = SLOTS.get(name)
    if slot is None:
        raise KeyError(name)
    v = os.environ.get(slot["env"], "").strip()
    if not v and DEV_MODE:
        v = (_dotenv().get(slot["env"]) or "").strip()
        if not v:
            v = str(_legacy_secrets().get(slot["legacy"]) or "").strip()
    if not v:
        v = _stored(name) or ""
    v = v.strip()
    if v:
        register_redaction(v)
        return v
    return None


def _stored(name: str) -> str | None:
    with _lock:
        kr = _keyring()
        if kr is not None:
            try:
                return kr.get_password(SERVICE, name)
            except Exception:  # noqa: BLE001 — locked/broken keychain
                pass
        return _file_load().get(name)


def where(name: str) -> str:
    """Where get(name) finds the key: env | dotenv | legacy | keyring | file | ''."""
    slot = SLOTS[name]
    if os.environ.get(slot["env"], "").strip():
        return "env"
    if DEV_MODE and (_dotenv().get(slot["env"]) or "").strip():
        return "dotenv"
    if DEV_MODE and str(_legacy_secrets().get(slot["legacy"]) or "").strip():
        return "legacy"
    with _lock:
        kr = _keyring()
        if kr is not None:
            try:
                if kr.get_password(SERVICE, name):
                    return "keyring"
            except Exception:  # noqa: BLE001
                pass
        if _file_load().get(name):
            return "file"
    return ""


def set(name: str, value: str) -> str:  # noqa: A001 — mirrors keyring's API
    """Store a key. Returns the backend used ('keyring' or 'file')."""
    if name not in SLOTS:
        raise KeyError(name)
    value = (value or "").strip()
    if not value:
        delete(name)
        return ""
    register_redaction(value)
    with _lock:
        kr = _keyring()
        if kr is not None:
            try:
                kr.set_password(SERVICE, name, value)
                return "keyring"
            except Exception:  # noqa: BLE001 — fall through to the file
                _backend_state["keyring"] = None
        d = _file_load()
        d[name] = value
        _file_save(d)
        return "file"


def delete(name: str) -> None:
    with _lock:
        kr = _keyring()
        if kr is not None:
            try:
                kr.delete_password(SERVICE, name)
            except Exception:  # noqa: BLE001 — not there
                pass
        d = _file_load()
        if name in d:
            d.pop(name)
            _file_save(d)


def delete_all() -> None:
    for n in SLOTS:
        delete(n)
    for p in _enc_paths():
        try:
            os.remove(p)
        except OSError:
            pass


def export_env() -> None:
    """Put every stored key into this process's environment so libraries and
    the bundled Claude engine (which reads ANTHROPIC_API_KEY) find it.
    Child processes Aeon starts inherit it; the keys never touch disk."""
    for name, slot in SLOTS.items():
        v = get(name)
        if v and not os.environ.get(slot["env"]):
            os.environ[slot["env"]] = v


def looks_like_anthropic_key(v: str) -> bool:
    v = (v or "").strip()
    return v.startswith("sk-ant-") and len(v) > 30 and " " not in v

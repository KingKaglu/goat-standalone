"""The user's own API keys, in one place (packaged-app settings, 2026-12-03).

Keys live in .goat-secrets.json at the project root (gitignored, private per
secret_paths). The settings window writes them; apply_env() exports them at
startup so every module that reads an env var (the Agent SDK reads
ANTHROPIC_API_KEY) sees them. An env var already set always wins.
"""
import json
import os

GOAT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.join(GOAT_ROOT, ".goat-secrets.json")

# (json key, env var, label, required, help)
KEYS = [
    ("gemini_api_key", "GEMINI_API_KEY", "Google Gemini API key", True,
     "Aeon's voice. Free key at aistudio.google.com/apikey"),
    ("anthropic_api_key", "ANTHROPIC_API_KEY", "Anthropic (Claude) API key", False,
     "Aeon's working brain. Leave empty if you're logged in to Claude Code "
     "(run `claude` once); otherwise get one at console.anthropic.com"),
    ("elevenlabs_api_key", "ELEVENLABS_API_KEY", "ElevenLabs API key", False,
     "Optional: a nicer voice and a backup ear. elevenlabs.io"),
    ("gladia_api_key", "GLADIA_API_KEY", "Gladia API key", False,
     "Optional: backup speech-to-text. gladia.io"),
]


# Working brain (2026-12-03): "claude" (API key or Claude Code login) or
# "ollama" (a local model; Ollama serves the Anthropic Messages API, so the
# same agent runs on it). Plain options, stored next to the keys.
BRAINS = ("claude", "ollama")
DEFAULTS = {"brain": "claude", "ollama_url": "http://localhost:11434",
            "ollama_model": "qwen3-coder", "auto_update": "on"}


def opt(name, path=None):
    return load(path).get(name) or DEFAULTS[name]


def load(path=None):
    path = path or SECRETS
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(values, path=None):
    """Merge values into the file (empty string = remove), keep other keys."""
    path = path or SECRETS
    d = load(path)
    for k, v in values.items():
        v = (v or "").strip()
        if v:
            d[k] = v
        else:
            d.pop(k, None)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    return d


def missing(path=None):
    """Labels of required keys that are set neither in env nor in the file."""
    d = load(path)
    return [lab for k, env, lab, req, _ in KEYS
            if req and not (os.environ.get(env, "").strip() or d.get(k))
            and not (k == "anthropic_api_key")]


def apply_env(path=None):
    d = load(path)
    for k, env, *_ in KEYS:
        if d.get(k) and not os.environ.get(env, "").strip():
            os.environ[env] = d[k]
    if (d.get("brain") or "claude") == "ollama" and not os.environ.get("GOAT_BRAIN"):
        os.environ["GOAT_BRAIN"] = "ollama"
        os.environ["GOAT_OLLAMA_MODEL"] = d.get("ollama_model") or DEFAULTS["ollama_model"]
        os.environ["ANTHROPIC_BASE_URL"] = d.get("ollama_url") or DEFAULTS["ollama_url"]
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "ollama"
        os.environ.pop("ANTHROPIC_API_KEY", None)

"""How Aeon's working brain (the Claude engine bundled with claude-agent-sdk)
is started: on the USER'S OWN Anthropic API key, never a claude.ai login.

Anthropic does not allow third-party products to offer claude.ai login, so:
  * ANTHROPIC_API_KEY comes from aeon_keys (keychain / env / dev .env).
  * Every other way the engine could authenticate is removed from its
    environment (OAuth tokens, auth tokens, Bedrock/Vertex switches).
  * CLAUDE_CONFIG_DIR points at Aeon's own folder (<data>/engine), so the
    engine never reads ~/.claude: no stored login, no personal memory,
    settings, plugins or skills of whoever else uses Claude Code on this
    machine. Sessions (for resume + prompt caching) persist there.

Dev mode keeps this too. The one escape hatch for the owner's own source
checkout is AEON_DEV_CLAUDE_LOGIN=1 (ignored in app mode).
"""
from __future__ import annotations

import os

import aeon_keys
from goat_paths import APP_MODE, GOAT_ROOT

ENGINE_DIR = os.path.join(GOAT_ROOT, "engine")

# Variables that would let the engine authenticate some other way.
_FOREIGN_AUTH = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN",
                 "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
                 "CLAUDE_CODE_USE_FOUNDRY", "ANTHROPIC_BASE_URL")


class NoApiKey(RuntimeError):
    """No Anthropic API key is configured — the wizard must run first."""


def dev_login_allowed() -> bool:
    return (not APP_MODE) and os.environ.get("AEON_DEV_CLAUDE_LOGIN", "") == "1"


def engine_env() -> dict[str, str]:
    """Environment overrides for ClaudeAgentOptions(env=...).

    Also scrubs this process's own environment, because the SDK starts the
    engine with os.environ merged under these overrides."""
    if dev_login_allowed():
        return {}
    key = aeon_keys.get("anthropic")
    if not key:
        raise NoApiKey("No Anthropic API key. Open Settings → API keys, or run the setup wizard.")
    for v in _FOREIGN_AUTH:
        os.environ.pop(v, None)
    os.makedirs(ENGINE_DIR, exist_ok=True)
    os.environ["CLAUDE_CONFIG_DIR"] = ENGINE_DIR
    os.environ["ANTHROPIC_API_KEY"] = key
    return {
        "ANTHROPIC_API_KEY": key,
        "CLAUDE_CONFIG_DIR": ENGINE_DIR,
        # No telemetry/auto-update from the bundled engine inside a product.
        "DISABLE_AUTOUPDATER": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }

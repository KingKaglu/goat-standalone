"""Aeon's own app settings (first-run wizard state, UI language, safety),
kept apart from ui-config.json (the window's look). Never holds a secret:
keys live in aeon_keys (OS keychain).

<data>/aeon-settings.json
"""
from __future__ import annotations

import json
import os
import threading

from goat_paths import GOAT_ROOT

PATH = os.path.join(GOAT_ROOT, "aeon-settings.json")

DEFAULTS = {
    "version": 1,
    "wizard_done": False,      # the key step finished (test call passed)
    "tour_done": False,
    "ui_lang": "en",           # wizard / help / tour language: en | ka
    "user_name": "",           # how Aeon may address the user (optional)
    "ask_shell": True,         # every non-read-only shell command asks first
    "confirm_risky": True,     # deleting, sending, closing unsaved work... asks first (GOAT_GUARDS)
    "background_thoughts": False,   # Haiku reflections while idle (cost!)
    "phone_enabled": True,
}

_lock = threading.Lock()


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(PATH, encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            cfg.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    if cfg["ui_lang"] not in ("en", "ka"):
        cfg["ui_lang"] = "en"
    return cfg


def save(cfg: dict) -> None:
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: cfg.get(k, v) for k, v in DEFAULTS.items()}, f,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, PATH)


def update(**kw) -> dict:
    cfg = load()
    cfg.update({k: v for k, v in kw.items() if k in DEFAULTS})
    save(cfg)
    return cfg


def apply_env(cfg: dict | None = None) -> None:
    """Settings that the engine reads as environment switches."""
    cfg = cfg or load()
    os.environ["AEON_ASK_SHELL"] = "on" if cfg.get("ask_shell", True) else "off"
    # Always set from Aeon's own setting: an inherited GOAT_GUARDS=off from a
    # developer's shell must never switch a user's safety gates off.
    os.environ["GOAT_GUARDS"] = "on" if cfg.get("confirm_risky", True) else "off"
    os.environ.setdefault("GOAT_AWARE_THINK", "on" if cfg.get("background_thoughts") else "dry")
    if not cfg.get("phone_enabled", True):
        os.environ.setdefault("GOAT_PHONE", "off")
    name = (cfg.get("user_name") or "").strip()
    if name:
        os.environ["AEON_USER_NAME"] = name[:40]

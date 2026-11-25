"""Aeon's single version number: the VERSION file at the repo root.
build.sh / build.ps1 / the installer scripts read the same file."""
import os
import sys


def _read() -> str:
    for base in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 os.path.dirname(os.path.abspath(__file__))):
        p = os.path.join(base, "VERSION") if base else ""
        if p and os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return f.read().strip()
    return "0.0.0"


VERSION = _read()

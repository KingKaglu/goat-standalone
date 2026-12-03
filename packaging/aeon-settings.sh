#!/usr/bin/env bash
D="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
exec "$D/.venv/bin/python" "$D/python/settings_window.py" "$@"

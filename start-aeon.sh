#!/usr/bin/env bash
# Aeon (GOAT) launcher for Linux — the start-goat-app.vbs + GOAT.bat of the
# Linux port (2026-11-22).
#
#   start-aeon.sh            bring Aeon up awake (desktop icon, terminal).
#                            Aeon runs as the systemd --user unit aeon.service,
#                            so this only asks systemd to start it.
#   start-aeon.sh --startup  same, but asleep (the dot) — what login does.
#   start-aeon.sh --run      the unit's own ExecStart: rotate the log and run
#                            ui_qt.py in the foreground. Not for humans.
#
# Why systemd: when the main process dies for any reason, systemd kills the
# whole cgroup, engines included (the Windows Job Object's job). Apps Aeon
# opens for you go into their own systemd scope (plat_linux.launch), so they
# keep running when Aeon restarts.
set -u
APP_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY_DIR="$APP_DIR/python"
PY="$APP_DIR/.venv/bin/python"
AWAKE_FLAG="$PY_DIR/.launch-awake"

case "${1:-}" in
  --run)
    cd "$PY_DIR" || exit 1
    # One log per run, one .old kept (as on Windows: the doctor reads THIS run)
    [ -f goat-app.log ] && mv -f goat-app.log goat-app.log.old
    ARGS=(--startup)
    if [ -f "$AWAKE_FLAG" ]; then
      ARGS=()
      rm -f "$AWAKE_FLAG"
    fi
    # Orphaned engines from a dead Aeon (shouldn't exist under systemd, but a
    # manual `python ui_qt.py` run can leave them): only ones carrying Aeon's
    # persona, never anything else.
    pkill -f -- "You are Aeon" 2>/dev/null || true
    # X11 (XWayland), not native Wayland: the bubble and its message card are
    # separate windows that place themselves next to each other and stay on
    # top. Wayland forbids a client to position its own windows or read their
    # position, so the card stayed put when the bubble moved. XWayland allows
    # both, exactly as on Windows. QT_QPA_PLATFORM=wayland overrides.
    export PYTHONUNBUFFERED=1 QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
    # systemd already gave the portal our app ID; Qt's second try is refused
    # with a harmless warning that the doctor would count as an error.
    export QT_LOGGING_RULES="${QT_LOGGING_RULES:+$QT_LOGGING_RULES;}qt.qpa.services.warning=false"
    # Installed copies update themselves once a day (app_update.py; no-op in a dev checkout)
    timeout 300 "$PY" app_update.py >> goat-app.log 2>&1 || true
    exec "$PY" -u ui_qt.py "${ARGS[@]}" >> goat-app.log 2>&1
    ;;
  --startup)
    exec systemctl --user start aeon.service
    ;;
  *)
    if systemctl --user is-active --quiet aeon.service; then
      notify-send --app-name=Aeon "Aeon" "Already running — say \"Aeon\"." 2>/dev/null
      exit 0
    fi
    touch "$AWAKE_FLAG"
    exec systemctl --user start aeon.service
    ;;
esac

#!/usr/bin/env bash
# Aeon self-restart helper for Linux — restart-goat.ps1's twin (2026-11-22).
#
# Self-edit safety gate, same three steps:
#   1. preflight  — self_check.py compiles + imports the code on disk. Fails?
#                   The running app is left alone; nothing is killed.
#   2. restart    — the goodbye line gets 8 s, then stop + start aeon.service.
#   3. watchdog   — if the fresh instance's engine never connects (no fresh
#                   .engine-up) or it dies, restore .self-backup/last-good,
#                   revert a just-installed engine, and start that instead.
#
# It must outlive the Aeon it stops, so it never runs inside aeon.service's
# cgroup: if it finds itself there, it hands itself to systemd-run first.
set -u
PY_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
APP_DIR="$(dirname "$PY_DIR")"
PY="$APP_DIR/.venv/bin/python"
LOG="$PY_DIR/restart-goat.log"
ENGINE_UP="$PY_DIR/.engine-up"
CRASH_LOG="$PY_DIR/goat-crash.log"
UNIT=aeon.service

log() { echo "[restart] $(date -Iseconds) $*" >> "$LOG"; }

if grep -q "$UNIT" /proc/self/cgroup 2>/dev/null; then
  exec systemd-run --user --collect --quiet "$PY_DIR/restart-aeon.sh" "$@"
fi

alive() { systemctl --user is-active --quiet "$UNIT"; }
mtime() { stat -c %Y "$1" 2>/dev/null || echo 0; }

stop_aeon() {
  systemctl --user stop "$UNIT"
  for _ in $(seq 1 33); do alive || break; sleep 0.3; done
}

# 'up' | 'deaf' (alive, engine never connected) | 'crashed' | 'nostart'
wait_up() {
  local since; since=$(date +%s)
  touch "$PY_DIR/.launch-awake"            # a restart comes back awake
  systemctl --user start "$UNIT"
  local deadline=$((since + 120))
  while [ "$(date +%s)" -lt "$deadline" ]; do
    sleep 3
    if alive && [ "$(mtime "$ENGINE_UP")" -ge "$since" ]; then echo up; return; fi
    if ! alive; then
      if [ "$(mtime "$CRASH_LOG")" -ge "$since" ]; then echo crashed; return; fi
      if [ "$(date +%s)" -gt $((since + 15)) ]; then echo nostart; return; fi
    fi
  done
  if alive; then echo deaf; else echo crashed; fi
}

# 1. PREFLIGHT — while the old instance is still alive and talking.
if ! (cd "$PY_DIR" && "$PY" self_check.py preflight >> "$LOG" 2>&1); then
  log "PREFLIGHT FAILED - restart ABORTED, current app left running. Fix the code or run: $PY self_check.py rollback"
  exit 1
fi
log "preflight passed - restarting"

# 2. Goodbye line, then the swap.
sleep 8
stop_aeon
sleep 2
if [ -f "$PY_DIR/.update-pending.json" ]; then
  (cd "$PY_DIR" && "$PY" self_update.py install >> "$LOG" 2>&1)
  log "self-update install exit $?"
fi
rm -f "$ENGINE_UP"

# 3. WATCHDOG
r=$(wait_up)
if [ "$r" = nostart ]; then
  log "LAUNCH FAILED - Aeon never started - retrying same code"
  stop_aeon
  r=$(wait_up)
fi
if [ "$r" = up ]; then log "restart OK - new instance is up"; exit 0; fi
if [ "$r" = deaf ]; then
  log "ENGINE NEVER CAME UP after restart (window alive, brain dead) - rolling back"
else
  log "BOOT FAILURE after restart ($r) - rolling back to last-good snapshot"
fi
BACKUP="$PY_DIR/.self-backup/last-good"
if [ ! -d "$BACKUP" ]; then log "no last-good snapshot exists - manual fix needed"; exit 1; fi
stop_aeon
cp -f "$BACKUP"/*.py "$PY_DIR"/
(cd "$PY_DIR" && "$PY" self_update.py revert >> "$LOG" 2>&1)
sleep 2
r=$(wait_up)
if [ "$r" = up ]; then log "rolled back and relaunched - instance is up"
else log "ROLLBACK RELAUNCH ALSO FAILED ($r) - manual fix needed; see goat-crash.log / goat-app.log"; fi

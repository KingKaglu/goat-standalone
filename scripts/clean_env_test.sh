#!/usr/bin/env bash
# Release self-test 1 (Linux): the packaged app in a clean environment.
#   scripts/clean_env_test.sh dist/Aeon-<ver>-x86_64.AppImage   (or dist/Aeon/aeon)
# Fresh empty HOME, no inherited env vars, and fake python/python3/pip/claude
# first on PATH that record any call: Aeon must need neither Python nor Claude Code.
set -uo pipefail
APP="$(readlink -f "$1")"
W="$(cd "$(dirname "$0")/.." && pwd)/.work"; mkdir -p "$W"   # not /tmp: a small tmpfs fills up
T="$(mktemp -d -p "$W" cleanenv.XXXXXX)"; H="$T/home"; SH="$T/shims"; mkdir -p "$H/Desktop" "$H/tmp" "$SH"
for n in python python3 python3.13 pip pip3 claude node npm; do
  printf '#!/bin/sh\necho "%s $*" >> "%s/shim-calls.txt"\nexit 127\n' "$n" "$T" > "$SH/$n"; chmod +x "$SH/$n"
done
run() { env -i HOME="$H" USER=aeontest LANG=C.UTF-8 PATH="$SH:/usr/bin:/bin" \
        XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}" QT_QPA_PLATFORM=offscreen \
        APPIMAGE_EXTRACT_AND_RUN=1 AEON_KEYRING=file AEON_STT_PORT=3791 TMPDIR="$H/tmp" "$@"; }
# Port 3791, not 3781: a developer's own Aeon may already serve 3781, and the
# test must prove the BUNDLED whisper-server, not borrow that one.
stop_stt() { for p in $(ss -ltnpH "sport = :3791" 2>/dev/null | grep -o "pid=[0-9]*" | cut -d= -f2); do kill "$p"; done; }
stop_stt; trap stop_stt EXIT
fail=0
step() { if "$@"; then echo "PASS $NAME"; else echo "FAIL $NAME"; fail=$((fail+1)); fi; }

NAME="starts and reports its version";   step run "$APP" --version
NAME="frozen self-test";                 step bash -c "$(declare -f run); SH='$SH' H='$H'; run '$APP' --self-test | tail -1 | grep -q '0 failed'"
NAME="data dir is ~/.local/share/aeon";  step test -d "$H/.local/share/aeon"
NAME="invalid key: friendly message, exit 1, no traceback"
step bash -c "$(declare -f run); SH='$SH' H='$H'; out=\$(echo sk-ant-api03-\$(printf 'x%.0s' {1..95}) | run '$APP' --check-key 2>&1); rc=\$?; echo \"   \$out\"; [ \$rc -eq 1 ] && echo \"\$out\" | grep -q '^auth:' && ! echo \"\$out\" | grep -q Traceback"
NAME="offline voice path (models download + checksum, Piper -> whisper)"
step bash -c "$(declare -f run); SH='$SH' H='$H'; o=\$(run '$APP' --voice-check); rc=\$?; echo \"\$o\" | sed 's/^/   /'; echo \"\$o\" | grep -q 'starting whisper-server on 3791' || { echo '   FAIL did not start its own bundled whisper-server'; exit 1; }; exit \$rc"
NAME="first run opens the setup wizard (no key yet)"
( run timeout -s TERM 75 "$APP" ) >/dev/null 2>&1 &
LPID=$!
for i in $(seq 1 70); do grep -q "\[wizard\] shown" "$H/.local/share/aeon/logs/aeon.log" 2>/dev/null && break; sleep 1; done
step grep -q "\[wizard\] shown" "$H/.local/share/aeon/logs/aeon.log"
grep "\[wizard\] shown" "$H/.local/share/aeon/logs/aeon.log" | sed 's/^/   /'
wait $LPID 2>/dev/null
NAME="never called python / pip / claude / node"; step test ! -s "$T/shim-calls.txt"
[ -s "$T/shim-calls.txt" ] && sed 's/^/   called: /' "$T/shim-calls.txt"
NAME="no key or token in the logs"
step bash -c "! grep -rqE 'sk-ant-api03-x{20}' '$H/.local/share/aeon/logs'"
echo "clean-env: $fail failed"; rm -rf "$T"; exit $fail

#!/usr/bin/env bash
# Build dist/Aeon-Linux-Installer.run: one file, self-extracting. Ships only
# git-tracked files (no keys, no memory, no logs) of the current HEAD.
set -eu
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
OUT="$ROOT/dist/Aeon-Linux-Installer.run"
mkdir -p "$ROOT/dist"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
git -C "$ROOT" archive --format=tar HEAD | gzip -9 > "$TMP/payload.tgz"
cat > "$OUT" <<'H'
#!/usr/bin/env bash
# Aeon installer for Linux. Run:  bash Aeon-Linux-Installer.run
set -eu
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
L=$(awk '/^__PAYLOAD__$/{print NR+1; exit}' "$0")
tail -n +"$L" "$0" | tar -xz -C "$T"
AEON_BRANCH="${AEON_BRANCH:-@BRANCH@}" bash "$T/packaging/install-linux.sh" "$T"
exit $?
__PAYLOAD__
H
sed -i "s#@BRANCH@#$(git -C "$ROOT" branch --show-current)#" "$OUT"
cat "$TMP/payload.tgz" >> "$OUT"
chmod +x "$OUT"
echo "$OUT ($(du -h "$OUT" | cut -f1))"

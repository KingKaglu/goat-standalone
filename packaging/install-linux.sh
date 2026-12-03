#!/usr/bin/env bash
# Aeon one-step installer for Linux (Ubuntu/Debian), 2026-12-03.
# Runs from the self-extracting Aeon-Linux-Installer.run with the app files in $SRC.
# Needs nothing preinstalled: apt brings the system packages, uv brings Python 3.13.
# Re-running upgrades in place and never touches your keys or Aeon's memory.
set -u
SRC="${1:?payload dir}"
DEST="${AEON_HOME:-$HOME/.local/share/aeon}"
say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

say "Installing Aeon into $DEST"
APT=(curl ca-certificates git build-essential cmake tesseract-ocr ydotool wl-clipboard
     xdotool playerctl pulseaudio-utils libnotify-bin portaudio19-dev libsndfile1 ffmpeg
     libxcb-cursor0 libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 at-spi2-core nodejs)
if command -v apt-get >/dev/null; then
  say "System packages (may ask for your password)"
  $SUDO apt-get update -q && DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y -q "${APT[@]}" \
    || { echo "apt failed - fix the error above and run the installer again"; exit 1; }
  $SUDO apt-get install -y -q tesseract-ocr-kat >/dev/null 2>&1 || true
else
  echo "Not a Debian/Ubuntu system: install these yourself, then re-run: ${APT[*]}"
fi

say "Copying app files"
mkdir -p "$DEST"
# never overwrite private data on an upgrade
tar -C "$SRC" -cf - . | tar -C "$DEST" -xf - --exclude=./.goat-secrets.json --exclude=./workspace/memory.md
mkdir -p "$DEST/workspace"

# Auto-update: make the install a shallow checkout of the public repo
BRANCH="${AEON_BRANCH:-main}"
echo "$BRANCH" > "$DEST/.aeon-installed"
if [ ! -d "$DEST/.git" ]; then
  git -C "$DEST" init -q && git -C "$DEST" remote add origin "${AEON_REPO:-https://github.com/KingKaglu/goat-standalone.git}"
  git -C "$DEST" fetch -q --depth 1 origin "$BRANCH" && git -C "$DEST" reset -q FETCH_HEAD \
    || echo "(auto-update will connect on first launch)"
fi

if ! command -v uv >/dev/null && [ ! -x "$HOME/.local/bin/uv" ]; then
  say "Python manager (uv)"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh || exit 1
fi
export PATH="$HOME/.local/bin:$PATH"

if ! command -v claude >/dev/null; then
  say "Claude CLI (Aeon's working brain)"
  curl -fsSL https://claude.ai/install.sh | bash || echo "Claude CLI install failed - Settings > Anthropic key still works"
fi

say "Python 3.13, packages, speech engines (this takes a while)"
chmod +x "$DEST"/setup-linux.sh "$DEST"/start-aeon.sh "$DEST"/python/*.sh 2>/dev/null
"$DEST/setup-linux.sh" || true
[ -x "$DEST/.venv/bin/python" ] || { echo "Python environment was not created - see above"; exit 1; }

mkdir -p "$HOME/.local/bin"
ln -sf "$DEST/start-aeon.sh" "$HOME/.local/bin/aeon"
ln -sf "$DEST/packaging/aeon-settings.sh" "$HOME/.local/bin/aeon-settings"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/aeon-settings.desktop" <<D
[Desktop Entry]
Type=Application
Name=Aeon Settings
Comment=API keys and beginner guide
Exec=$DEST/packaging/aeon-settings.sh
Icon=$DEST/aeon.png
Terminal=false
D

say "Done. Start Aeon from your apps menu or by typing: aeon"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && ! "$DEST/.venv/bin/python" "$DEST/python/settings_window.py" --check; then
  echo "Opening Settings: paste your Gemini key (free at aistudio.google.com/apikey)."
  "$DEST/packaging/aeon-settings.sh" --keys &
fi

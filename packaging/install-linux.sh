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
[ -x "$DEST/.venv/bin/python" ] || uv venv -q --python 3.13 "$DEST/.venv" || exit 1
# Packages explicitly (setup-linux.sh's check needs `packaging`, absent in a fresh venv).
# silero-vad without deps: its wheel pulls PyTorch (~3 GB); Aeon only uses its ONNX model.
REQ=$(mktemp); grep -v '^silero-vad' "$DEST/python/requirements.txt" > "$REQ"
UV_HTTP_TIMEOUT=300 VIRTUAL_ENV="$DEST/.venv" uv pip install -q -r "$REQ" packaging &&
  VIRTUAL_ENV="$DEST/.venv" uv pip install -q --no-deps silero-vad || { echo "package install failed"; exit 1; }
rm -f "$REQ"
"$DEST/.venv/bin/python" -c "import numpy, PySide6, claude_agent_sdk" || { echo "packages missing after install"; exit 1; }

say "Speech models (about 1 GB, once)"
HF=https://huggingface.co
get() { [ -s "$1" ] && return 0; curl -fsSL --retry 3 -o "$1.part" "$2" && mv -f "$1.part" "$1" || echo "download failed: $2"; }
mkdir -p "$DEST/stt" "$DEST/tts"
get "$DEST/stt/ggml-base.en.bin" "$HF/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin"
get "$DEST/stt/ggml-large-v3-turbo-q8_0.bin" "$HF/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin"
get "$DEST/tts/en_GB-alan-low.onnx" "$HF/rhasspy/piper-voices/resolve/main/en/en_GB/alan/low/en_GB-alan-low.onnx"
get "$DEST/tts/en_GB-alan-low.onnx.json" "$HF/rhasspy/piper-voices/resolve/main/en/en_GB/alan/low/en_GB-alan-low.onnx.json"

"$DEST/setup-linux.sh" || true
# ydotool (typing/clicking for Aeon's hands) needs /dev/uinput
[ -f /etc/udev/rules.d/60-aeon-uinput.rules ] || { echo 'KERNEL=="uinput", TAG+="uaccess"' | $SUDO tee /etc/udev/rules.d/60-aeon-uinput.rules >/dev/null; $SUDO udevadm trigger 2>/dev/null || true; }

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

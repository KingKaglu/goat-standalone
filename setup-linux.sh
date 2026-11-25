#!/usr/bin/env bash
# Aeon (GOAT) setup on Linux — setup.ps1's twin (2026-11-22 Linux port).
#
#   ./setup-linux.sh                  check + fix what it can as you
#   ./setup-linux.sh --check          report only, change nothing
#   ./setup-linux.sh --data ~/aeon-data   also copy your private data in
#
# Safe to re-run. Never uses sudo itself: anything that needs root (apt,
# firewall) is printed at the end under "Needs you". Nothing is deleted;
# private data is copied without overwriting files already here.
set -u
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PYD="$ROOT/python"
VENV="$ROOT/.venv"
PY="$VENV/bin/python"
CHECK=0
DATA=""
WHISPER_REF="${WHISPER_REF:-v1.9.5}"
PIPER_URL="https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_x86_64.tar.gz"
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --data) DATA="${2:-}"; shift ;;
    *) echo "unknown option $1"; exit 2 ;;
  esac
  shift
done

TODO=()
row() { printf '[%-8s] %s%s\n' "$1" "$2" "${3:+  - $3}"; }
need() { TODO+=("$1"); }

echo "Aeon setup  root=$ROOT  check-only=$CHECK"
echo

# ---- system packages (apt) ------------------------------------------------
APT=(git build-essential cmake gcc-13 g++-13 tesseract-ocr tesseract-ocr-kat
     ydotool wl-clipboard xdotool playerctl pulseaudio-utils libnotify-bin
     portaudio19-dev libsndfile1 ffmpeg libxcb-cursor0 at-spi2-core nodejs)
if command -v nvidia-smi >/dev/null; then APT+=(nvidia-cuda-toolkit); fi
MISSING=()
for p in "${APT[@]}"; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || MISSING+=("$p")
done
if [ ${#MISSING[@]} -eq 0 ]; then row OK "system packages"
else row MISSING "system packages" "${MISSING[*]}"
     need "sudo apt install -y ${MISSING[*]}"; fi

# ---- Python 3.13 venv + packages -------------------------------------------
if [ -x "$PY" ]; then row OK "venv" "$("$PY" -V 2>&1)"
elif [ $CHECK -eq 1 ]; then row MISSING "venv" ".venv (Python 3.13)"
elif command -v uv >/dev/null; then
  uv venv --python 3.13 "$VENV" >/dev/null && row FIXED "venv" "uv, Python 3.13"
else
  python3 -m venv "$VENV" && row FIXED "venv" "$(python3 -V)"
fi
if [ -x "$PY" ]; then
  MISSPKG=$("$PY" - "$PYD/requirements.txt" <<'EOF'
import re, sys, importlib.metadata as md
from packaging.markers import Marker
miss = []
for line in open(sys.argv[1], encoding="utf-8"):
    s = line.split("#")[0].strip()
    if not s:
        continue
    spec, _, marker = s.partition(";")
    if marker.strip() and not Marker(marker.strip()).evaluate():
        continue
    name = re.split(r"[<>=!~\[ ]", spec.strip())[0]
    try:
        md.version(name)
    except md.PackageNotFoundError:
        miss.append(name)
print(" ".join(miss))
EOF
  2>/dev/null) || MISSPKG="(could not check)"
  if [ -z "$MISSPKG" ]; then row OK "Python packages"
  elif [ $CHECK -eq 1 ]; then row MISSING "Python packages" "$MISSPKG"
  else
    # silero-vad's wheel pulls in PyTorch (~3 GB); Aeon only reads its bundled
    # ONNX model through onnxruntime, so it goes in without dependencies.
    REQ=$(mktemp); grep -v '^silero-vad' "$PYD/requirements.txt" > "$REQ"
    if command -v uv >/dev/null; then
      UV_HTTP_TIMEOUT=300 VIRTUAL_ENV="$VENV" uv pip install -r "$REQ" &&
        VIRTUAL_ENV="$VENV" uv pip install --no-deps silero-vad
    else
      "$PY" -m pip install -r "$REQ" && "$PY" -m pip install --no-deps silero-vad
    fi && row FIXED "Python packages" "$MISSPKG" || row BROKEN "Python packages" "install failed (see above)"
    rm -f "$REQ"
  fi
fi

# ---- the Claude CLI (worker brain login) -----------------------------------
if command -v claude >/dev/null; then row OK "Claude CLI" "$(claude --version 2>/dev/null | head -1)"
else row MISSING "Claude CLI"; need "curl -fsSL https://claude.ai/install.sh | bash   # then run 'claude' once and log in"; fi

# ---- private data (not in git) ---------------------------------------------
if [ -n "$DATA" ] && [ $CHECK -eq 0 ]; then
  if [ -d "$DATA" ]; then
    for item in .goat-secrets.json stt tts voiceid workspace stt-fixes.json ui-config.json .phone; do
      [ -e "$DATA/$item" ] || continue
      cp -a --update=none "$DATA/$item" "$ROOT/"
      row FIXED "data: $item" "copied (existing files kept)"
    done
    [ -f "$ROOT/.goat-secrets.json" ] && chmod 600 "$ROOT/.goat-secrets.json"
    [ -d "$ROOT/.phone" ] && chmod 700 "$ROOT/.phone"
  else row BROKEN "data" "no folder $DATA"; fi
fi
if [ -f "$ROOT/.goat-secrets.json" ]; then
  KEYS=$("$PY" -c "import json;print(', '.join(sorted(json.load(open('$ROOT/.goat-secrets.json')))))" 2>/dev/null)
  row OK "secrets" "keys: ${KEYS:-?}"
else row MISSING "secrets" ".goat-secrets.json"; need "Restore .goat-secrets.json (API keys) from your backup"; fi
for d in workspace voiceid .phone; do
  if [ -e "$ROOT/$d" ] && [ -n "$(ls -A "$ROOT/$d" 2>/dev/null | grep -v '^.gitkeep$')" ]; then row OK "$d"
  else row MISSING "$d" "restore from backup"; fi
done

# ---- whisper.cpp (ear) -----------------------------------------------------
SRC="$ROOT/stt/whisper.cpp"
build_whisper() {   # $1 = out dir, $2.. = cmake flags
  local out="$1"; shift
  local b="$SRC/build-$(basename "$out")"
  cmake -S "$SRC" -B "$b" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
        -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_BUILD_SERVER=ON "$@" >/dev/null &&
  cmake --build "$b" -j"$(nproc)" --target whisper-server >/dev/null &&
  mkdir -p "$out" && cp -f "$b/bin/whisper-server" "$out/"
}
if [ -x "$ROOT/stt/bin-linux/whisper-server" ]; then row OK "whisper.cpp CPU" "stt/bin-linux"
elif [ $CHECK -eq 1 ] || ! command -v cmake >/dev/null; then row MISSING "whisper.cpp CPU" "needs cmake + build-essential"
else
  [ -d "$SRC" ] || git clone --depth 1 --branch "$WHISPER_REF" https://github.com/ggml-org/whisper.cpp "$SRC" >/dev/null 2>&1
  build_whisper "$ROOT/stt/bin-linux" -DGGML_NATIVE=ON && row FIXED "whisper.cpp CPU" "$WHISPER_REF" || row BROKEN "whisper.cpp CPU" "build failed"
fi
if command -v nvidia-smi >/dev/null; then
  if [ -x "$ROOT/stt/bin-linux-cuda/whisper-server" ]; then row OK "whisper.cpp CUDA" "stt/bin-linux-cuda"
  elif [ $CHECK -eq 1 ] || ! command -v nvcc >/dev/null; then row MISSING "whisper.cpp CUDA" "needs nvidia-cuda-toolkit"
  else
    # Ubuntu's CUDA 12.4 rejects GCC 15: host compiler pinned to g++-13.
    ARCH=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1 | tr -d .)
    CUDAHOSTCXX=g++-13 build_whisper "$ROOT/stt/bin-linux-cuda" -DGGML_CUDA=ON \
      -DCMAKE_CUDA_HOST_COMPILER=g++-13 -DCMAKE_CUDA_ARCHITECTURES="${ARCH:-86}" &&
      row FIXED "whisper.cpp CUDA" "sm_${ARCH}" || row BROKEN "whisper.cpp CUDA" "build failed"
  fi
fi
for m in ggml-large-v3-turbo-q8_0.bin ggml-base.en.bin; do
  [ -f "$ROOT/stt/$m" ] && row OK "model $m" || { row MISSING "model $m"; need "Restore stt/$m (or: curl -L -o stt/$m https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$m)"; }
done

# ---- Piper (offline voice) -------------------------------------------------
if [ -x "$ROOT/tts/piper-linux/piper" ]; then row OK "Piper" "tts/piper-linux"
elif [ $CHECK -eq 1 ]; then row MISSING "Piper"
else
  mkdir -p "$ROOT/tts/piper-linux" &&
  curl -fsSL "$PIPER_URL" | tar xz -C "$ROOT/tts/piper-linux" --strip-components=1 &&
    row FIXED "Piper" "2023.11.14-2" || row BROKEN "Piper" "download failed"
fi
[ -f "$ROOT/tts/en_GB-alan-low.onnx" ] && row OK "voice en_GB-alan-low" || { row MISSING "voice en_GB-alan-low"; need "Restore tts/en_GB-alan-low.onnx(.json)"; }
# Female offline voice (the Aeon/"goat" character is a woman; Alan is male)
JENNY="$ROOT/tts/en_GB-jenny_dioco-medium.onnx"
if [ ! -f "$JENNY" ] && [ "$CHECK" != 1 ]; then
  J=https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/jenny_dioco/medium
  curl -fsSL -o "$JENNY.json" "$J/en_GB-jenny_dioco-medium.onnx.json" &&
    curl -fsSL -o "$JENNY" "$J/en_GB-jenny_dioco-medium.onnx" || rm -f "$JENNY" "$JENNY.json"
fi
[ -f "$JENNY" ] && row OK "voice en_GB-jenny_dioco (female offline)" || row WARN "female offline voice missing: offline fallback speaks as Alan (male)"

# ---- icon, launchers, autostart -------------------------------------------
if [ ! -f "$ROOT/aeon.png" ] && [ $CHECK -eq 0 ] && [ -x "$PY" ]; then
  "$PY" -c "from PIL import Image; ic=Image.open('$ROOT/goat.ico').ico; ic.getimage(max(ic.sizes())).save('$ROOT/aeon.png')" &&
    row FIXED "icon" "aeon.png"
fi
chmod +x "$ROOT/start-aeon.sh" "$PYD/restart-aeon.sh" 2>/dev/null
UNITS="$HOME/.config/systemd/user"
APPS="$HOME/.local/share/applications"
if [ $CHECK -eq 0 ]; then
  mkdir -p "$UNITS" "$APPS"
  sed "s#@APP_DIR@#$ROOT#g" "$ROOT/linux/aeon.service" > "$UNITS/aeon.service"
  sed "s#@APP_DIR@#$ROOT#g" "$ROOT/linux/aeon.desktop" > "$APPS/aeon.desktop"
  cp -f "$ROOT/linux/ydotoold.service" "$UNITS/ydotoold.service"
  systemctl --user daemon-reload
  systemctl --user enable aeon.service >/dev/null 2>&1 && row FIXED "autostart" "aeon.service (starts asleep at login)"
  if command -v ydotoold >/dev/null; then
    systemctl --user enable --now ydotoold.service >/dev/null 2>&1 && row FIXED "ydotoold" "user service"
  fi
  # Apps expose their controls to AT-SPI (click by name) only when asked to.
  gsettings set org.gnome.desktop.interface toolkit-accessibility true 2>/dev/null &&
    row FIXED "accessibility bus" "toolkit-accessibility on"
else
  systemctl --user is-enabled --quiet aeon.service 2>/dev/null && row OK "autostart" || row MISSING "autostart"
fi
if [ -w /dev/uinput ]; then row OK "/dev/uinput" "writable (ydotool needs no root)"
else row MISSING "/dev/uinput" "not writable"; need "Give yourself /dev/uinput: echo 'KERNEL==\"uinput\", TAG+=\"uaccess\"' | sudo tee /etc/udev/rules.d/60-aeon-uinput.rules && sudo udevadm trigger"; fi

# ---- audio -----------------------------------------------------------------
if command -v wpctl >/dev/null; then
  SINK=$(wpctl inspect @DEFAULT_AUDIO_SINK@ 2>/dev/null | sed -n 's/.*node.description = "\(.*\)"/\1/p' | head -1)
  SRCN=$(wpctl inspect @DEFAULT_AUDIO_SOURCE@ 2>/dev/null | sed -n 's/.*node.description = "\(.*\)"/\1/p' | head -1)
  [ -n "$SINK" ] && row OK "speaker" "$SINK" || row BROKEN "speaker" "no default sink"
  [ -n "$SRCN" ] && row OK "microphone" "$SRCN" || row BROKEN "microphone" "no default source"
fi

# ---- firewall (phone server :8797) -----------------------------------------
if command -v ufw >/dev/null && systemctl is-active --quiet ufw; then
  need "Open the phone port if not done yet: sudo ufw allow 8797/tcp comment 'Aeon phone'"
elif command -v firewall-cmd >/dev/null; then
  need "Open the phone port: sudo firewall-cmd --permanent --add-port=8797/tcp && sudo firewall-cmd --reload"
fi

# ---- doctor ----------------------------------------------------------------
if [ -x "$PY" ] && [ $CHECK -eq 0 ]; then
  echo; echo "--- goat_doctor ---"
  (cd "$PYD" && "$PY" goat_doctor.py) || true
fi

if [ ${#TODO[@]} -gt 0 ]; then
  echo; echo "Needs you:"
  for t in "${TODO[@]}"; do echo "  - $t"; done
fi

#!/usr/bin/env bash
# Fetch/build the native speech engines Aeon bundles on Linux:
#   build/vendor/whisper/whisper-server   (whisper.cpp, built from source, static, portable CPU)
#   build/vendor/piper/...                (Piper TTS release binary + espeak-ng data)
# Models are NOT bundled: the app downloads them on first run (aeon_models.py, sha256-checked).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="${AEON_VENDOR:-$ROOT/build/vendor}"
WORK="$ROOT/build/vendor-src"
WHISPER_TAG="v1.9.6"
PIPER_URL="https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_x86_64.tar.gz"
PIPER_SHA256="a50cb45f355b7af1f6d758c1b360717877ba0a398cc8cbe6d2a7a3a26e225992"   # pinned 2026-12-03
mkdir -p "$VENDOR" "$WORK"

# ---- whisper-server ----
if [ ! -x "$VENDOR/whisper/whisper-server" ]; then
  echo "[vendor] building whisper.cpp $WHISPER_TAG"
  rm -rf "$WORK/whisper.cpp"
  git clone --quiet --depth 1 --branch "$WHISPER_TAG" https://github.com/ggml-org/whisper.cpp "$WORK/whisper.cpp"
  cmake -S "$WORK/whisper.cpp" -B "$WORK/whisper.cpp/build" -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DWHISPER_BUILD_TESTS=OFF \
        -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_SDL2=OFF -DGGML_OPENMP=OFF \
        -DCMAKE_C_FLAGS="-ffile-prefix-map=$WORK/whisper.cpp=whisper.cpp" \
        -DCMAKE_CXX_FLAGS="-ffile-prefix-map=$WORK/whisper.cpp=whisper.cpp" >/dev/null
  # ^ asserts embed __FILE__: map the build folder away so no home path ships
  cmake --build "$WORK/whisper.cpp/build" --config Release -j"$(nproc)" --target whisper-server >/dev/null
  mkdir -p "$VENDOR/whisper"
  cp "$WORK/whisper.cpp/build/bin/whisper-server" "$VENDOR/whisper/"
  cp "$WORK/whisper.cpp/LICENSE" "$VENDOR/whisper/LICENSE-whisper.cpp.txt"
  strip "$VENDOR/whisper/whisper-server" || true
fi
"$VENDOR/whisper/whisper-server" --help >/dev/null 2>&1 && echo "[vendor] whisper-server OK"

# ---- piper ----
if [ ! -x "$VENDOR/piper/piper" ]; then
  echo "[vendor] fetching Piper"
  curl -fsSL -o "$WORK/piper.tar.gz" "$PIPER_URL"
  echo "$PIPER_SHA256  $WORK/piper.tar.gz" | sha256sum -c - >/dev/null
  rm -rf "$VENDOR/piper" && tar xzf "$WORK/piper.tar.gz" -C "$VENDOR"
  rm -rf "$VENDOR/piper/pkgconfig" "$VENDOR/piper/include"
fi
"$VENDOR/piper/piper" --help >/dev/null 2>&1 && echo "[vendor] piper OK"

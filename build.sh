#!/usr/bin/env bash
# Build Aeon for Linux: PyInstaller onedir -> self-test -> leak gate -> AppImage + .deb
#
#   ./build.sh                 full build into dist/
#   ./build.sh --skip-venv     reuse .venv-build as is
#   OWNER_REPO=~/src/goat ./build.sh   leak gate also derives personal markers from that checkout
#
# One version number: the VERSION file. Output:
#   dist/Aeon/                       onedir app (aeon executable)
#   dist/Aeon-<ver>-x86_64.AppImage
#   dist/aeon_<ver>_amd64.deb
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
export TMPDIR="$ROOT/build/tmp"; mkdir -p "$TMPDIR"   # leak gate unpacks ~2 GB; /tmp may be a small tmpfs
VER="$(tr -d ' \r\n' < VERSION)"
PY="${AEON_PYTHON:-python3.13}"
VENV="$ROOT/.venv-build"
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
APPIMAGETOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
echo "== Aeon $VER (Linux build)"

# ---- 1. build environment ----
if [ "${1:-}" != "--skip-venv" ]; then
  if command -v uv >/dev/null; then
    uv venv -q -p "$PY" "$VENV"
    PIP=(uv pip install -q --python "$VENV/bin/python")
  else
    "$PY" -m venv "$VENV"
    "$VENV/bin/python" -m pip install -q -U pip
    PIP=("$VENV/bin/python" -m pip install -q)
  fi
  grep -v '^silero-vad' python/requirements.txt | grep -v '^scipy' > build-req.tmp
  "${PIP[@]}" -r build-req.tmp secretstorage "pyinstaller==6.22.3" "pyinstaller-hooks-contrib>=2026.10"
  "${PIP[@]}" --no-deps "silero-vad==6.3"     # its wheel pulls PyTorch; Aeon only reads the .onnx
  rm -f build-req.tmp
fi

# ---- 2. native speech engines ----
scripts/fetch_vendor.sh

# ---- 3. PyInstaller ----
rm -rf dist/Aeon build/pyi
"$VENV/bin/pyinstaller" packaging/aeon.spec --noconfirm --log-level WARN \
    --distpath dist --workpath build/pyi
APP="dist/Aeon"
test -x "$APP/aeon"

# ---- 4. headless self-test of the frozen app (throwaway data dir) ----
ST_HOME="$(mktemp -d)"
AEON_HOME="$ST_HOME" QT_QPA_PLATFORM=offscreen AEON_KEYRING=file "$APP/aeon" --self-test \
    | tee build/self-test.txt
rm -rf "$ST_HOME"
grep -q "self-test: 0 failed" build/self-test.txt || { echo "SELF-TEST FAILED"; exit 1; }

# ---- 5. leak gate on the onedir (hard gate) ----
"$VENV/bin/python" scripts/leak_check.py "$APP" ${OWNER_REPO:+--owner-repo "$OWNER_REPO"}

# ---- 6. AppImage ----
TOOLS="$ROOT/build/tools"; mkdir -p "$TOOLS"
if [ ! -x "$TOOLS/appimagetool" ]; then
  curl -fsSL -o "$TOOLS/appimagetool" "$APPIMAGETOOL_URL"
  echo "$APPIMAGETOOL_SHA256  $TOOLS/appimagetool" | sha256sum -c - >/dev/null
  chmod +x "$TOOLS/appimagetool"
fi
APPDIR="build/AppDir"; rm -rf "$APPDIR"; mkdir -p "$APPDIR/usr/lib"
cp -a "$APP" "$APPDIR/usr/lib/aeon"
cp packaging/linux/aeon.desktop "$APPDIR/aeon.desktop"
cp aeon.png "$APPDIR/aeon.png"
cp aeon.png "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/aeon/aeon" "$@"
EOF
chmod +x "$APPDIR/AppRun"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOLS/appimagetool" --no-appstream "$APPDIR" \
    "dist/Aeon-$VER-x86_64.AppImage" >/dev/null 2>&1 \
  || ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOLS/appimagetool" --no-appstream "$APPDIR" "dist/Aeon-$VER-x86_64.AppImage"

# ---- 7. .deb ----
DEB="build/deb"; rm -rf "$DEB"
mkdir -p "$DEB/DEBIAN" "$DEB/opt" "$DEB/usr/bin" "$DEB/usr/share/applications" \
         "$DEB/usr/share/icons/hicolor/512x512/apps" "$DEB/usr/share/doc/aeon"
cp -a "$APP" "$DEB/opt/aeon"
ln -s /opt/aeon/aeon "$DEB/usr/bin/aeon"
sed 's|^Exec=.*|Exec=/opt/aeon/aeon %U|' packaging/linux/aeon.desktop > "$DEB/usr/share/applications/aeon.desktop"
cp aeon.png "$DEB/usr/share/icons/hicolor/512x512/apps/aeon.png"
cp packaging/linux/copyright "$DEB/usr/share/doc/aeon/copyright"
SIZE_KB="$(du -sk "$DEB" | cut -f1)"
sed -e "s/@VERSION@/$VER/" -e "s/@SIZE@/$SIZE_KB/" packaging/linux/control.in > "$DEB/DEBIAN/control"
install -m 755 packaging/linux/postrm "$DEB/DEBIAN/postrm"
fakeroot dpkg-deb --build -Zxz "$DEB" "dist/aeon_${VER}_amd64.deb" >/dev/null

# ---- 8. leak gate on the packages too ----
"$VENV/bin/python" scripts/leak_check.py "dist/Aeon-$VER-x86_64.AppImage" "dist/aeon_${VER}_amd64.deb" \
    ${OWNER_REPO:+--owner-repo "$OWNER_REPO"}

(cd dist && sha256sum "Aeon-$VER-x86_64.AppImage" "aeon_${VER}_amd64.deb" > "SHA256SUMS-linux.txt")
echo "== done:"; ls -lh dist | grep -E "AppImage|\.deb|SHA256"

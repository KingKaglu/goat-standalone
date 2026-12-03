# Building Aeon

One version number: `VERSION` at the repo root. Each OS builds itself (no cross-compiling).

| Output | Built by | Contents |
|---|---|---|
| `dist/Aeon/` | both | PyInstaller onedir (`Aeon.exe` / `aeon`) |
| `dist/AeonSetup-<ver>.exe` | `build.ps1` | Inno Setup installer (per-user by default) |
| `dist/Aeon-<ver>-x86_64.AppImage` | `build.sh` | AppImage |
| `dist/aeon_<ver>_amd64.deb` | `build.sh` | Debian/Ubuntu package (`/opt/aeon`) |

## Linux
Needs Python 3.13, `uv` (or pip), git, cmake, a C++ compiler, `fakeroot`, `dpkg-deb`,
`libportaudio2`.
```bash
./build.sh                    # venv + engines + PyInstaller + self-test + leak gate + AppImage + .deb
./build.sh --skip-venv        # reuse .venv-build
OWNER_REPO=~/src/goat ./build.sh   # leak gate also derives personal markers from that checkout
```

## Windows
Needs Python 3.13, git, CMake + Visual Studio Build Tools (C++), Inno Setup 6.3+ or 7.
```powershell
.\build.ps1
.\build.ps1 -SkipVenv
```

## What the build does
1. Creates `.venv-build` from `python/requirements.txt` (silero-vad with `--no-deps`: its wheel
   pulls PyTorch, Aeon only reads the bundled ONNX).
2. `scripts/fetch_vendor.{sh,ps1}`: builds `whisper-server` from whisper.cpp **v1.9.6**
   (static, `GGML_NATIVE=OFF` so it runs on any x86-64 CPU, build paths mapped away) and
   downloads **Piper** 2023.11.14-2 (sha256 pinned).
3. PyInstaller with `packaging/aeon.spec`. Only an **allowlist** of files is bundled: the
   modules (no tests), fonts, icons, `phone.html`, starter skills, an empty `stt-fixes.json`.
4. `Aeon --self-test` on the frozen app in a throwaway data folder.
5. **Leak gate** `scripts/leak_check.py` — the hard gate. Scans every byte, including the
   compressed PyInstaller archives, for: the builder's login/home path, git identities of the
   owner's checkout (`--owner-repo`), every value in its `.goat-secrets.json` / `.env`, the
   phone token, distinctive lines of `memory.md` / journal / awareness notes, generic key
   shapes (`sk-ant-`, `AIza`, `ghp_`, PEM private keys) and forbidden file names. Any hit
   fails the build. Extra markers: `AEON_LEAK_MARKERS` (comma separated) or `--markers-file`.
6. Packages, then the leak gate again on the AppImage and .deb.

Speech models are **not** bundled: the app downloads them on first run with progress and a
sha256 check (`python/aeon_models.py`).

## CI
`.github/workflows/build.yml` builds both on `windows-latest` and `ubuntu-latest` when a tag
`v*` is pushed (the tag must equal `v` + `VERSION`) or when run by hand. It runs the offline
test suites, builds, installs the result, runs the installed app's self-test, the leak gate,
the invalid-key test and the uninstall/reinstall test, then uploads the installers as
**workflow artifacts**. It never creates a GitHub Release.

Optional repository secrets: `AEON_LEAK_MARKERS` (personal strings the leak gate must never
find), `ANTHROPIC_TEST_KEY` (a key with a tiny spend limit, enables one live Haiku call).

## Tests
```bash
cd python && python run_tests.py          # offline suites (no audio, network, API cost)
scripts/clean_env_test.sh dist/Aeon-<ver>-x86_64.AppImage   # packaged app, clean HOME, no Python/Claude on PATH
```
Run the suites without your own `GOAT_*` environment switches (e.g. `env -i HOME=... PATH=...`),
or they can mask failures.

## Dev mode
Running from source (`python python/aeon_main.py` or the old `goat_app.py`) keeps the
original layout: data next to the code, `.env` and `.goat-secrets.json` are read as key
sources. The installed app never reads them. Owner dev setup notes:
`docs/dev/SETUP-dev-windows.md`, `docs/dev/SETUP-dev-linux.md`.

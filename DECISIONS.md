# Aeon packaging — decisions log

Each entry: date, decision, why.

## 2026-11-25
- **Separate worktree** at `~/projects/aeon-release` on branch `release/aeon-app`, branched from
  `linux-port` HEAD (4ac0c36). The owner's working copy (`goat-standalone-master`) and the running
  `aeon.service` are never touched or restarted.
- **Baseline includes the uncommitted linux-port work** (17 modified files + Linux-port files
  that were untracked) copied as a patch, because that is the newest working state. Models
  (`stt/`, `tts/`), `.serena/`, `.phone/`, `workspace/`, logs and runtime state were not copied.
- **Commit identity**: the repo's existing `GOAT <noreply@goat.local>` identity via `git -c`,
  so no personal email ends up in public history and no global git config is changed.
- **Helper agents** (`.claude/agents/`): `aeon-auditor` (read-only audit), `aeon-dep-researcher`
  (verifies latest versions online), `aeon-leak-checker` (hard-gate leak scan of build outputs),
  `aeon-build-engineer` (builds/CI). Requested by the owner to split the work.

## 2026-12-03 (resumed; one session only — a second resumed session confirmed it stays out of the worktree)
- **Dependencies re-checked on PyPI 2026-11-30** (`pypi.org/pypi/<pkg>/json`). New since the audit:
  claude-agent-sdk 0.2.189 (bundles Claude Code 2.1.332), httpx 0.29.0, edge-tts 7.4.2,
  platformdirs 4.14.9. All taken. PySide6 stays **6.11.3** (6.12.0 still the latest; it crashed
  the window on Windows; 6.12.1 not released).
- **edge-tts 7.4.2 broke two private names** Aeon's persistent voice socket uses
  (`data_classes.TTSConfig` → `config.TTSConfig`, `communicate._SSL_CTX` → `network.SSL_CTX`).
  Fixed with a shim that accepts both instead of rolling back; verified live (socket synth 1.5 s).
- **Phone data was computed from the code folder** (`phone_server.DIR`, `goat_app.ROUTE_FILE`,
  phone uploads). In the installed app that is the read-only install dir. Now `GOAT_ROOT`
  (= repo root in dev, so dev behaviour is identical).
- **Voice "restart Aeon" in the installed app** relaunches the executable (`Aeon --restart`,
  via `systemd-run --user` on Linux when present) instead of the dev `.ps1`/`.sh` helpers.
- **Safety: GOAT_GUARDS is now set by the app from its own setting** (`confirm_risky`, default
  on, toggle in Settings → Safety). Found because the developer's shell exports
  `GOAT_GUARDS=off`; an inherited variable must never switch a user's confirm gates off.
- **Security fix: secret_paths compared real paths against unresolved folder names**, so a
  symlinked home (e.g. `~/projects` → `/data/projects`) let `~/.ssh`, `~/.claude` slip past
  the guard. Each protected folder now matches as written and as its real path. Aeon's own
  fallback key files (`keys.enc`, `keys.key`) are on the never-read list.
- **Tests run with every inherited `GOAT_*` variable removed** and an isolated HOME
  (`.work/testhome`), so the owner's personal switches cannot mask or cause failures.
- **No push credentials / no Docker on this machine** (gh logged out, HTTPS + SSH push
  refused). Work continues locally; pushing needs the owner to run `gh auth login`.
  Windows can only be built/tested by the GitHub Actions workflow once the branch is pushed.

### 2026-12-03 (later)
- **Fable 5.1 → Fable 5.2** (`claude-fable-5-2`): the current Fable, cheaper ($8/$40 vs $10/$50
  per MTok). Saved configs that picked "fable 5.1" are migrated by `WORK_OPTS_RENAMED`.
- **New installs default the working + hard lanes to Opus 5.5**, not Fable. Aeon now runs on the
  user's own key, and Fable costs 2x Opus per token. Fable stays one click away in the drawer.
  Talk stays Sonnet 5.5; the key test uses Haiku 5.5 (cheapest; 1 token).
- **No audio device must not crash the app.** A clean `env -i` run showed `goat_app` failing at
  import (`sounddevice` raises PortAudioError when no sound server is reachable). `audio_io` now
  imports sounddevice defensively and falls back to `NullStream`, a 10 ms silent stand-in that
  drives the same callback, so all timing logic keeps working. The watchdog retries a real device
  every 10 s; the UI shows "No microphone or speaker found — type to Aeon for now". The wizard's
  mic/speaker tests import sounddevice inside their `try` too.
- **Linux browser profiles and keyrings added to the never-read list** (`secret_paths`):
  Chrome, Chromium, Brave, Edge, Firefox (incl. snap), `~/.local/share/keyrings`,
  `~/.password-store`. The list only had the Windows locations.
- **User-facing "GOAT" left in wake hints** ("say GOAT to talk to me") → "Aeon".
- **opencv-python → opencv-python-headless 5.1.0.95**: the GUI build bundles its own Qt plugins
  which clash with PySide6's; Aeon only uses cv2 for image math.
- **Leak gate design**: markers are derived at build time from the owner's checkout (never stored
  in the repo), it reports labels not values, and it scans inside the PyInstaller archives,
  the AppImage and the .deb. Lines from memory notes that also occur in Aeon's own source are
  dropped as template text (they caused false positives, not leaks).
- **Support CLI** (`--self-test`, `--voice-check`, `--check-key`, `--delete-my-data`, `--out`):
  what the CI and the uninstaller drive. `--check-key` reads the key from stdin so it never
  shows in a process list.
- **Intermittent hang in the full offline suite (open item).** In about one of every full
  `run_tests.py` run, one suite stalls past the 240 s limit — a different suite each time
  (voice_latency, barge_gaps, barge_acoustic, echo_rescue, side_talk, and the goat_app import
  check). Every one of them passes alone and in loops (25-36 repeats). No network call, lock or
  lingering child process was found at import. The runner now dumps the stack with SIGABRT and
  retries once, reporting "[flaky: hung once, passed on retry]"; the packaged-app tests are not
  affected.
- **Fixed for Windows: crash at import when the install path contains `\g`, `\1`, …**: the
  RESTART prompt line put `sys.executable` into an `re.sub` template. Found by CI.
- **Fixed: Georgian "recently heard" right after boot.** `stt_whisper._ka_at = 0.0` meant
  "never", but it is compared with `time.monotonic()` (≈ uptime), so for the first 5 minutes
  after a reboot Aeon behaved as if Georgian had just been spoken (no sticky English, extra
  Georgian checks). Found by a fresh CI runner; now `-inf`, with a regression test.
- **Dev self-update no longer crashes when its Python is missing** (`self_update._run`
  returns 127). The installed app never self-updates.
- **Fixed: the same "0.0 = just now" bug in three more places**, found by running every suite
  with a simulated 30 s uptime (`.work/youngsite/sitecustomize.py`, as on a fresh CI runner or
  right after a reboot): stalled jobs were never announced (`stuck_at`), Claude's notes to the
  voice were dropped (`last_note`), and **the voice lock let an "unsure" voice through**
  (`_voice_ok_t`). All now start at `-inf`. `_limit_hit_at` looked similar but uses wall-clock
  `time.time()`, where 0.0 correctly means "long ago".
- CI `test_self_update` "LIVE" check stays red on Windows: it runs the owner's dev engine from a
  hard-coded Python path. Dev-only; the installed app never self-updates.

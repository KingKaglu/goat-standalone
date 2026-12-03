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

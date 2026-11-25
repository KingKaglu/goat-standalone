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

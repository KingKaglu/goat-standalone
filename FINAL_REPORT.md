# Aeon 0.9.0 — final report

Branch `release/aeon-app` (pushed; not merged, not tagged, no release).
Every line below was run; "unverified" means it was not run, with the reason.

Where the evidence comes from:
- **Linux local**: this machine (Ubuntu, x86-64) — the final AppImage/.deb from `build.sh`.
- **Linux CI / Windows CI**: GitHub Actions `ubuntu-latest` / `windows-latest`, workflow
  "Build Aeon". Final green run on the fixed code: **47040997409** (both jobs success; earlier green runs 47034805483, 47036477172, 47038620844).
  No Windows machine was available, so Windows evidence is CI only.

## Release self-tests (goal §6)

| # | Test | Linux | Windows |
|---|---|---|---|
| 1 | Clean env, no Python/Claude Code: install, wizard, voice turn | **PASS** (local: `scripts/clean_env_test.sh` on the AppImage — fresh HOME, PATH without python/pip/claude/node (shims log any call: none), self-test, models downloaded + sha256, Piper → **bundled** whisper-server on a private port heard "Hello, Aeon, please open the calculator.", wizard shown) · CI: .deb installed on a clean runner, installed self-test 0 failed | **PASS (CI)**: installer run silently on a clean runner, installed `Aeon.exe --self-test` 0 failed. Wizard and voice turn: **unverified** (no audio device/display interaction on the runner) |
| 1b | Live text turn with a real key | **unverified** — no Anthropic API key on this machine and no `ANTHROPIC_TEST_KEY` CI secret. The key path up to the API is tested (#2 gets a real 401 from Anthropic) | **unverified** (same) |
| 2 | Invalid key → friendly message, no crash | **PASS** local + CI: real 401 → `auth: Anthropic didn't accept this key…`, exit 1, no traceback (also Georgian text) | **PASS (CI)**, same message, exit 1 |
| 3 | Leak check (hard gate) | **PASS** on the onedir (1,135 MB), AppImage and .deb (2,689 MB), markers derived from the owner's checkout (357) + key shapes + forbidden names. Positive control caught 4/4 planted leaks | **PASS (CI)** on the build and on the installed folder (CI has no owner checkout, so only key shapes, forbidden files and `AEON_LEAK_MARKERS` if set) |
| 4 | Every inventory feature | see table below | see table below |
| 5 | Phone: new token works, old rejected | **PASS** `test_aeon_phone_token` 11/11 (real HTTPS server: new token logs in, wrong → 401, rotate → old 401 / new OK, sessions cleared, second install gets its own token) | **PASS (CI)** `test_aeon_phone_token` 11/11 on windows-latest |
| 6 | Uninstall/reinstall keeps settings unless delete chosen | **PASS (CI)** `.deb`: remove keeps `~/.local/share/aeon`, reinstall finds the setting, `aeon --delete-my-data --yes` removes it | **PASS (CI)** Inno: silent uninstall keeps `%APPDATA%\Aeon`, reinstall finds it, `/DELETEDATA=1` removes it |
| 7 | Startup + first voice reply vs dev | **measured** (below) | **unverified** (no Windows machine) |

### 7. Performance, frozen vs dev (Linux local, same machine, warm cache)
| | frozen (installed app) | dev (source) |
|---|---|---|
| `--version` (process start) | 0.16–0.20 s | 0.02 s |
| `--self-test` (imports every module, Qt offscreen) | 1.20–1.28 s | 0.85–1.02 s |
| Offline voice: Piper synth of a 3 s sentence | 0.29–0.30 s | 0.29 s |
| Bundled whisper-server cold start | 0.5 s | 0.5 s |
| Speech recognition of that sentence (CPU, base.en) | 0.68 s | 0.67 s |

So the packaged app pays ~0.2–0.4 s once at start (unpacking), and voice latency is the same.
The cloud part of a reply (Claude / Edge TTS) depends on the network and the key, and was not
measured without a key.

## Feature inventory results

Legend: **PASS** = test run and passed · **degrades** = tested that it fails safely with a
message · **unverified** = not run (reason).

| Area | Feature | Linux | Windows | Evidence |
|---|---|---|---|---|
| Voice | Duplex audio, VAD, endpointing, barge-in, AEC | PASS | CI | `test_barge_gaps`, `test_barge_doubletalk`, `test_audio_resilience`, `test_echo_rescue`, `test_voice_latency` (offline, simulated audio). Real-room barge test needs the owner's recordings (not shipped): skipped |
| Voice | No microphone / no sound server | degrades | unverified | starts in typing mode with a message, retries every 10 s (tested with no PulseAudio) |
| Voice | Streaming TTS (Edge) | PASS | unverified | `--voice-check` online voice, persistent socket (edge-tts 7.4.2 shim) |
| Voice | Piper offline fallback | PASS | unverified | `--voice-check` on the frozen app |
| Voice | Wake word / name-only | PASS | CI | `test_side_talk`, `test_smoke` |
| STT | whisper.cpp (bundled, v1.9.6) | PASS | built in CI | clean-env voice check on a private port |
| STT | Georgian chain / upgrade | PASS (offline fakes) | CI | `test_stt_live`, `test_stt_local_stream`, `test_stt_sticky`; real Georgian ear needs a Gemini key: unverified |
| Brains | Model router (Sonnet 5.5 talk / Opus 5.5 work / Fable 5.2 / Haiku 5.5) | PASS | CI | `test_brain_route`, `test_engine_router` 143/143, `test_two_brains` 103/103 |
| Brains | Persistent session + prompt caching | PASS (offline parts) | CI | session rotation/handoff in `test_engine_router` (context economy), engine reconnect in `test_engine_reconnect`. Real resume + cache hits need a key: **unverified** |
| Tasks | Voice → working brain routing + task states | PASS | CI | `test_task_router`, `test_acceptance_handoff` 11/11, `test_no_dead_ends` |
| Skills | Auto-load incl. content-studio | PASS (seeding) | CI | frozen app first launch seeds `content-studio`, `remember`, `skill-creator` into `<data>/workspace/.claude/skills` (where the engine loads skills); `test_aeon_app` asserts it. The engine actually using a skill needs a key: **unverified** |
| Phone | Server, login, token rotate, per-install cert | PASS | CI source run | `test_phone_server`, `test_aeon_phone_token`. Screen capture to the phone needs a display: fails on headless runs, passes with a display |
| Safety | Confirmations, shell gate, secret paths | PASS | CI | `test_action_policy`, `test_guards`, `test_secret_guard`, `test_voice_hands_safety` (now incl. Linux browser profiles/keyrings) |
| Keys | keyring / encrypted fallback, last-4 UI, redaction | PASS | PASS (CI self-test) | frozen self-test on both OSes |
| Wizard / help | en + ka, 7 help tabs, key test | PASS | CI | `test_aeon_app` 79/79 (5 of 6 local runs; one run had 1 unexplained failure that did not recur); clean-env "wizard shown" |
| Tools | hands, desk, mail, trade, watchers, awareness, games | PASS (offline) | CI | `test_voice_hands`, `test_desk_hands`, `test_trade_hands`, `test_watchers`, `test_awareness`, `test_sight_games`, `test_game_mind` |
| Self-update | | n/a | n/a | no-op in the installed app (updates = new installer) |

### Offline source suites (46)
- **Linux local** (clean `env -i`, latest code): 43–44/46. Remaining: `self_check` (dev-only
  preflight that wants the owner's models in the source tree — not part of the app),
  `test_phone_server` screen capture (no display under `env -i`; passes with a display), plus
  an **intermittent harness hang** (one random suite per full run stalls; every suite passes alone
  and on retry — documented in DECISIONS.md, runner now retries once and dumps the stack).
  The whole suite was also run under a simulated 30 s uptime (fresh boot): 43/46 — the same
  explained failures plus `test_voice_id` (the voice-lock bug below), which was then fixed and
  passes under both clocks when run on its own. The full fresh-boot run was not repeated.
- **Linux CI** (run 47040997409): 44/46 — `self_check` (dev-only, see above) and
  `test_phone_server` screen capture (no display on the runner).
- **Windows CI** (run 47040997409): 44/46 — `self_check` (dev-only) and `test_self_update`
  "LIVE" (runs the owner's dev engine from a hard-coded Python path; the installed app never
  self-updates). Everything else passes on Windows, including the phone token, router,
  task routing, voice lock, STT and safety suites.

## Bugs found and fixed by this test loop
1. App crashed at start without a sound server (now typing mode + message).
2. **Windows**: crash at import when the install path contains `\g`, `\1`… (prompt rewrite used
   `re.sub` with the exe path as a template). Found by CI.
3. "0.0 = never" timestamps compared with `time.monotonic()` (≈ uptime) misbehaved in the
   first minutes after boot: STT thought Georgian was just spoken, stalled jobs were never
   announced, Claude's notes to the voice were dropped, and **the voice lock let an "unsure"
   voice through**. Found by fresh CI runners, then by running every suite with a fake 30 s
   uptime.
4. Protected folders bypassed through symlinks; Linux browser profiles/keyrings unprotected.
5. Phone data dir, restart command, user-facing "GOAT" wake hints, help text promising a
   voice command that didn't exist.
6. `/tmp` (tmpfs) filled during the leak scan; build and tests now use their own temp dirs.
7. Test-harness issues: inherited `GOAT_*` variables, a flaky 0.1 s sleep, a voice check
   that borrowed the developer's own whisper-server on port 3781.

## Blockers / not done
- **Live API turn (text and voice) unverified on both OSes**: needs a key. Add a key with a
  tiny spend limit as the `ANTHROPIC_TEST_KEY` repository secret and re-run the workflow.
- **Windows interactive checks unverified** (wizard, microphone, voice, phone from a real
  phone, startup timing): no Windows machine; CI covers build/install/self-test/uninstall.
- Installers are unsigned (SmartScreen / no notarization).

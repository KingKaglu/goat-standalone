# Aeon packaging audit

Audit of the GOAT codebase (branch `linux-port` @ 4ac0c36 plus its uncommitted work) before it
was turned into the installable **Aeon** app, 2026-11-25. Three read-only helper agents produced
the raw findings (feature inventory, personal-data scan, dependency versions). This file merges
them. The **Release** column says what this branch (`release/aeon-app`) did about each item.

Status key: **both** = Windows and Linux code paths exist · **Win-only** / **Linux-only** ·
**broken-Linux** = runs on Linux but does nothing useful · **owner-only** = depends on the
owner's private setup · **unverified** = can't be proven from code alone.
The audit only read the code. Test results are in `FINAL_REPORT.md`.

## 1. Feature inventory

### 1.1 Voice mode
| Feature | Entry point | Needs | Status | Release |
|---|---|---|---|---|
| Duplex audio 16 kHz | `audio_io.py:342 DuplexAudio`; devices `:154` (WASAPI) / `:167` (Linux) | sounddevice/PortAudio | both | ships; Linux needs `libportaudio2` (deb dependency) |
| Silero VAD | `audio_io.py:182 SileroVAD` (onnxruntime, ONNX from `silero_vad`) | — | both | ships; silero-vad installed `--no-deps` (its wheel pulls PyTorch) |
| Smart endpointing | `endpoint.py:45 sounds_finished`, `goat_app.py:2399` | — | both | ships; wake-only pattern now also "Aeon" / "ეონ" |
| Barge-in (vote, duck, confirm) | `audio_io.py:15-155` | — | both (Linux gate tuned for a headset) | ships |
| AEC (WebRTC AEC3) | `audio_io.py:214 WebRtcCanceller` (livekit APM) | livekit wheel | both | ships |
| Loopback reference | `audio_io.py:245 LoopbackTap` (soundcard) | — | both (Linux unverified) | ships; degrades if missing |
| Streaming TTS (Edge) | `tts_edge.py`, `goat_app.py:1420 TtsPipeline` | Microsoft Edge TTS (no key), edge-tts 7.3.1 private internals | both | ships, pinned |
| ElevenLabs TTS (optional) | `tts_edge.py:470` | ElevenLabs key | both | optional key slot |
| Piper offline fallback | `tts_piper.py:75 PiperResident` | piper binary + `.onnx` voice (not in git) | both | voice downloaded on first run (checksum); binary bundled |
| Gemini Live voice | `live_talk.py:119 LiveTalk` | Gemini key | both | optional key slot; without it Claude speaks (one-brain mode) |
| Thinking sound | `thinking_sound.py:23` | — | disabled since 2026-10-20 (dead) | unchanged |
| Music ducking | `music_duck.py:16` | pycaw (Win) / pactl (Linux) | both | ships |
| Voice ID / voice lock | `voice_id.py:216`, gate `goat_app.py:2918` | WeSpeaker ONNX models (~50 MB, not in git) | both, only with models | off until models are downloaded; voiceprint stays in the data dir |
| Wake word / name-only / side talk | `goat_app.py:643`, `side_talk.py:121` | — | both | answers to "Aeon" and "GOAT" |

### 1.2 Speech-to-text
| Engine | Entry point | Needs | Status | Release |
|---|---|---|---|---|
| One door + chain | `stt.py:66 transcribe` | — | both | ships |
| whisper.cpp CPU base.en | `stt_whisper.py:120 ensure_server` | whisper-server binary + `ggml-base.en.bin` | both | binary bundled per OS; model downloaded on first run |
| whisper.cpp GPU large-v3-turbo | `stt_whisper.py:69-74` | CUDA build + 870 MB model | both, English only | optional download; off without CUDA |
| Georgian chain | `stt_whisper.py:547 _georgian` | see below | both | ships |
| **Georgian STT upgrade**: local FastConformer | `stt_fastconformer.py:62` | model in `stt/fastconformer-ka/` (not in git) | both | optional download in Settings; with no Georgian engine, Georgian mode says so |
| Gemini Live/REST Georgian ear | `stt_live.py` | Gemini key | both | uses optional Gemini slot |
| ElevenLabs Scribe / Gladia | `stt_gladia.py` | keys | both | optional key slots |
| ElevenLabs realtime ear | `stt_realtime.py:56` | ElevenLabs key | both | optional |
| Learned STT fixes | `stt-fixes.json` | — | both | **was personal (56 of the owner's fixes)**; ships empty, per-user copy in the data dir |

### 1.3 Brains and model routing
| Feature | Entry point | Status | Release |
|---|---|---|---|
| Two brains (Gemini voice + Claude worker) | `goat_app.py:151`, `:2075` | both | falls back to one brain (Claude speaks) without a Gemini key |
| REST voice fallback | `talk_brain.py:447 GeminiTalk` | both | ships |
| **Model router** (talk / task / deep → Sonnet / Opus; Haiku for reflections) | `brain_route.py:140`, `task_router.py:261`, `goat_app.py:103-133`, `episodes.py:35` (Haiku) | both | ships; models stay current (Opus 5.5, Sonnet 5.5, Haiku 5.5, Fable 5.1 with credit probe) |
| Fable gate | `talk_brain.py:1119` | both | ships; with API billing Fable is probed like before |
| Effort routing | `goat_app.py:186-206` | both | ships |
| local_llm (Gemini over OpenAI endpoint) | `local_llm.py` | **dead code** (no importer) | kept, unused |

### 1.4 Auth and keys
| Credential | Before | Release |
|---|---|---|
| **Claude** (worker, Haiku, Fable probe) | **owner's Claude Code login** (CLI OAuth in `~/.claude`), no API key anywhere | `aeon_engine.engine_env()`: user's `ANTHROPIC_API_KEY` from the keychain, `CLAUDE_CONFIG_DIR=<data>/engine`, OAuth/auth-token vars scrubbed. claude.ai login is never used |
| Gemini | env, then `.goat-secrets.json` | `aeon_keys.get("gemini")` |
| ElevenLabs / Gladia | env, then `.goat-secrets.json` | `aeon_keys` slots |
| Own email for Gmail | `GOAT_MY_EMAIL` / `my_email` | setting (not a secret), empty by default |
| Phone token, sessions, VAPID, TLS | `.phone/` in the repo root | per-install, generated on first run in `<data>/.phone/` |
| `.env` | not read anywhere | dev mode only (`aeon_keys._dotenv`) |

### 1.5 Session, caching, tasks
| Feature | Entry point | Status | Release |
|---|---|---|---|
| **Persistent session** | `goat_app.py:81 SESSION_FILE`, `:1329 saved_session_id`, `resume=` | both | session file in the data dir; engine transcripts in `<data>/engine` |
| **Prompt caching** | automatic CLI caching kept warm by `_warm_up`; cold rotation `goat_app.py:1376` reads `~/.claude/projects` | both | `session_weight` must read `<data>/engine/projects` (fixed with CLAUDE_CONFIG_DIR) |
| **Voice → worker routing** | `goat_app.py:4259 _give_worker`, `:4454 _direct_job`; tools `hand_to_worker`/`message_worker`/`stop_worker` | both | ships |
| **Task states** | `talk_brain.py:828 WorkerWatch` → `running` / `done` / `failed` / `limit` / `stopped` / `lost` | both | ships; one job at a time, new orders become notes |

### 1.6 Skills
| Feature | Status | Release |
|---|---|---|
| **Skills auto-load** (`goat_app.py:5925`, from `workspace/.claude/skills`) | both, but the repo shipped **no** skills (workspace is gitignored) | starter skills bundled in `skills/` and copied into `<data>/workspace/.claude/skills` on first run |
| **content-studio** | **no skill by that name exists** anywhere. Content work lives in the owner's `video-studio`, `imagine`, `remotion-*`, `remove-background`, `post-short` | the generic content skills ship as the **content-studio** set (see DECISIONS.md). `post-short` needs the owner's private Shorts Maker app and does not ship |
| Reflex lane | `reflex.py:1025` | both | ships; owner's project URL removed |
| Device reflex | `device_reflex.py` | both | ships |

### 1.7 Phone client
| Feature | Entry point | Status | Release |
|---|---|---|---|
| HTTPS + WS server :8797 | `phone_server.py:937` | both | ships, data in `<data>/.phone` |
| Page / PWA | `phone.html` | both | bundled read-only |
| Auth, rate limit, sessions, pairing QR | `phone_server.py:1099`, `:465`, `:344`; `phone_qr.py` | both | per-install token + self-signed cert on first run |
| LAN gate | `phone_server.py:198` | both | ships |
| Firewall rule | `phone_server.py:566` | **Win-only** (Linux: manual ufw) | Inno installer adds the rule; Linux: documented |
| Tailscale TLS | `phone_server.py:592` | both | optional |
| Push notifications | `phone_server.py:1432` | both | ships |
| Phone hands (Android control) | `phone_hands.py` | needs the owner's Android bubble app (not shipped) | degrades: "the Aeon phone app isn't installed" |

### 1.8 Tools
| Tool | Entry point | Status | Release |
|---|---|---|---|
| `computer` (screen) | `screen_tools.py:602`, `screen_hands_win.py` / `screen_hands_linux.py` | both (Linux: ydotool + portal + AT-SPI + GNOME extension) | ships; extension renamed `aeon-hands@aeon-app` |
| `browser` (CDP) | `screen_tools.py:894`, `screen_browser.py` | both | ships |
| `game`, game_pilot, game_hands | `game_mind.py:121`, `game_pilot.py:61`, `game_hands.py:199` | both | ships (needs Gemini key) |
| screen_sense / fast_hands (UIA+OCR / AT-SPI+tesseract) | | both | Linux needs `tesseract-ocr` |
| screen_policy (risky clicks) | `screen_policy.py:105` | both | ships, on |
| live_eyes | `live_eyes.py:595` | **Win-only** by design | Linux: off, sight via snapshots |
| live_view | `live_view.py:104` | both | ships |
| desk_hands (`write_file`, `save_chat_log`, `work_hours`) | `desk_hands.py:486` | both; `work_hours` reads a `Work-Hours-Pay` workbook (owner's format) | ships; work_hours says plainly when no workbook exists |
| mail_hands (Gmail compose) | `mail_hands.py` | both, Wayland unverified | ships |
| trade_hands (Binance demo journal) | `trade_hands.py:196` | both | ships (empty journal) |
| voice_hands (`find_files`, `read_file`, `list_folder`, `open_path`, `phone`, `web_search`, `where_am_i`, `terminal_claude`, `browser_history`) | `voice_hands.py:801` | both, except `browser_history` **broken-Linux** (Windows profile paths only) | Linux browser profiles added (Chrome/Chromium/Brave/Edge under `~/.config`) |
| watchers, power watch | `watchers.py:30` | both | ships |
| awareness / goals / inner_life / episodes / body_sense | | both | ships; Haiku reflections bill the user's key (`GOAT_AWARE_THINK`), lowered to `dry` by default in the app |
| self_update | `self_update.py:230` | both | **no-op in the frozen app**; updates = new installer |
| child_guard / close_guard / guards / action_policy / secret_paths | | both | on. **New:** in the app every shell command that isn't read-only needs the user's yes |
| restart / watchdog / rollback | `restart-goat.ps1`, `restart-aeon.sh`, `self_check.py` | per OS, scripts | app: restart re-launches the executable; self-edit/rollback is dev-only |
| Doctor, metrics | `goat_doctor.py`, `metrics.py` | both | ships |

### 1.9 UI
| Feature | Status | Release |
|---|---|---|
| Qt window, bubble, island, palette, 8 themes | both (Linux via XWayland) | ships |
| Settings | both | + API keys page (last 4 chars), language, safety |
| Tray | none (bubble/island stand in) | unchanged |
| Launchers | Win `GOAT.bat`→`.vbs`; Linux `start-aeon.sh`→systemd unit | app: `Aeon.exe` / `aeon` executable, Start-menu / `.desktop` entry |

## 2. Dependencies
Every number was fetched on 2026-11-25 (PyPI JSON, GitHub releases, jrsoftware.org, python.org).

| Package | Was installed | Latest stable | Action |
|---|---|---|---|
| sounddevice | 0.5.6 | 0.5.6 | current |
| numpy | 2.5.5 | 2.5.5 | current |
| scipy (tests only) | 1.18.1 | 1.18.1 | current |
| silero-vad | 6.2.3 | **6.3** | bumped (no-deps) |
| livekit | 1.3.0 | 1.3.0 | current |
| claude-agent-sdk | 0.2.188 | 0.2.188 | current; floor raised to 0.2.188 |
| httpx | 0.28.1 | 0.28.1 | current |
| edge-tts | 7.3.1 | 7.3.1 | current (`drm.py`, `constants.py` still in the wheel) |
| soundfile | 0.14.0 | 0.14.0 | current |
| **PySide6** | 6.11.3 | **6.12.0** | **kept at 6.11.3**: 6.12.0 crashed the window on Windows (access violation, 2026-11-01). The unreleased 6.12.1 changelog has PYSIDE-3424 (Py_None refcount), a plausible fix. Retest when 6.12.1 ships |
| psutil | 7.2.2 | 7.2.2 | current |
| comtypes / pycaw / pywin32 / dxcam / winrt-* | — | 1.5.0 / 20260927 / 312 / 0.3.0 / 4.2.1 + `4!10.0.28000.2957` | Windows-only, resolved fresh in CI |
| mss | 10.2.0 | 10.2.0 | current |
| pywebpush / py-vapid | 2.5.0 / 1.9.6 | same | current |
| onnxruntime | 1.32.0 | 1.32.0 | current |
| pillow | 13.0.0 | 13.0.0 | current |
| opencv-python | 5.1.0.95 | 5.1.0.95 | current |
| segno / soundcard / websocket-client / websockets | 1.6.6 / 0.4.6 / 1.9.2 / 17.4 | same | current |
| aiohttp / cryptography | 3.14.5 / 50.0.2 | same | current |
| pytesseract / jeepney | 0.3.13 / 0.9.0 | same | current |
| **platformdirs** (new) | 4.14.8 | 4.14.8 | added |
| **keyring** (new) | — | 25.7.0 | added (+ secretstorage on Linux) |
| **pyinstaller** (build) | — | 6.22.3 (+ hooks-contrib 2026.10) | build only |
| Python | 3.13.9 | 3.13.18 (3.14.10, 3.15.2 also stable) | **stay on 3.13**: PySide6 6.11.3, winrt and dxcam wheels are all cp313 |
| Inno Setup | — | 7.1.1 | CI |
| appimagetool | — | 1.9.1 | CI |
| whisper.cpp | local build | v1.9.6 | CI builds `whisper-server` from v1.9.6 |
| Piper | piper-linux binary | piper1-gpl 1.8.0 | binary kept for both OSes (rhasspy 2023.11.14-2 release assets); voice models downloaded |

System packages (Linux): `libportaudio2`, `libxcb-cursor0` (Qt xcb), `tesseract-ocr`, `pulseaudio-utils`,
`playerctl`, `libnotify-bin`, `at-spi2-core`, optional `ydotool`, `xdotool`, `brightnessctl`, LibreOffice.

## 3. Hardcoded paths, usernames, OS-specific calls

### 3.1 Paths and usernames (all fixed on this branch)
| Item | Where | Fix |
|---|---|---|
| `C:/Users/<owner>/projects/goat-standalone-master` | PERSONA (`goat_app.py:390-425`), docstrings (`goat_doctor.py:5`, `make_icon.py:8`, `self_check.py:22`, `ui_qt.py:3`), ~12 tests | `<AEON_HOME>` placeholder, filled with the data dir at runtime |
| State written next to the code | `.talk-quota.json`, `.fable-gate.json`, `.goat-name-only`, `metrics.jsonl`, `screen-actions.jsonl`, `live-shot.png`, `.update-*.json`, `.engine-up`, `.stt-rt-broke.json`, logs | `goat_paths.state()` / `log()` (data dir in app mode) |
| Modules computing ROOT from `__file__` | episodes, goals, inner_life, awareness, body_sense, device_reflex, phone_hands, trade_hands, phone_server, goat_doctor, voice_id, game_pilot, desk_hands, stt_fastconformer | `goat_paths.GOAT_ROOT` / `WORKSPACE` |
| Owner handle in IDs | `linux/aeon-hands@kingkaglu`, `org.kingkaglu.AeonHands`, AppUserModelID `KingKaglu.GOAT`, test `com.kingkaglu.goat` | `aeon-hands@aeon-app`, `org.aeonapp.AeonHands`, `Aeon.Desktop`, `com.example.aeon` |
| Windows paths | `phone_server.py:592` Tailscale exe, `screen_browser.py:45-54`, `self_update.py:36`, `SystemDrive` | guarded per OS; acceptable |
| `py -3.13` | `self_check.py:40`, `.ps1`/`.vbs` launchers, printed hints | dev-only; the app has its own executable |

### 3.2 OS-specific calls
Every call below sits behind `sys.platform` / `os.name` / try-except.
- **Windows:** `ctypes.windll` (close_guard, child_guard, live_eyes, device_reflex, game_*, inner_life,
  reflex, screen_hands_win, live_view, phone_ctl, local_hands, reflex_index, phone_server, ui_qt);
  `winreg` (device_reflex, inner_life); `win32com` (desk_hands Excel); comtypes UIA (fast_hands,
  screen_sense, screen_tools, music_duck, phone_ctl); pycaw; winrt OCR + media; dxcam;
  PowerShell subprocesses (battery, firewall, net profile, brightness, restart);
  `netsh`; `os.startfile`; `.ps1`/`.bat`/`.vbs` launchers.
- **Linux:** xdotool, ydotool, gnome-extensions, pactl, wpctl, playerctl, gsettings, nmcli,
  bluetoothctl, brightnessctl, loginctl, busctl, gdbus, jeepney D-Bus, systemd-run, systemd-inhibit,
  notify-send, wl-copy/xclip, gio/xdg-open, gnome-control-center, soffice + python3-uno, tesseract.
- **Audio APIs:** WASAPI via sounddevice (Win), PipeWire/Pulse ALSA devices (Linux), soundcard
  loopback, WebRTC APM (livekit).
- **Not handled on Linux (before):** `browser_history` (fixed), live_eyes (by design), firewall
  (documented), `GOAT_SCREEN` kill switch read only by the Windows half, "PowerShell" in the worker's
  tool list on Linux (filtered out on Linux now).

## 4. Secrets and where they are read
No hardcoded key in any tracked file, and none in git history (`AIza`, `sk-`, `sk-ant-`, `ghp_`,
PEM private keys: 0 matches).
Read sites (before → now): `local_llm.py:95`, `talk_brain.py:119`, `stt_gladia.py:83-94` →
`aeon_keys`; `mail_hands.py:42-58` (email, not a secret); `.phone/token.txt` (phone_server,
phone_hands, voice_hands, device_reflex, phone_qr) → `<data>/.phone`; certs and VAPID →
`<data>/.phone`. Gemini Live puts the key in the WebSocket URL (`live_talk.py:208`, Google's
documented form). Every print goes through the redacting stdout wrapper, so the key never
reaches a log.

## 5. Personal data that must never ship
| Item | Where | Size | Release |
|---|---|---|---|
| Long-term memory | `workspace/memory.md` | 1.5 KB | not in git; build copies an allowlist only |
| Conversation log | `workspace/transcript.jsonl` | 95 KB | same |
| Diary, thoughts | `workspace/journal/` | 12 KB | same |
| Awareness stream, goals | `workspace/awareness/` | 28 KB | same |
| File index | `workspace/file-index.json` | 7.6 KB | same |
| Content (songs, images, video studio 1.1 GB, Android app 283 MB, redesign) | `workspace/*` | | same |
| **Personal skills** | `workspace/.claude/skills/` (imagine, post-short, remotion-*, remove-background, video-studio) | 2.6 MB | generic ones reviewed and copied into `skills/` (content-studio set); `post-short` excluded |
| Phone login token, TLS key, Tailscale cert/key, pairing, sessions, URL | `.phone/` | 52 KB | never copied; per-install generation |
| API keys + own email | `.goat-secrets.json` | 78 B | never copied |
| Runtime state | `.episodes.json`, `.inner_life.json`, `.plan_usage.json`, `.goat-session-py`, `python/.fable-gate.json`, `python/.update-state.json` | small | never copied |
| Logs | `python/goat-crash.log` (377 KB), `goat-app.log*`, `restart-goat.log` | | never copied |
| Metrics, screen actions | `python/metrics.jsonl` (206 KB), `screen-actions.jsonl` | | never copied |
| Desktop screenshot | `python/live-shot.png` | 440 KB | never copied |
| Code backup with the old persona | `python/.self-backup/last-good/` | 1.5 MB | never copied |
| UI settings | `ui-config.json` | 358 B | defaults generated instead |
| Knowledge graph from personal docs | `graphify-out/` | 33 MB | never copied |
| **Tracked, personal:** `stt-fixes.json` | his corrections (project, bank, accounts) | 2 KB | emptied |
| **Tracked, personal:** `python/testdata/aec/him_long.wav`, `him_stop.wav` | the owner's voice | 190 KB | replaced with synthetic Piper speech |
| **Tracked, personal:** `python/voice-knowledge-*.json` | test outputs with home paths | | deleted |
| **Tracked, personal:** persona text | `goat_app.py` PERSONA/WORKER/LANG/COVER/TALK, `talk_brain.py:129-220` TALK_SYSTEM + tool texts, `local_llm.py` PERSONA, `episodes.py` SYSTEM, `inner_life.py` REFLECT_SYSTEM, `game_mind.py` SYSTEM, `task_router.py`, `screen_tools.py`, `guards.py` regexes, `close_guard.py`, `side_talk.py`, `desk_hands.py`, `mail_hands.py` | | rewritten (`scripts/depersonalize.py` + hand edits) |
| **Tracked, personal docs:** `STATE.md` (tailnet hostname at :736, OneDrive path, travel, family), `STATE-archive.md`, `AUDIT.md`, `PLAN.md`, `JARVIS-UPGRADE-PLAN.md`, `ROADMAP.md`, `CLAUDE.md`, `docs/plans/` | | | **never bundled** into a build (allowlist). They stay in the repo: they were already public on `master` |
| **Git history:** the owner's personal Gmail address as author of 16 commits | | | already public on `origin/master`; pushing this branch adds no new exposure. Rewriting public history is out of scope (would need a force-push to master) — owner's call |
| Owner's Claude Code data | `~/.claude/` | | never read by the app (`CLAUDE_CONFIG_DIR` isolation) |

# Aeon 0.9.0 — first installable release (draft, not published)

Aeon is a voice-first desktop assistant for **Windows 10/11** and **Linux (x86-64)** that runs
on **your own Anthropic API key**. No Python, Claude Code or Claude.ai subscription needed.

## Downloads
| OS | File |
|---|---|
| Windows | `AeonSetup-0.9.0.exe` (per-user install, no admin needed) |
| Linux | `Aeon-0.9.0-x86_64.AppImage` (any distro) · `aeon_0.9.0_amd64.deb` (Ubuntu 24.04+ / Debian 13+) |

Checksums: `SHA256SUMS-windows.txt`, `SHA256SUMS-linux.txt`.
The Windows installer is not code-signed yet, so SmartScreen will ask once: **More info → Run anyway**.

## New
- **First-run wizard in English and Georgian.** It explains what Aeon is, what an API key is,
  how to get one and what it costs, and why to set a spend limit. It then tests your key with a
  tiny Claude Haiku 5.5 call, explains any errors in plain words, and finishes with a
  microphone, voice and language check and a short tour.
- **Help panel (F1 / ?):** "Try saying…" examples, tips, FAQ, troubleshooting, safety, phone
  and API-key tabs. You can reopen it any time.
- **Your key, kept safe.** Keys are stored in the system keyring (Windows Credential Manager,
  or the Secret Service on Linux). If there is no keyring, they go in an encrypted file and
  Aeon shows a warning. Keys never appear in plain text, logs, git or the phone, and the UI
  only ever shows the last 4 characters. Optional slots for Gemini, ElevenLabs and Gladia.
- **Smart model routing:**
  - Claude Sonnet 5.5 for talking.
  - Claude Opus 5.5 for the working brain (the default).
  - Claude Fable 5.2 as an option.
  - Claude Haiku 5.5 for small background jobs.
  - Prompt caching keeps repeated turns cheap.
- **Safe defaults.** Deleting files, sending messages, payments and system-changing commands
  all ask you first.
- **Phone client per install.** Each install has its own token and self-signed certificate,
  and you pair with a QR code. "New phone token" retires the old token at once.
- **Offline speech models download on first run**, with progress and a sha256 check
  (whisper.cpp v1.9.6 speech recognition, Piper voice).
- **Works without a microphone.** Aeon starts in typing mode and picks up a microphone when
  you plug one in.
- **Support commands:** `--version`, `--self-test`, `--voice-check`, `--check-key`, and
  `--delete-my-data`.
- **Uninstall keeps your settings** unless you choose to delete them (Windows asks; on Linux
  run `aeon --delete-my-data`).

## Changed
- The assistant formerly known as "Goat" is now **Aeon** everywhere you can see.
- Data now lives in `%APPDATA%\Aeon` / `~/.local/share/aeon`, and the install folder is read-only.
- Dependencies updated to their latest stable versions. Two deliberate holds:
  - **PySide6 stays on 6.11.3**, because 6.12.0 crashed on Windows.
  - **edge-tts 7.4.2** works through a small compatibility shim.
  Full list in `DECISIONS.md`.

## Fixed
- The app crashed at start when no sound system was available. It now falls back to typing.
- Restart from inside the installed app relaunches the app instead of a Python script.
- Phone data and uploads went to the code folder; they now go to the user's data folder.
- Protected folders were bypassed through symlinked paths.
- Linux browser profiles and keyrings were missing from the never-read list.
- Windows: the app crashed at start when installed in a folder whose path contains `\g`, `\1`, etc.
- In the first minutes after a reboot:
  - the voice lock let an "unsure" voice through;
  - stalled jobs were not announced;
  - notes from the working brain were dropped;
  - Georgian was assumed to have just been spoken.

## Known limitations
- **Windows results come from CI only.** No Windows machine was available while preparing
  this release; see `FINAL_REPORT.md`.
- Screen control on Wayland needs `ydotool`; some GNOME window actions need the bundled
  "Aeon Hands" shell extension.
- Georgian listening is best with the optional Gemini key; the offline model handles English
  best.
- The installers are unsigned.

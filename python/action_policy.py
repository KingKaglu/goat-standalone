"""Which shell commands from Aeon's working brain need the user's yes first.

This is a second enforcement layer in front of the SDK's bypass-permissions
mode; the approval token is bound separately to the exact command.

His order 2026-11-01 (after the Windows reinstall): "Restore full laptop
access for the brain. Ask for confirmation ONLY for destructive actions:
delete, format, force push, uninstall, sending messages/emails, payments."
The earlier list also gated moves, copies, renames, file writes, redirects,
process kills, nested shells, plain git push, deploys and every POST request,
which stopped routine jobs for a yes (2026-10-26: "Aeon's Claude looked
stuck" waiting on approvals). Those now run freely.

Kept beyond his list, on purpose:
- discarding uncommitted git work (reset --hard, clean -f, restore) — it is
  a delete of his work;
- shutting down / restarting the PC — it kills Aeon and every open job;
- encoded or decode-and-run payloads — the gate can't see what they do, so
  it can't tell whether they delete anything.
Payments happen on web pages; screen_policy.py gates those clicks.
"""
from __future__ import annotations

import base64
import binascii
import re

DELETE = "the command deletes files, folders or data"
FORMAT = "the command formats or wipes a disk"
FORCE_PUSH = "the command force-pushes and can overwrite remote history"
UNINSTALL = "the command uninstalls software"
SEND = "the command sends a message or email"
POWER = "the command shuts down or restarts the computer"

_RULES: tuple[tuple[re.Pattern, str], ...] = (
    # ---- delete ----
    (re.compile(r"(?i)(?<![-\w])(?:remove-item|ri|rm|del|erase|rmdir|rd)\b(?!-)"), DELETE),
    (re.compile(r"(?i)(?:\bos\.(?:remove|unlink|rmdir|removedirs)|\bshutil\.rmtree|"
                r"\.unlink(?:Sync)?|\.rm(?:Sync|dir(?:Sync)?)?|\.rmtree)\s*\("), DELETE),
    (re.compile(r"(?i)\b(?:git\s+reset\s+--hard|git\s+clean\s+(?:-[a-z]*f|--force)|"
                r"git\s+restore\b|git\s+checkout\s+(?:--|\.(?:\s|$)|-f\b)|"
                r"git\s+branch\s+-D\b|git\s+stash\s+(?:drop|clear)\b)"), DELETE),
    (re.compile(r"(?i)\b(?:drop\s+(?:database|table|schema)|delete\s+from|truncate\s+table)\b"),
     DELETE),
    (re.compile(r"(?i)\b(?:docker\s+(?:rm|rmi|volume\s+rm|system\s+prune)|"
                r"kubectl\s+delete|reg(?:\.exe)?\s+delete|"
                r"remove-itemproperty|net\s+user\s+\S+\s+/delete|"
                r"bcdedit\s+/delete|sc(?:\.exe)?\s+delete|vssadmin\s+delete|"
                r"wevtutil\s+cl|clear-recyclebin|gh\s+(?:repo|release)\s+delete)\b"),
     DELETE),
    # ---- format / wipe ----
    (re.compile(r"(?i)\b(?:format-volume|format-disk|clear-disk|clear-volume|"
                r"initialize-disk|diskpart|cipher(?:\.exe)?\s+/w|"
                r"format(?:\.com)?\s+[a-z]:)"), FORMAT),
    # ---- force push ----
    (re.compile(r"(?i)\bgit\s+push\b[^;\n|&]*(?:\s(?:-f|--force(?:-with-lease)?(?:=\S*)?)\b|"
                r"\s\+\S)"), FORCE_PUSH),
    # ---- uninstall ----
    (re.compile(r"(?i)\b(?:winget\s+(?:uninstall|remove)|choco\s+uninstall|scoop\s+uninstall|"
                r"(?:pip|pip3|pipx|uv\s+(?:pip|tool))\s+uninstall|"
                r"(?:py|python)(?:\d+(?:\.\d+)?)?(?:\s+-\d\.\d+)?\s+-m\s+pip\s+uninstall|"
                r"npm\s+(?:uninstall|remove|rm|un)\b|"
                r"uninstall-(?:package|module|windowsfeature)|remove-appxpackage|"
                r"disable-windowsoptionalfeature|msiexec(?:\.exe)?\s+/(?:x|uninstall)|"
                r"wmic\b[^\n]*\bcall\s+uninstall)"), UNINSTALL),
    # ---- send a message / email ----
    (re.compile(r"(?i)\b(?:send-mailmessage|send-mguser-mail|sendmail|smtplib|"
                r"smtp\.sendmail|\.send_message\s*\(|"
                r"gh\s+(?:issue|pr)\s+(?:create|comment)|gh\s+api\b[^\n]*\bcomments\b)"),
     SEND),
    # ---- power ----
    (re.compile(r"(?i)\b(?:stop-computer|restart-computer|shutdown(?:\.exe)?\s+[/-][srpf])"),
     POWER),
)

_POWERSHELL_ENC_SWITCH = re.compile(
    r"(?i)\b(?:powershell|pwsh)(?:\.exe)?\b"
    r"(?:(?![;&|\n]).)*?\s-(?:e|en|enc|encodedcommand)\b")
_POWERSHELL_ENC_VALUE = re.compile(
    r"(?i)\s-(?:e|en|enc|encodedcommand)\b\s*:?[ \t]*['\"]?"
    r"([A-Za-z0-9+/=_-]+)")
_DECODE_AND_EXECUTE = re.compile(
    r"(?i)(?:\bfrombase64string\b[^\n]*\b(?:iex|invoke-expression)\b|"
    r"\bcertutil(?:\.exe)?\b(?:(?![;\n]).){0,100}\s-decode\b|\bbase64\b"
    r"(?:(?![;\n]).){0,100}(?:\s-d\b|--decode\b)"
    r"(?:(?![;\n]).){0,100}\|\s*(?:bash|sh|pwsh|powershell|"
    r"python(?:\d+(?:\.\d+)?)?|node)\b)")


def _rules(command: str) -> str | None:
    for pattern, reason in _RULES:
        if pattern.search(command):
            return reason
    return None


def _decode_powershell(command: str) -> str | None:
    """An encoded PowerShell payload is judged by what it decodes to."""
    if not _POWERSHELL_ENC_SWITCH.search(command):
        return None
    match = _POWERSHELL_ENC_VALUE.search(command)
    if not match:
        return "the command contains an unreadable encoded PowerShell payload"
    try:
        raw = base64.b64decode(match.group(1), validate=True)
        decoded = raw.decode("utf-16-le").strip("\x00﻿ \t\r\n")
        if not decoded:
            raise ValueError("empty script")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return "the command contains an unreadable encoded PowerShell payload"
    inner = _rules(decoded)
    return f"{inner} (inside an encoded PowerShell script)" if inner else ""


# ---- Aeon app default (2026-11-25): shell commands need the user's yes ----
# A fresh install belongs to someone who has never seen Aeon work, so every
# shell command that is not plainly read-only asks first. Read-only ones
# (looking at files, processes, the network state) run at once, or the
# working brain could not even look around. AEON_ASK_SHELL=off (Settings →
# Safety) restores the owner-style "only destructive commands ask".
SHELL = "it runs a shell command that can change your computer"
_READ_ONLY = frozenset("""
ls dir cat type head tail wc grep egrep fgrep rg find fd stat file du df pwd
echo printf date cal whoami id hostname uname uptime which where whereis
command env printenv ps pgrep top free lscpu lsblk lsusb lspci ip ifconfig
ipconfig ping nslookup dig host getent sort uniq cut tr column jq
less more tree realpath dirname basename readlink sha256sum md5sum
get-childitem get-content get-item get-process get-service get-date
select-string measure-object test-path resolve-path get-location
get-netipaddress get-volume get-computerinfo tasklist systeminfo
nvidia-smi
""".split())
_SEGMENT_SPLIT = re.compile(r"\|\||&&|[|;\n]")
_WRITE_REDIRECT = re.compile(r"(?<![0-9&])>{1,2}(?!\s*/dev/null)|\b[0-9]>(?!&|\s*/dev/null)")
_MUTATING_ARGS = re.compile(r"\s-(?:delete|exec|execdir|ok|fprint|fls)\b", re.IGNORECASE)


def ask_shell() -> bool:
    import os
    v = (os.environ.get("AEON_ASK_SHELL") or "").strip().lower()
    if v in ("off", "0", "false", "no"):
        return False
    if v in ("on", "1", "true", "yes"):
        return True
    try:
        from goat_paths import APP_MODE
        return APP_MODE
    except Exception:  # noqa: BLE001
        return True


def read_only(command: str) -> bool:
    """True when every part of the command only looks, never changes."""
    command = str(command or "").strip()
    if not command or _WRITE_REDIRECT.search(command) or _MUTATING_ARGS.search(command):
        return False
    if "$(" in command or "`" in command:
        return False
    for seg in _SEGMENT_SPLIT.split(command):
        words = seg.strip().split()
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            words = words[1:]          # FOO=bar cmd
        if not words:
            continue
        exe = words[0].strip("'\"").replace("\\", "/").rsplit("/", 1)[-1].lower()
        exe = exe.removesuffix(".exe")
        if exe not in _READ_ONLY:
            return False
    return True


def shell_reason(command: str) -> str | None:
    """Why this command needs his yes first, or None to run it now."""
    command = str(command or "")
    encoded = _decode_powershell(command)
    if encoded:
        return encoded
    if _DECODE_AND_EXECUTE.search(command):
        return "the command decodes and executes opaque content"
    hard = _rules(command)
    if hard:
        return hard
    if ask_shell() and not read_only(command):
        return SHELL
    return None

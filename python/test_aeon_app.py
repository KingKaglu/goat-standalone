"""The Aeon app layer, offline: paths, key store, engine auth, key test
messages, shell confirmation policy, settings, model manifest, wizard and help
panel (Qt offscreen). No network, no audio, never touches the real keychain.

    python test_aeon_app.py
"""
import os
import sys
import tempfile
import time

HOME = tempfile.mkdtemp(prefix="aeon-test-")
os.environ["AEON_APP_MODE"] = "1"
os.environ["AEON_HOME"] = HOME
os.environ["AEON_KEYRING"] = "file"          # never the real keychain in tests
os.environ["QT_QPA_PLATFORM"] = "offscreen"
for v in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GLADIA_API_KEY", "ELEVENLABS_API_KEY",
          "AEON_ASK_SHELL", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(v, None)

import httpx  # noqa: E402

import goat_paths  # noqa: E402

PASSED = FAILED = 0


def check(name, ok, detail=""):
    global PASSED, FAILED
    if ok:
        PASSED += 1
        print(f"[PASS] {name}")
    else:
        FAILED += 1
        print(f"[FAIL] {name} {detail}")


# ---- paths -----------------------------------------------------------------
check("app mode on", goat_paths.APP_MODE and not goat_paths.DEV_MODE)
check("data dir = AEON_HOME", goat_paths.GOAT_ROOT == os.path.abspath(HOME))
check("state dir inside data", goat_paths.STATE_DIR.startswith(goat_paths.GOAT_ROOT))
check("logs inside data", goat_paths.LOG_DIR.startswith(goat_paths.GOAT_ROOT))
check("install dir is not the data dir", goat_paths.INSTALL_DIR != goat_paths.GOAT_ROOT)
import metrics  # noqa: E402
import talk_brain  # noqa: E402
check("metrics write to the data dir", metrics.PATH.startswith(goat_paths.GOAT_ROOT))
check("talk quota in the data dir", talk_brain.QUOTA_FILE.startswith(goat_paths.GOAT_ROOT))

# ---- keys ------------------------------------------------------------------
import aeon_keys  # noqa: E402
FAKE = "sk-ant-api03-" + "A" * 40 + "WXYZ"
check("no key at start", aeon_keys.get("anthropic") is None)
check("backend falls back to the encrypted file", aeon_keys.backend_name() == "encrypted-file")
check("fallback warns the user", "encrypted file" in aeon_keys.backend_warning())
check("set stores in the file", aeon_keys.set("anthropic", FAKE) == "file")
check("get returns it", aeon_keys.get("anthropic") == FAKE)
check("masked shows last 4 only", aeon_keys.masked("anthropic") == "••••WXYZ")
raw = open(os.path.join(HOME, "keys.enc"), "rb").read()
check("key file is not plain text", FAKE.encode() not in raw and b"WXYZ" not in raw)
if os.name != "nt":
    check("key file is owner-only", (os.stat(os.path.join(HOME, "keys.key")).st_mode & 0o077) == 0)
check("redact hides the key", FAKE not in aeon_keys.redact(f"oops {FAKE} leaked"))
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-api03-" + "B" * 50
check("environment variable wins", aeon_keys.get("anthropic").startswith("sk-ant-api03-BBB"))
check("where() says env", aeon_keys.where("anthropic") == "env")
del os.environ["ANTHROPIC_API_KEY"]
open(os.path.join(HOME, ".env"), "w").write(f"ANTHROPIC_API_KEY=sk-ant-api03-{'C' * 50}\n")
check("app mode ignores .env (dev only)", aeon_keys.get("anthropic") == FAKE)
os.remove(os.path.join(HOME, ".env"))

# ---- engine auth -----------------------------------------------------------
import aeon_engine  # noqa: E402
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "oauth-should-vanish"
env = aeon_engine.engine_env()
check("engine gets the user's API key", env.get("ANTHROPIC_API_KEY") == FAKE)
check("engine config dir is Aeon's own", env.get("CLAUDE_CONFIG_DIR", "").startswith(HOME))
check("claude.ai OAuth token scrubbed", "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ)
os.environ["AEON_DEV_CLAUDE_LOGIN"] = "1"
check("dev login escape hatch ignored in app mode", aeon_engine.engine_env().get("ANTHROPIC_API_KEY") == FAKE)
del os.environ["AEON_DEV_CLAUDE_LOGIN"]
aeon_keys.delete("anthropic")
os.environ.pop("ANTHROPIC_API_KEY", None)
try:
    aeon_engine.engine_env()
    check("no key -> NoApiKey", False)
except aeon_engine.NoApiKey:
    check("no key -> NoApiKey", True)

# ---- key test messages (mocked HTTP) ---------------------------------------
import aeon_keytest as kt  # noqa: E402


def mock(status, body=None, exc=None):
    def h(req):
        if exc:
            raise exc
        assert req.headers["x-api-key"] == FAKE
        assert b'"max_tokens":1' in req.content.replace(b" ", b"")
        return httpx.Response(status, json=body or {})
    return httpx.MockTransport(h)


cases = [
    ("ok", mock(200, {"content": []})),
    ("auth", mock(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})),
    ("billing", mock(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                      "message": "Your credit balance is too low"}})),
    ("permission", mock(403, {"type": "error", "error": {"type": "permission_error", "message": "no"}})),
    ("rate", mock(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "slow"}})),
    ("overloaded", mock(529, {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}})),
    ("server", mock(500, {})),
    ("network", mock(0, exc=httpx.ConnectError("down"))),
]
for code, tr in cases:
    r = kt.check_key(FAKE, transport=tr)
    check(f"key test: {code}", r.code == code and r.ok == (code == "ok") and r.en and r.ka, r)
check("key test: format", kt.check_key("not a key").code == "format")
check("key test: empty", kt.check_key("  ").code == "empty")
check("engine error mapped: invalid key",
      "didn't accept" in (kt.friendly_error("Invalid API key · Please run /login") or ""))
check("engine error mapped: Georgian", "გასაღები" in (kt.friendly_error("401 Unauthorized", "ka") or ""))
check("engine error: unrelated text stays None", kt.friendly_error("file not found") is None)

# ---- shell confirmation -----------------------------------------------------
import action_policy  # noqa: E402
check("app default: shell asks", action_policy.ask_shell())
check("read-only runs", action_policy.shell_reason("ls -la ~/Documents | head") is None)
check("install asks", action_policy.shell_reason("pip install requests") == action_policy.SHELL)
check("redirect asks", action_policy.shell_reason("echo x > notes.txt") == action_policy.SHELL)
check("delete asks with the delete reason", "delete" in (action_policy.shell_reason("rm -rf build") or ""))
os.environ["AEON_ASK_SHELL"] = "off"
check("setting off: install runs", action_policy.shell_reason("pip install requests") is None)
check("setting off: delete still asks", action_policy.shell_reason("rm -rf build") is not None)
del os.environ["AEON_ASK_SHELL"]

# ---- settings ---------------------------------------------------------------
import aeon_settings  # noqa: E402
cfg = aeon_settings.load()
check("settings defaults: safe", cfg["ask_shell"] and not cfg["background_thoughts"] and not cfg["wizard_done"])
os.environ["GOAT_GUARDS"] = "off"          # a developer's shell must not leak into the app
aeon_settings.apply_env(cfg)
check("app forces the confirm gates on by default", os.environ["GOAT_GUARDS"] == "on")
aeon_settings.apply_env(dict(cfg, confirm_risky=False))
check("the user can switch the confirm gates off", os.environ["GOAT_GUARDS"] == "off")
os.environ["GOAT_GUARDS"] = "on"
aeon_settings.update(ui_lang="ka", user_name="Nika", api_key="nope")
cfg = aeon_settings.load()
check("settings persist", cfg["ui_lang"] == "ka" and cfg["user_name"] == "Nika")
check("settings never store unknown keys", "api_key" not in open(aeon_settings.PATH).read())
aeon_settings.apply_env(cfg)
check("settings -> env", os.environ.get("AEON_ASK_SHELL") == "on")

# ---- models manifest ----------------------------------------------------------
import aeon_models  # noqa: E402
check("every model has a sha256", all(len(m.sha256) == 64 for m in aeon_models.MODELS))
check("every URL is pinned to a commit", all("/resolve/main/" not in m.url for m in aeon_models.MODELS))
check("required models download into the data dir",
      all(aeon_models.dest(m).startswith(HOME) for m in aeon_models.MODELS))
check("missing() lists the required ones", {m.name for m in aeon_models.missing(True)}
      == {m.name for m in aeon_models.MODELS if m.required})

# ---- seeding --------------------------------------------------------------
import aeon_main  # noqa: E402
made = aeon_main.seed_data_dir()
check("first run creates memory + stt fixes", "workspace/memory.md" in made and "stt-fixes.json" in made)
check("second run creates nothing", aeon_main.seed_data_dir() == [])
_sk = os.path.join(goat_paths.WORKSPACE, ".claude", "skills")
check("starter skills land where the engine loads them (incl. content-studio)",
      all(os.path.isfile(os.path.join(_sk, n, "SKILL.md"))
          for n in ("content-studio", "remember", "skill-creator")),
      sorted(os.listdir(_sk)) if os.path.isdir(_sk) else "no skills dir")

# ---- i18n ---------------------------------------------------------------------
import aeon_i18n as L  # noqa: E402
missing_ka = [k for k, v in L.S.items() if "ka" not in v]
check("every string has Georgian", not missing_ka, missing_ka)
check("help lists have both languages", all(set(d) == {"en", "ka"} for d in (L.TRY_SAYING, L.TIPS, L.FAQ, L.TROUBLE)))

# ---- wizard + help (offscreen Qt) -------------------------------------------------
from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication.instance() or QApplication([])
import aeon_wizard  # noqa: E402
aeon_settings.update(ui_lang="en", wizard_done=False)
check("needs wizard without a key", aeon_wizard.needs_wizard())
w = aeon_wizard.Wizard()
n = w.stack.count()
check("wizard has 11 pages (7 setup + 4 tour)", n == 11, n)
for _ in range(w.key_page_index):
    w._go(+1)
check("reached the key page", w.stack.currentIndex() == w.key_page_index)
check("Next is blocked until the key works", not w.next_btn.isEnabled())
real = kt.check_key
kt.check_key = lambda key, **kw: kt._r(False, "auth")
w.key_edit.setText(FAKE)
w._test_key()
for _ in range(200):
    app.processEvents()
    if w.test_btn.isEnabled():
        break
    import time
    time.sleep(0.01)
app.processEvents()
check("bad key: friendly message, still blocked", "didn't accept" in w.key_status.text()
      and not w.next_btn.isEnabled(), w.key_status.text())
check("bad key is not stored", aeon_keys.get("anthropic") is None)
kt.check_key = lambda key, **kw: kt._r(True, "ok")
w.key_edit.setText(FAKE)
w._test_key()
for _ in range(200):
    app.processEvents()
    if w.key_ok:
        break
    time.sleep(0.01)
app.processEvents()
kt.check_key = real
check("good key: stored, Next enabled", aeon_keys.get("anthropic") == FAKE and w.next_btn.isEnabled())
check("good key: box cleared, only last 4 shown", w.key_edit.text() == "" and "••••WXYZ" in w.key_status.text()
      and FAKE not in w.key_status.text())
check("wizard_done saved", aeon_settings.load()["wizard_done"])
w.lang_box.setCurrentIndex(1)
app.processEvents()
check("switch to Georgian keeps the page", w.stack.currentIndex() == w.key_page_index and w.lang == "ka")
check("Georgian text shown", "გასაღები" in "".join(
    lab.text() for lab in w.stack.currentWidget().findChildren(type(w.step))))
while w.stack.currentIndex() < n - 1:
    w._go(+1)
check("last page says Start Aeon", w.next_btn.text() == L.t("finish", "ka"))
w._go(+1)
check("finishing records the tour", aeon_settings.load()["tour_done"])
check("no wizard needed now", not aeon_wizard.needs_wizard())
t = aeon_wizard.Wizard(only_tour=True)
check("tour alone = 4 cards", t.stack.count() == 4)

import aeon_help  # noqa: E402
sent = []
h = aeon_help.HelpPanel(on_submit=sent.append)
from PySide6.QtWidgets import QTabWidget  # noqa: E402
tabs = h.findChild(QTabWidget)
check("help has 7 tabs (incl. Phone)", tabs is not None and tabs.count() == 7)
labels = " ".join(lab.text() for lab in h.findChildren(type(w.step)))
check("help keys tab shows only the last 4", "••••WXYZ" in labels and FAKE not in labels)
h._send("Open Spotify.")
check("'Try saying' sends the line to Aeon", sent == ["Open Spotify."])

from PySide6.QtWidgets import QMainWindow  # noqa: E402
mw = QMainWindow()
aeon_help.install(mw)
check("help installs F1 + ? button", hasattr(mw, "show_aeon_help") and hasattr(mw, "_aeon_help_button"))

# Windows install path with "\g" etc. must not break the prompt rewrite
# (re.sub template escapes: the CI runner's D:\a\goat-standalone\... crashed import).
import subprocess  # noqa: E402
_code = ("import sys; sys.executable = r'D:\\a\\goat-standalone\\dist\\Aeon\\Aeon.exe'; "
         "import goat_app; print('OK' if sys.executable in goat_app.PERSONA else 'MISSING')")
_out = "not run"
for _try in range(2):   # one retry: a rare stall in the full suite run (see run_tests.py)
    try:
        _r = subprocess.run([sys.executable, "-c", _code], capture_output=True, text=True,
                            timeout=60, cwd=os.path.dirname(os.path.abspath(__file__)),
                            env=dict(os.environ, AEON_APP_MODE="1", AEON_HOME=tempfile.mkdtemp()))
        _out = (_r.stdout.strip() or _r.stderr[-200:])
        break
    except subprocess.TimeoutExpired:
        _out = "timed out"
check("goat_app imports when the exe path has backslash escapes (Windows)",
      _out.endswith("OK"), _out[-200:])

print(f"\n{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)

"""First-run setup wizard and tour (PySide6), English + Georgian, switchable.

Pages: welcome → what an API key is → how to get one → what it costs (spend
limit!) → paste + test (one tiny Haiku call) → optional keys → microphone /
voice / language → tour (4 cards) → start.

run_wizard(app) -> bool   True when a working key is saved.
run_tour(parent)          the tour alone (Help → "Show the tour again").
"""
from __future__ import annotations

import threading
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

import aeon_i18n as L
import aeon_keys
import aeon_settings

STYLE = """
QDialog, QWidget#page { background: #0f1115; color: #e8eaed; }
QLabel { color: #e8eaed; font-size: 14px; }
QLabel#title { font-size: 24px; font-weight: 600; color: #c6ff3d; }
QLabel#status { font-size: 13px; }
QPushButton { background: #1d222b; color: #e8eaed; border: 1px solid #333a46;
              border-radius: 8px; padding: 8px 16px; font-size: 14px; }
QPushButton:hover { border-color: #c6ff3d; }
QPushButton#primary { background: #c6ff3d; color: #0f1115; border: none; font-weight: 600; }
QPushButton#primary:disabled { background: #4a5530; color: #9aa080; }
QLineEdit, QComboBox { background: #171a21; color: #e8eaed; border: 1px solid #333a46;
                       border-radius: 6px; padding: 7px; font-size: 14px; }
QProgressBar { background: #171a21; border: 1px solid #333a46; border-radius: 4px; height: 12px; }
QProgressBar::chunk { background: #c6ff3d; border-radius: 4px; }
QCheckBox { color: #e8eaed; font-size: 14px; }
"""


class _Bridge(QObject):
    done = Signal(object)


def _run_bg(fn, on_done):
    """Run fn() on a thread, deliver its result to on_done on the GUI thread."""
    b = _Bridge()
    b.done.connect(on_done)
    holder = {"bridge": b}

    def work():
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001 — shown to the user, never raised
            r = e
        holder["bridge"].done.emit(r)
    threading.Thread(target=work, daemon=True).start()
    return holder


def mic_level(seconds: float = 3.0) -> float | None:
    """Peak RMS of the default microphone over a few seconds. None = no mic."""
    import numpy as np
    try:
        import sounddevice as sd   # inside the try: no sound server = "no mic", not a crash
        rec = sd.rec(int(16000 * seconds), samplerate=16000, channels=1, dtype="float32")
        sd.wait()
    except Exception:  # noqa: BLE001 — no input device
        return None
    x = rec[:, 0]
    frames = x[: len(x) // 320 * 320].reshape(-1, 320)
    return float(np.sqrt((frames ** 2).mean(axis=1)).max()) if len(frames) else 0.0


def speak_test(text: str, lang: str) -> str:
    """Say a line through the default speakers. '' = ok, else the error."""
    import asyncio
    import io

    import numpy as np
    import soundfile as sf
    try:
        import sounddevice as sd
    except Exception as e:  # noqa: BLE001 — no sound server at all
        return f"no speaker ({type(e).__name__})"
    voice = "ka-GE-EkaNeural" if lang == "ka" else "en-GB-LibbyNeural"
    data = None
    try:
        import edge_tts

        async def synth():
            buf = bytearray()
            async for chunk in edge_tts.Communicate(text, voice).stream():
                if chunk.get("type") == "audio":
                    buf += chunk["data"]
            return bytes(buf)
        mp3 = asyncio.run(synth())
        audio, sr = sf.read(io.BytesIO(mp3), dtype="float32")
        data = (audio, sr)
    except Exception as e:  # noqa: BLE001 — offline: try Piper
        err = f"{type(e).__name__}"
        try:
            import tts_piper
            pcm = tts_piper.synth(text) if hasattr(tts_piper, "synth") else None
            if pcm is not None:
                data = (np.asarray(pcm, dtype="float32"), 22050)
        except Exception:  # noqa: BLE001
            pass
        if data is None:
            return err + " (no internet voice, and the offline voice is not installed yet)"
    try:
        audio, sr = data
        sd.play(audio, sr)
        sd.wait()
    except Exception as e:  # noqa: BLE001 — no output device
        return f"no speaker found ({type(e).__name__})"
    return ""


class Wizard(QDialog):
    def __init__(self, only_tour: bool = False, parent=None):
        super().__init__(parent)
        self.cfg = aeon_settings.load()
        self.lang = self.cfg.get("ui_lang", "en")
        self.key_ok = bool(aeon_keys.get("anthropic")) and self.cfg.get("wizard_done")
        self.only_tour = only_tour
        self.setWindowTitle("Aeon")
        self.setMinimumSize(720, 560)
        self.setStyleSheet(STYLE)
        self._jobs = []
        self._build()

    # ---- layout --------------------------------------------------------
    def _build(self):
        old = self.layout()
        if old is not None:
            QWidget().setLayout(old)  # drop the previous layout + children
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        top = QHBoxLayout()
        top.addStretch(1)
        top.addWidget(QLabel(L.t("lang_label", self.lang)))
        self.lang_box = QComboBox()
        self.lang_box.addItem("English", "en")
        self.lang_box.addItem("ქართული", "ka")
        self.lang_box.setCurrentIndex(1 if self.lang == "ka" else 0)
        self.lang_box.currentIndexChanged.connect(self._switch_lang)
        top.addWidget(self.lang_box)
        root.addLayout(top)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.pages = []
        if not self.only_tour:
            self._text_page("w_title", "w_body")
            self._text_page("k_title", "k_body")
            self._text_page("g_title", "g_body",
                            [("g_open", lambda: webbrowser.open(L.CONSOLE_KEYS))])
            self._text_page("c_title", "c_body",
                            [("c_limits", lambda: webbrowser.open(L.CONSOLE_LIMITS)),
                             ("c_pricing", lambda: webbrowser.open(L.PRICING))])
            self._key_page()
            self._optional_page()
            self._mic_page()
        for i in range(1, 5):
            self._text_page(f"t{i}_title", f"t{i}_body", small_title=L.t("t_title", self.lang))

        nav = QHBoxLayout()
        self.back_btn = QPushButton(L.t("back", self.lang))
        self.back_btn.clicked.connect(lambda: self._go(-1))
        self.next_btn = QPushButton(L.t("next", self.lang))
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(lambda: self._go(+1))
        self.step = QLabel("")
        nav.addWidget(self.back_btn)
        nav.addStretch(1)
        nav.addWidget(self.step)
        nav.addStretch(1)
        nav.addWidget(self.next_btn)
        root.addLayout(nav)
        self._update_nav()

    def _page(self) -> QVBoxLayout:
        w = QWidget()
        w.setObjectName("page")
        lay = QVBoxLayout(w)
        lay.setSpacing(14)
        self.stack.addWidget(w)
        self.pages.append(w)
        return lay

    def _title(self, lay, key, small_title=""):
        if small_title:
            s = QLabel(small_title)
            s.setStyleSheet("color:#8a919c; font-size:12px;")
            lay.addWidget(s)
        t = QLabel(L.t(key, self.lang))
        t.setObjectName("title")
        t.setWordWrap(True)
        lay.addWidget(t)

    def _body(self, lay, key):
        b = QLabel(L.t(key, self.lang))
        b.setWordWrap(True)
        b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(b)
        return b

    def _text_page(self, title, body, buttons=(), small_title=""):
        lay = self._page()
        self._title(lay, title, small_title)
        self._body(lay, body)
        row = QHBoxLayout()
        for label, fn in buttons:
            btn = QPushButton(L.t(label, self.lang))
            btn.clicked.connect(fn)
            row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)

    def _key_page(self):
        lay = self._page()
        self.key_page_index = len(self.pages) - 1
        self._title(lay, "p_title")
        self._body(lay, "p_body")
        row = QHBoxLayout()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText(L.t("p_placeholder", self.lang))
        self.key_edit.textChanged.connect(lambda _t: self._key_changed())
        show = QCheckBox(L.t("p_show", self.lang))
        show.toggled.connect(lambda on: self.key_edit.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        self.test_btn = QPushButton(L.t("p_test", self.lang))
        self.test_btn.clicked.connect(self._test_key)
        row.addWidget(self.key_edit, 1)
        row.addWidget(show)
        row.addWidget(self.test_btn)
        lay.addLayout(row)
        self.key_status = QLabel("")
        self.key_status.setObjectName("status")
        self.key_status.setWordWrap(True)
        lay.addWidget(self.key_status)
        if self.key_ok:
            self.key_status.setText("✓ " + L.t("p_saved", self.lang,
                                               where=self._where_label(), masked=aeon_keys.masked("anthropic")))
        warn = aeon_keys.backend_warning()
        if warn:
            w = QLabel("⚠ " + warn)
            w.setWordWrap(True)
            w.setStyleSheet("color:#ffb347; font-size:12px;")
            lay.addWidget(w)
        lay.addStretch(1)

    def _optional_page(self):
        lay = self._page()
        self._title(lay, "o_title")
        self._body(lay, "o_body")
        row = QHBoxLayout()
        self.gemini_edit = QLineEdit()
        self.gemini_edit.setEchoMode(QLineEdit.Password)
        self.gemini_edit.setPlaceholderText(aeon_keys.masked("gemini") or L.t("o_gemini", self.lang))
        get = QPushButton(L.t("o_get_gemini", self.lang))
        get.clicked.connect(lambda: webbrowser.open(L.GEMINI_KEYS))
        row.addWidget(self.gemini_edit, 1)
        row.addWidget(get)
        lay.addLayout(row)
        lay.addStretch(1)

    def _mic_page(self):
        lay = self._page()
        self._title(lay, "m_title")
        self._body(lay, "m_body")
        row = QHBoxLayout()
        row.addWidget(QLabel(L.t("m_speak_lang", self.lang)))
        self.speak_lang = QComboBox()
        for code in ("en", "ka", "auto"):
            self.speak_lang.addItem(L.t(f"lang_{code}", self.lang), code)
        cur = self._ui_cfg().get("lang", "en")
        self.speak_lang.setCurrentIndex({"en": 0, "ka": 1, "auto": 2}.get(cur, 0))
        row.addWidget(self.speak_lang)
        row.addStretch(1)
        lay.addLayout(row)
        mrow = QHBoxLayout()
        self.mic_btn = QPushButton(L.t("m_mic", self.lang))
        self.mic_btn.clicked.connect(self._test_mic)
        self.voice_btn = QPushButton(L.t("m_voice", self.lang))
        self.voice_btn.clicked.connect(self._test_voice)
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        mrow.addWidget(self.mic_btn)
        mrow.addWidget(self.meter, 1)
        mrow.addWidget(self.voice_btn)
        lay.addLayout(mrow)
        self.mic_status = QLabel("")
        self.mic_status.setWordWrap(True)
        lay.addWidget(self.mic_status)
        nrow = QHBoxLayout()
        nrow.addWidget(QLabel(L.t("m_name", self.lang)))
        self.name_edit = QLineEdit(self.cfg.get("user_name", ""))
        self.name_edit.setMaxLength(40)
        nrow.addWidget(self.name_edit, 1)
        lay.addLayout(nrow)
        lay.addStretch(1)

    # ---- behaviour -----------------------------------------------------
    def _where_label(self) -> str:
        return L.t("p_where_keyring" if aeon_keys.backend_name() != "encrypted-file"
                   else "p_where_file", self.lang)

    def _switch_lang(self, _i):
        self.lang = self.lang_box.currentData()
        aeon_settings.update(ui_lang=self.lang)
        idx = self.stack.currentIndex()
        pending_key = self.key_edit.text() if hasattr(self, "key_edit") else ""
        self._build()
        self.stack.setCurrentIndex(idx)
        if pending_key and hasattr(self, "key_edit"):
            self.key_edit.setText(pending_key)
        self._update_nav()

    def _key_changed(self):
        self.key_ok = False
        self.key_status.setText("")
        self._update_nav()

    def _test_key(self):
        import aeon_keytest
        key = self.key_edit.text().strip()
        self.test_btn.setEnabled(False)
        self.key_status.setText(L.t("p_testing", self.lang))

        def done(r):
            self.test_btn.setEnabled(True)
            if isinstance(r, Exception):
                self.key_status.setText(f"✗ {type(r).__name__}")
                return
            if r.ok:
                aeon_keys.set("anthropic", key)
                self.key_edit.clear()
                self.key_ok = True
                aeon_settings.update(wizard_done=True)
                self.key_status.setStyleSheet("color:#c6ff3d;")
                self.key_status.setText("✓ " + r.text(self.lang) + "\n" + L.t(
                    "p_saved", self.lang, where=self._where_label(),
                    masked=aeon_keys.masked("anthropic")))
            else:
                self.key_status.setStyleSheet("color:#ff7b72;")
                self.key_status.setText("✗ " + r.text(self.lang))
            self._update_nav()
        self._jobs.append(_run_bg(lambda: aeon_keytest.check_key(key), done))

    def _test_mic(self):
        self.mic_btn.setEnabled(False)
        self.meter.setValue(0)

        def done(level):
            self.mic_btn.setEnabled(True)
            if level is None or isinstance(level, Exception):
                self.mic_status.setText(L.t("m_mic_none", self.lang))
                return
            self.meter.setValue(min(100, int(level * 400)))
            self.mic_status.setText(L.t("m_mic_ok" if level > 0.02 else "m_mic_quiet", self.lang))
        self._jobs.append(_run_bg(lambda: mic_level(3.0), done))

    def _test_voice(self):
        self.voice_btn.setEnabled(False)
        lang = self.speak_lang.currentData()
        lang = "ka" if lang == "ka" else "en"
        line = L.t("m_voice_line", lang)

        def done(err):
            self.voice_btn.setEnabled(True)
            if isinstance(err, Exception):
                err = type(err).__name__
            self.mic_status.setText(L.t("m_voice_fail", self.lang, err=err) if err
                                    else L.t("m_voice_ok", self.lang))
        self._jobs.append(_run_bg(lambda: speak_test(line, lang), done))

    def _ui_cfg(self) -> dict:
        try:
            import ui_qt
            return ui_qt.load_ui_config()
        except Exception:  # noqa: BLE001 — wizard runs before the window module
            return {}

    def _save_mic_page(self):
        if not hasattr(self, "speak_lang"):
            return
        try:
            import ui_qt
            cfg = ui_qt.load_ui_config()
            cfg["lang"] = self.speak_lang.currentData()
            ui_qt.save_ui_config(cfg)
        except Exception:  # noqa: BLE001
            pass
        aeon_settings.update(user_name=self.name_edit.text().strip())

    def _go(self, delta):
        i = self.stack.currentIndex()
        if delta > 0 and hasattr(self, "gemini_edit") and self.pages[i] is self.gemini_edit.parentWidget():
            g = self.gemini_edit.text().strip()
            if g:
                aeon_keys.set("gemini", g)
                self.gemini_edit.clear()
        if delta > 0 and hasattr(self, "speak_lang") and self.pages[i] is self.speak_lang.parentWidget():
            self._save_mic_page()
        j = i + delta
        if j >= self.stack.count():
            aeon_settings.update(tour_done=True)
            self.accept()
            return
        if 0 <= j:
            self.stack.setCurrentIndex(j)
        self._update_nav()

    def _update_nav(self):
        i = self.stack.currentIndex()
        n = self.stack.count()
        self.back_btn.setEnabled(i > 0)
        last = i == n - 1
        self.next_btn.setText(L.t("finish" if last and not self.only_tour else
                                  "close" if last else "next", self.lang))
        blocked = (not self.only_tour and getattr(self, "key_page_index", -1) == i
                   and not self.key_ok)
        self.next_btn.setEnabled(not blocked)
        self.next_btn.setToolTip(L.t("p_need_ok", self.lang) if blocked else "")
        self.step.setText(f"{i + 1} / {n}")


def run_wizard(app: QApplication | None = None) -> bool:
    app = app or QApplication.instance() or QApplication([])
    w = Wizard()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, lambda: print(f"[wizard] shown ({w.windowTitle()}, "
                                       f"{w.width()}x{w.height()})", flush=True))
    w.exec()
    return bool(aeon_keys.get("anthropic")) and aeon_settings.load().get("wizard_done", False)


def run_tour(parent=None) -> None:
    w = Wizard(only_tour=True, parent=parent)
    w.exec()


def needs_wizard() -> bool:
    return not (aeon_keys.get("anthropic") and aeon_settings.load().get("wizard_done"))

"""Help panel (F1 / the ? button): Try saying…, asking well, FAQ,
troubleshooting, API keys (last 4 characters only), safety settings, and
buttons to reopen the tour or the setup wizard. English + Georgian.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QTabWidget, QVBoxLayout, QWidget)

import aeon_i18n as L
import aeon_keys
import aeon_settings
from aeon_wizard import STYLE


def _scroll(widget: QWidget) -> QScrollArea:
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(widget)
    return s


def _label(text: str, css: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if css:
        lab.setStyleSheet(css)
    return lab


class HelpPanel(QDialog):
    def __init__(self, parent=None, on_submit=None):
        super().__init__(parent)
        self.on_submit = on_submit          # "Try saying" lines can be sent
        self.lang = aeon_settings.load().get("ui_lang", "en")
        self.setWindowTitle(L.t("h_title", self.lang))
        self.setMinimumSize(760, 560)
        self.setStyleSheet(STYLE + "QTabWidget::pane{border:1px solid #333a46;} "
                           "QTabBar::tab{background:#171a21;color:#e8eaed;padding:8px 14px;} "
                           "QTabBar::tab:selected{background:#1d222b;color:#c6ff3d;}"
                           "QScrollArea{border:none;background:#0f1115;}")
        self._build()

    def _build(self):
        old = self.layout()
        if old is not None:
            QWidget().setLayout(old)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        title = QLabel(L.t("h_title", self.lang))
        title.setObjectName("title")
        top.addWidget(title)
        top.addStretch(1)
        box = QComboBox()
        box.addItem("English", "en")
        box.addItem("ქართული", "ka")
        box.setCurrentIndex(1 if self.lang == "ka" else 0)
        box.currentIndexChanged.connect(lambda _i: self._relang(box.currentData()))
        top.addWidget(box)
        lay.addLayout(top)
        tabs = QTabWidget()
        tabs.addTab(_scroll(self._try_tab()), L.t("h_try", self.lang))
        tabs.addTab(_scroll(self._list_tab(L.TIPS[self.lang])), L.t("h_tips", self.lang))
        tabs.addTab(_scroll(self._qa_tab(L.FAQ[self.lang])), L.t("h_faq", self.lang))
        tabs.addTab(_scroll(self._qa_tab(L.TROUBLE[self.lang])), L.t("h_trouble", self.lang))
        tabs.addTab(_scroll(self._keys_tab()), L.t("h_keys", self.lang))
        tabs.addTab(_scroll(self._safety_tab()), L.t("h_safety", self.lang))
        tabs.addTab(_scroll(self._phone_tab()), L.t("h_phone", self.lang))
        lay.addWidget(tabs, 1)
        row = QHBoxLayout()
        tour = QPushButton(L.t("h_tour", self.lang))
        tour.clicked.connect(self._tour)
        wiz = QPushButton(L.t("h_wizard", self.lang))
        wiz.clicked.connect(self._wizard)
        close = QPushButton(L.t("close", self.lang))
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row.addWidget(tour)
        row.addWidget(wiz)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)

    def _relang(self, lang):
        self.lang = lang
        aeon_settings.update(ui_lang=lang)
        self._build()

    def _try_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        for cat, lines in L.TRY_SAYING[self.lang]:
            lay.addWidget(_label(cat, "color:#c6ff3d; font-weight:600; font-size:15px;"))
            for line in lines:
                b = QPushButton("“" + line + "”")
                b.setStyleSheet("text-align:left;")
                if self.on_submit:
                    b.clicked.connect(lambda _c=False, s=line: self._send(s))
                lay.addWidget(b)
        lay.addStretch(1)
        return w

    def _send(self, text):
        if self.on_submit and "…" not in text:
            self.on_submit(text)
            self.accept()

    def _list_tab(self, items) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        for it in items:
            lay.addWidget(_label("• " + it))
        lay.addStretch(1)
        return w

    def _qa_tab(self, pairs) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        for q, a in pairs:
            lay.addWidget(_label(q, "color:#c6ff3d; font-weight:600;"))
            lay.addWidget(_label(a))
        lay.addStretch(1)
        return w

    def _keys_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        warn = aeon_keys.backend_warning()
        if warn:
            lay.addWidget(_label("⚠ " + warn, "color:#ffb347;"))
        for name, slot in aeon_keys.SLOTS.items():
            row = QHBoxLayout()
            row.addWidget(_label(slot["label"]), 2)
            src = aeon_keys.where(name)
            shown = aeon_keys.masked(name) or L.t("keys_none", self.lang)
            if src in ("env", "dotenv", "legacy"):
                shown += " " + L.t("keys_from_env", self.lang)
            val = QLabel(shown)
            val.setObjectName(f"key_{name}")
            row.addWidget(val, 1)
            ch = QPushButton(L.t("keys_change", self.lang))
            ch.clicked.connect(lambda _c=False, n=name, v=val: self._change_key(n, v))
            rm = QPushButton(L.t("keys_remove", self.lang))
            rm.setEnabled(src in ("keyring", "file"))
            rm.clicked.connect(lambda _c=False, n=name, v=val: self._remove_key(n, v))
            row.addWidget(ch)
            row.addWidget(rm)
            lay.addLayout(row)
        lay.addWidget(_label(L.t("safety_restart", self.lang), "color:#8a919c; font-size:12px;"))
        lay.addStretch(1)
        return w

    def _change_key(self, name, label):
        text, ok = QInputDialog.getText(self, aeon_keys.SLOTS[name]["label"],
                                        aeon_keys.SLOTS[name]["label"], QLineEdit.Password)
        if not ok or not text.strip():
            return
        if name == "anthropic":
            import aeon_keytest
            r = aeon_keytest.check_key(text.strip())
            if not r.ok:
                label.setText("✗ " + r.text(self.lang))
                return
        aeon_keys.set(name, text.strip())
        label.setText(aeon_keys.masked(name))

    def _remove_key(self, name, label):
        aeon_keys.delete(name)
        label.setText(aeon_keys.masked(name) or L.t("keys_none", self.lang))

    def _safety_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        cfg = aeon_settings.load()
        shell = QCheckBox(L.t("safety_shell", self.lang))
        shell.setChecked(bool(cfg.get("ask_shell", True)))
        shell.toggled.connect(lambda on: aeon_settings.update(ask_shell=on))
        lay.addWidget(shell)
        risky = QCheckBox(L.t("safety_risky", self.lang))
        risky.setChecked(bool(cfg.get("confirm_risky", True)))
        risky.toggled.connect(lambda on: aeon_settings.update(confirm_risky=on))
        lay.addWidget(risky)
        thoughts = QCheckBox(L.t("safety_thoughts", self.lang))
        thoughts.setChecked(bool(cfg.get("background_thoughts", False)))
        thoughts.toggled.connect(lambda on: aeon_settings.update(background_thoughts=on))
        lay.addWidget(thoughts)
        lay.addWidget(_label(L.t("t3_body", self.lang)))
        lay.addWidget(_label(L.t("safety_restart", self.lang), "color:#8a919c; font-size:12px;"))
        lay.addStretch(1)
        return w

    def _phone_tab(self) -> QWidget:
        from PySide6.QtWidgets import QPushButton
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_label(L.t("phone_body", self.lang)))
        status = _label("")
        btn = QPushButton(L.t("phone_rotate", self.lang))

        def rotate():
            import phone_server
            if phone_server.ACTIVE is not None:
                phone_server.ACTIVE.rotate()
            else:
                phone_server.rotate_token()
            status.setText(L.t("phone_rotated", self.lang))
        btn.clicked.connect(rotate)
        qr = QPushButton(L.t("phone_qr", self.lang))

        def show_qr():
            import threading
            import phone_qr
            threading.Thread(target=phone_qr.main, args=(["phone_qr", "login", "--open"],),
                             daemon=True).start()
        qr.clicked.connect(show_qr)
        lay.addWidget(qr)
        lay.addWidget(btn)
        lay.addWidget(status)
        lay.addStretch(1)
        return w

    def _tour(self):
        from aeon_wizard import run_tour
        run_tour(self)

    def _wizard(self):
        from aeon_wizard import Wizard
        Wizard(parent=self).exec()
        self._build()


def install(window, on_submit=None) -> None:
    """F1 + a small ? button on Aeon's main window."""
    def show():
        HelpPanel(window, on_submit=on_submit).exec()
    sc = QShortcut(QKeySequence("F1"), window)
    sc.activated.connect(show)
    window._aeon_help_shortcut = sc
    try:
        btn = QPushButton("?", window)
        btn.setToolTip("Help (F1)")
        btn.setFixedSize(34, 34)
        btn.setStyleSheet("QPushButton{background:#1d222b;color:#c6ff3d;border:1px solid #333a46;"
                          "border-radius:17px;font-weight:700;font-size:16px;}"
                          "QPushButton:hover{border-color:#c6ff3d;}")
        btn.clicked.connect(show)

        def place():
            btn.move(window.width() - 50, 14)
            btn.raise_()
        place()
        btn.show()
        old = window.resizeEvent

        def on_resize(ev):
            old(ev)
            place()
        window.resizeEvent = on_resize
        window._aeon_help_button = btn
    except Exception:  # noqa: BLE001 — the F1 shortcut alone is enough
        pass
    window.show_aeon_help = show

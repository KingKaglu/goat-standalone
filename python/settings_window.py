"""Aeon settings + beginner guide window (packaged app, 2026-12-03).

    python settings_window.py            open on the guide (or keys if one is missing)
    python settings_window.py --keys     open on the API keys tab
    python settings_window.py --check    exit 0 if required keys are set, 1 if not
"""
import os
import sys

import user_settings as us

GUIDE = os.path.join(us.GOAT_ROOT, "docs", "GUIDE.md")


def build(start_keys=False):
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                                   QLineEdit, QPushButton, QTabWidget,
                                   QTextBrowser, QVBoxLayout, QWidget)

    dlg = QDialog()
    dlg.setWindowTitle("Aeon — Settings")
    dlg.resize(640, 560)
    tabs = QTabWidget(dlg)

    guide = QTextBrowser()
    guide.setOpenExternalLinks(True)
    try:
        with open(GUIDE, encoding="utf-8") as f:
            guide.setMarkdown(f.read())
    except OSError:
        guide.setPlainText("Guide not found: " + GUIDE)

    keys = QWidget()
    form = QFormLayout()
    cur = us.load()
    edits = {}
    for k, env, label, req, hint in us.KEYS:
        e = QLineEdit(cur.get(k, ""))
        e.setEchoMode(QLineEdit.Password)
        e.setPlaceholderText("required" if req else "optional")
        show = QPushButton("Show")
        show.setCheckable(True)
        show.toggled.connect(lambda on, e=e: e.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        row = QHBoxLayout()
        row.addWidget(e)
        row.addWidget(show)
        tip = QLabel(hint)
        tip.setWordWrap(True)
        tip.setStyleSheet("color: gray; font-size: 11px;")
        box = QVBoxLayout()
        box.addLayout(row)
        box.addWidget(tip)
        form.addRow(label + (" *" if req else ""), box)
        edits[k] = e
    status = QLabel("")
    save = QPushButton("Save")

    def do_save():
        us.save({k: e.text() for k, e in edits.items()})
        miss = us.missing()
        status.setText("Saved. Restart Aeon to use the new keys." if not miss
                       else "Saved, but still missing: " + ", ".join(miss))
    save.clicked.connect(do_save)
    kl = QVBoxLayout(keys)
    kl.addLayout(form)
    kl.addWidget(save)
    kl.addWidget(status)
    kl.addStretch(1)

    # Working brain + updates
    brain = QWidget()
    bf = QFormLayout(brain)
    pick = QComboBox()
    pick.addItem("Claude (API key or Claude Code login)", "claude")
    pick.addItem("Local model through Ollama (free, offline)", "ollama")
    pick.setCurrentIndex(max(0, pick.findData(us.opt("brain"))))
    url = QLineEdit(us.opt("ollama_url"))
    model = QLineEdit(us.opt("ollama_model"))
    hint = QLabel("Ollama: install from ollama.com, then run  ollama pull "
                  "qwen3-coder  (any model with tool use works). Restart Aeon after switching.")
    hint.setWordWrap(True)
    hint.setStyleSheet("color: gray; font-size: 11px;")
    auto = QCheckBox("Install Aeon updates automatically (checked once a day)")
    auto.setChecked(us.opt("auto_update") != "off")
    upd_btn = QPushButton("Check for updates now")
    upd_status = QLabel("")
    bsave = QPushButton("Save")
    bstatus = QLabel("")

    def sync():
        on = pick.currentData() == "ollama"
        url.setEnabled(on)
        model.setEnabled(on)
    pick.currentIndexChanged.connect(sync)
    sync()

    def save_brain():
        us.save({"brain": pick.currentData(), "ollama_url": url.text(),
                 "ollama_model": model.text(),
                 "auto_update": "on" if auto.isChecked() else "off"})
        bstatus.setText("Saved. Restart Aeon to use it.")
    bsave.clicked.connect(save_brain)

    def check_now():
        import app_update
        upd_status.setText(app_update.run(force=True))
    upd_btn.clicked.connect(check_now)
    bf.addRow("Working brain", pick)
    bf.addRow("Ollama address", url)
    bf.addRow("Ollama model", model)
    bf.addRow("", hint)
    bf.addRow("", auto)
    bf.addRow(upd_btn, upd_status)
    bf.addRow(bsave, bstatus)

    tabs.addTab(guide, "Guide")
    tabs.addTab(keys, "API keys")
    tabs.addTab(brain, "Brain && updates")
    if start_keys or us.missing():
        tabs.setCurrentWidget(keys)
    lay = QVBoxLayout(dlg)
    lay.addWidget(tabs)
    dlg._edits, dlg._save, dlg._tabs, dlg._pick, dlg._brain_save = edits, do_save, tabs, pick, save_brain
    return dlg


def main(argv):
    if "--check" in argv:
        return 1 if us.missing() else 0
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(argv)
    dlg = build("--keys" in argv)
    dlg.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv))

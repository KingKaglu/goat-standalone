"""Read/write cells of a spreadsheet through LibreOffice (Linux stand-in for
Excel COM). Runs under the SYSTEM python3 (python3-uno), not GOAT's venv:

  echo '{"path": "...ods", "sets": [{"sheet": "Nov 2026", "cell": "D29",
         "value": 0.5, "add": false}], "gets": [["Nov 2026", "I13"]]}' \
    | /usr/bin/python3 lo_sheet.py

Sets run first, then a full recalculation, then gets; the file is saved only
when something was set. Prints JSON: {"sheets": [...], "old": [...],
"values": {"Nov 2026!I13": 8.29}} or {"error": "..."}.
A private LibreOffice profile is used, so his own LibreOffice window (if open)
is untouched; a workbook he has open in it is refused, not overwritten.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

PROFILE = os.path.join(os.path.expanduser("~"), ".cache", "goat-lo-profile")


def _lock_held(path: str) -> bool:
    d, n = os.path.split(os.path.abspath(path))
    return os.path.exists(os.path.join(d, f".~lock.{n}#"))


def main() -> dict:
    import uno  # noqa: PLC0415 — only system python3 has it
    from com.sun.star.beans import PropertyValue  # noqa: PLC0415

    req = json.loads(sys.stdin.read() or "{}")
    path = os.path.abspath(req["path"])
    if not os.path.exists(path):
        return {"error": f"not found: {path}"}
    sets, gets = req.get("sets") or [], req.get("gets") or []
    if sets and _lock_held(path):
        return {"error": "the workbook is open in LibreOffice; close it (or save "
                         "and close) so the new hours don't get overwritten"}

    pipe = f"goat_lo_{os.getpid()}"
    proc = subprocess.Popen(
        ["soffice", "--headless", "--invisible", "--norestore", "--nologo",
         "--nodefault", "--nolockcheck", f"-env:UserInstallation=file://{PROFILE}",
         f"--accept=pipe,name={pipe};urp;StarOffice.ComponentContext"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    doc = None
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", local)
        ctx = None
        for _ in range(150):  # first run builds the profile: can take ~10 s
            try:
                ctx = resolver.resolve(
                    f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
                break
            except Exception:  # noqa: BLE001
                if proc.poll() is not None:
                    return {"error": "LibreOffice exited on start"}
                time.sleep(0.1)
        if ctx is None:
            return {"error": "LibreOffice didn't start"}
        desk = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.frame.Desktop", ctx)

        def prop(n, v):
            p = PropertyValue()
            p.Name, p.Value = n, v
            return p

        doc = desk.loadComponentFromURL(uno.systemPathToFileUrl(path), "_blank", 0,
                                        (prop("Hidden", True),))
        if doc is None:
            return {"error": "LibreOffice couldn't open the workbook"}
        sheets = doc.getSheets()
        names = list(sheets.getElementNames())
        old = []
        for s in sets:
            if s["sheet"] not in names:
                return {"error": f"no sheet named {s['sheet']!r}", "sheets": names}
            c = sheets.getByName(s["sheet"]).getCellRangeByName(s["cell"])
            was = c.getValue()
            old.append(was)
            c.setValue(was + float(s["value"]) if s.get("add") else float(s["value"]))
        doc.calculateAll()
        if sets:
            if doc.isReadonly():
                return {"error": "the workbook opened read-only; nothing saved"}
            doc.store()
        vals = {}
        for sh, cell in gets:
            if sh in names:
                vals[f"{sh}!{cell}"] = sheets.getByName(sh).getCellRangeByName(cell).getValue()
        return {"sheets": names, "old": old, "values": vals}
    finally:
        try:
            if doc is not None:
                doc.close(True)
        except Exception:  # noqa: BLE001
            pass
        try:
            desk.terminate()  # noqa: F821 — may not exist if start failed
        except Exception:  # noqa: BLE001
            pass
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()


if __name__ == "__main__":
    try:
        out = main()
    except Exception as e:  # noqa: BLE001
        out = {"error": f"{type(e).__name__}: {e}"}
    print(json.dumps(out))

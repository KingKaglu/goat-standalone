"""Large model files Aeon downloads on first run (not shipped in the installer).

Every file has a pinned URL (HuggingFace commit, not "main") and a SHA-256
taken from the hub's LFS metadata and checked against a known-good local copy.
Downloads resume from a .part file and are verified before they are moved into
place; a bad checksum deletes the file and reports it.

    python aeon_models.py list
    python aeon_models.py get [--all | --georgian | name ...]
    Aeon --run aeon_models get

ensure_required(progress) is what the app calls at start; download_dialog()
shows a Qt progress bar.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
from dataclasses import dataclass

from goat_paths import GOAT_ROOT

WHISPER = "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/375a0fe641dea077c2a47b4e9a056d6da521eed3"
KA_ONNX = ("https://huggingface.co/OpenVoiceOS/stt_ka_fastconformer_hybrid_large_pc_onnx/resolve/"
           "fa19e061165a0238fe6477c65cdc3357d56f5788")


@dataclass(frozen=True)
class Model:
    name: str
    path: str           # relative to the data dir (matches stt_whisper / tts_piper paths)
    url: str
    sha256: str
    size: int
    required: bool
    what: str


MODELS: list[Model] = [
    Model("whisper-base-en", "stt/ggml-base.en.bin", f"{WHISPER}/ggml-base.en.bin",
          "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002", 147964211, True,
          "English speech recognition (offline)"),
    Model("piper-jenny", "tts/en_GB-jenny_dioco-medium.onnx",
          f"{PIPER}/en/en_GB/jenny_dioco/medium/en_GB-jenny_dioco-medium.onnx",
          "469c630d209e139dd392a66bf4abde4ab86390a0269c1e47b4e5d7ce81526b01", 63201294, True,
          "Offline voice (used when the internet voice is unavailable)"),
    Model("piper-jenny-cfg", "tts/en_GB-jenny_dioco-medium.onnx.json",
          f"{PIPER}/en/en_GB/jenny_dioco/medium/en_GB-jenny_dioco-medium.onnx.json",
          "a9a7a93a317c9a3cb6563e37eb057df9ef09c06188a8a4341b0fcb58cba54dd4", 4895, True,
          "Offline voice settings"),
    Model("piper-alan", "tts/en_GB-alan-low.onnx", f"{PIPER}/en/en_GB/alan/low/en_GB-alan-low.onnx",
          "a1f60584620a2bed203de823d08f5abb336fb15f3d6f33f8c341e3e2cabf5dde", 63104526, False,
          "Second offline voice (male)"),
    Model("piper-alan-cfg", "tts/en_GB-alan-low.onnx.json",
          f"{PIPER}/en/en_GB/alan/low/en_GB-alan-low.onnx.json",
          "c8164cc04b6ce102c651ce4a1e788e8429fa638501fca0723860718d4b44637e", 4170, False,
          "Second offline voice settings"),
    Model("piper-natia-ka", "tts/ka_GE-natia-medium.onnx",
          f"{PIPER}/ka/ka_GE/natia/medium/ka_GE-natia-medium.onnx",
          "04bdacf188fa24499885f9109b395fe8561a05ec2cd90d55453ec5beed7af460", 63201294, False,
          "Offline Georgian voice"),
    Model("piper-natia-ka-cfg", "tts/ka_GE-natia-medium.onnx.json",
          f"{PIPER}/ka/ka_GE/natia/medium/ka_GE-natia-medium.onnx.json",
          "906436d0f8de79fcd65576470b10c7ea937c750f9b6b6dafc72a27cebd4a88f6", 4842, False,
          "Offline Georgian voice settings"),
    Model("ka-fastconformer", "stt/fastconformer-ka/model.int8.onnx", f"{KA_ONNX}/model.int8.onnx",
          "cca283ad5b3af6d61f9acdd24e58169a40fd48c7c737aaf085f8b7a657f9701f", 131652238, False,
          "Georgian speech recognition, offline (NVIDIA FastConformer, CC-BY-4.0)"),
    Model("ka-fastconformer-vocab", "stt/fastconformer-ka/vocab.txt", f"{KA_ONNX}/vocab.txt",
          "a56cd6fbb72e8666ae3f8aab3752b3637a11a97de56724bfa25ba3915dd2f988", 23251, False,
          "Georgian speech recognition vocabulary"),
    Model("whisper-turbo", "stt/ggml-large-v3-turbo-q8_0.bin", f"{WHISPER}/ggml-large-v3-turbo-q8_0.bin",
          "317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1", 874188075, False,
          "Large English recognizer (only useful with an NVIDIA GPU)"),
]

GEORGIAN = ("ka-fastconformer", "ka-fastconformer-vocab", "piper-natia-ka", "piper-natia-ka-cfg")
BY_NAME = {m.name: m for m in MODELS}


class ChecksumError(RuntimeError):
    pass


def dest(m: Model) -> str:
    return os.path.join(GOAT_ROOT, *m.path.split("/"))


def present(m: Model) -> bool:
    p = dest(m)
    return os.path.isfile(p) and os.path.getsize(p) == m.size


def missing(required_only: bool = True) -> list[Model]:
    return [m for m in MODELS if (m.required or not required_only) and not present(m)]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(m: Model, progress=None, *, client=None, cancel=None) -> str:
    """Fetch one model (resumable), verify SHA-256, move into place.
    progress(done_bytes, total_bytes, model) is called as it goes."""
    import httpx
    final = dest(m)
    os.makedirs(os.path.dirname(final), exist_ok=True)
    part = final + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have > m.size:
        os.remove(part)
        have = 0
    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(30.0, read=60.0), follow_redirects=True,
                                    headers={"User-Agent": "Aeon-desktop"})
    try:
        if have < m.size:
            headers = {"Range": f"bytes={have}-"} if have else {}
            with client.stream("GET", m.url, headers=headers) as r:
                if r.status_code == 200 and have:
                    have = 0           # server ignored the range: start over
                    mode = "wb"
                elif r.status_code in (200, 206):
                    mode = "ab" if have else "wb"
                else:
                    raise RuntimeError(f"{m.name}: HTTP {r.status_code}")
                with open(part, mode) as f:
                    last = 0.0
                    for chunk in r.iter_bytes(1 << 16):
                        if cancel is not None and cancel():
                            raise KeyboardInterrupt("cancelled")
                        f.write(chunk)
                        have += len(chunk)
                        now = time.monotonic()
                        if progress and (now - last > 0.1 or have >= m.size):
                            progress(have, m.size, m)
                            last = now
        got = sha256_file(part)
        if got != m.sha256:
            os.remove(part)
            raise ChecksumError(f"{m.name}: checksum mismatch (got {got[:12]}…, expected "
                                f"{m.sha256[:12]}…) — the download was corrupted; try again")
        os.replace(part, final)
        return final
    finally:
        if own:
            client.close()


def ensure(models: list[Model], progress=None, cancel=None) -> list[str]:
    """Download what's missing. Returns a list of error strings (empty = ok)."""
    errors = []
    for m in models:
        if present(m):
            continue
        try:
            download(m, progress, cancel=cancel)
        except KeyboardInterrupt:
            errors.append(f"{m.name}: cancelled")
            break
        except Exception as e:  # noqa: BLE001 — report, keep going with the rest
            errors.append(f"{m.name}: {e}")
    return errors


def ensure_required(progress=None, cancel=None) -> list[str]:
    return ensure(missing(True), progress, cancel)


def download_dialog(parent=None, models: list[Model] | None = None, lang: str = "en") -> list[str]:
    """Modal Qt progress dialog for the given (default: missing required) models."""
    import threading

    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication, QProgressDialog
    models = models if models is not None else missing(True)
    if not models:
        return []
    total = sum(m.size for m in models)
    mb = total / 1e6
    label = (f"Downloading speech models ({mb:.0f} MB, one time)…" if lang != "ka"
             else f"მეტყველების მოდელების ჩამოტვირთვა ({mb:.0f} MB, ერთჯერადად)…")
    dlg = QProgressDialog(label, "Cancel" if lang != "ka" else "გაუქმება", 0, 1000, parent)
    dlg.setWindowTitle("Aeon")
    dlg.setMinimumDuration(0)
    dlg.setAutoClose(False)

    class B(QObject):
        tick = Signal(int, str)
        finished = Signal(list)
    b = B()
    result: dict = {}

    def prog(have, size, m):
        base = sum(x.size for x in models[:models.index(m)])
        b.tick.emit(int(1000 * (base + have) / total), m.what)

    def work():
        errs = ensure(models, prog, cancel=lambda: result.get("cancel", False))
        b.finished.emit(errs)

    b.tick.connect(lambda v, what: (dlg.setValue(v), dlg.setLabelText(f"{label}\n{what}")))
    b.finished.connect(lambda errs: (result.__setitem__("errs", errs), dlg.close()))
    dlg.canceled.connect(lambda: result.__setitem__("cancel", True))
    threading.Thread(target=work, daemon=True).start()
    while "errs" not in result:
        QApplication.processEvents()
        time.sleep(0.03)
    return result["errs"]


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] == "list":
        for m in MODELS:
            print(f"{'*' if m.required else ' '} {m.name:24} {m.size / 1e6:7.1f} MB  "
                  f"{'present' if present(m) else 'missing':8} {m.what}")
        return 0
    if argv[0] == "get":
        names = argv[1:]
        if names == ["--all"]:
            todo = MODELS
        elif names == ["--georgian"]:
            todo = [BY_NAME[n] for n in GEORGIAN]
        elif names:
            todo = [BY_NAME[n] for n in names]
        else:
            todo = missing(True)

        def prog(h, s, m):
            print(f"\r{m.name}: {100 * h / s:5.1f}%", end="", flush=True)
        errs = ensure(todo, prog)
        print()
        for e in errs:
            print("ERROR", e)
        return 1 if errs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))

"""Which Piper text processors ("phoneme types") this installation can run.

Piper voices turn text into phonemes in different ways. espeak-ng covers most languages; a few voices use
their own processor from piper-tts:

- ``text`` (Ukrainian), ``hebrew`` (Nakdimon diacritizer, bundled ONNX) and ``lithuanian`` (espeak-ng plus a
  stress dictionary) need nothing beyond piper-tts itself.
- ``japanese`` needs pyopenjtalk-plus, ``thai`` needs tltk and unicode-rbnf, and ``pinyin`` (Chinese) needs
  g2pW, transformers (tokenizer only), unicode-rbnf and sentence-stream, plus the g2pW model (113 MB),
  downloaded the first time a Chinese voice is installed.

Availability is checked without importing the heavy packages.
"""

from __future__ import annotations

import importlib.util
import logging
import tarfile
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

ALWAYS = frozenset({"espeak", "text", "hebrew", "lithuanian"})
NEEDS: dict[str, tuple[str, ...]] = {
    "japanese": ("pyopenjtalk",),
    "thai": ("tltk", "pandas", "unicode_rbnf"),
    "pinyin": ("transformers", "tokenizers", "unicode_rbnf", "sentence_stream"),
}
LABELS = {
    "espeak": "eSpeak NG", "text": "Letters (no phonemizer)", "hebrew": "Hebrew (Nakdimon)",
    "lithuanian": "Lithuanian stress dictionary", "japanese": "Japanese (OpenJTalk)", "thai": "Thai (TLTK)",
    "pinyin": "Chinese (g2pW)",
}

G2PW_URL = ("https://huggingface.co/datasets/rhasspy/piper-checkpoints/resolve/main/zh/zh_CN/_resources/"
            "g2pw.tar.gz?download=true")
G2PW_SIZE = 112_991_734
# Shipped with VoiceGen (Apache-2.0): the g2pW lookup tables (from the g2pW package) and the bert-base-chinese
# tokenizer vocabulary (google-bert/bert-base-chinese @ 8f23c25), so Chinese never needs the Hugging Face hub.
ZH_DATA = Path(__file__).with_name("zh_data")
_G2PW_TABLES = ("bopomofo_to_pinyin_wo_tune_dict.json", "char_bopomofo_dict.json", "bert-base-chinese_s2t_dict.txt")
_G2PW_CONFIG = """# written by VoiceGen: use the bundled tokenizer next to this file instead of the Hugging Face hub
import os
model_source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bert-base-chinese")
"""


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@lru_cache
def available() -> frozenset[str]:
    ok = set(ALWAYS)
    for ptype, modules in NEEDS.items():
        if all(_has(m) for m in modules):
            ok.add(ptype)
    return frozenset(ok)


def is_available(phoneme_type: str) -> bool:
    return phoneme_type in available()


def resources_dir() -> Path:
    """Where processors keep downloaded resources (the g2pW model lives in <this>/g2pW)."""
    from ..config import get_settings

    d = get_settings().models_dir / "resources"
    d.mkdir(parents=True, exist_ok=True)
    return d


def g2pw_ready() -> bool:
    d = resources_dir() / "g2pW"
    return (d / "g2pw.onnx").is_file() and (d / "bert-base-chinese" / "vocab.txt").is_file() \
        and all((d / t).is_file() for t in _G2PW_TABLES)


def _complete_g2pw(d: Path) -> None:
    """Add the shipped tables and tokenizer to an unpacked g2pW folder and point its config at them."""
    import shutil

    for t in _G2PW_TABLES:
        shutil.copyfile(ZH_DATA / t, d / t)
    shutil.copytree(ZH_DATA / "bert-base-chinese", d / "bert-base-chinese", dirs_exist_ok=True)
    keep = []
    cfg = d / "config.py"
    if cfg.is_file():
        keep = [ln for ln in cfg.read_text(encoding="utf-8").splitlines()
                if not ln.strip().startswith(("model_source", "import os", "# written by VoiceGen"))]
    cfg.write_text("\n".join(keep + [_G2PW_CONFIG]), encoding="utf-8")


def ensure_g2pw(progress: Callable[[int, int], None] | None = None, cancel=None) -> None:
    """Download and unpack the g2pW model (Chinese) once, with progress; atomic via a temp folder."""
    if g2pw_ready():
        return
    root = resources_dir()
    if (root / "g2pW" / "g2pw.onnx").is_file():  # model present (older install): only add the local files
        _complete_g2pw(root / "g2pW")
        return
    tmp_tar = root / "g2pw.tar.gz.part"
    tmp_dir = root / "g2pW.part"
    req = urllib.request.Request(G2PW_URL, headers={"User-Agent": "VoiceGen/1.0.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_tar, "wb") as f:
        total = int(resp.headers.get("Content-Length") or G2PW_SIZE)
        done = 0
        while True:
            if cancel is not None and cancel.is_set():
                from .downloader import DownloadCancelled

                f.close()
                tmp_tar.unlink(missing_ok=True)
                raise DownloadCancelled("Cancelled")
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    import shutil

    shutil.rmtree(tmp_dir, ignore_errors=True)
    with tarfile.open(tmp_tar, "r:gz") as tar:
        tar.extractall(tmp_dir, filter="data")
    # the archive holds a g2pW/ folder (or the files directly)
    inner = tmp_dir / "g2pW" if (tmp_dir / "g2pW" / "g2pw.onnx").is_file() else tmp_dir
    _complete_g2pw(inner)
    target = root / "g2pW"
    shutil.rmtree(target, ignore_errors=True)
    shutil.move(str(inner), str(target))
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_tar.unlink(missing_ok=True)
    if not g2pw_ready():
        raise RuntimeError("The g2pW model archive did not contain g2pw.onnx")
    log.info("g2pW model installed in %s", target)

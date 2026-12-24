"""Objective English intelligibility check: synthesise English with every built-in
voice, transcribe with Whisper base.en (faster-whisper), report word error rate.

Optional tool (needs `pip install -r requirements-dev.txt` and the Whisper model):
    python -m voicegen.voices.intelligibility
Writes data/english_wer.json.
"""

from __future__ import annotations

import json
import re
import sys

import numpy as np

from ..audio.io import load_audio
from ..audio.processing import resample
from ..config import get_settings
from ..export import FORMATS  # noqa: F401  (keeps import side effects consistent)
from ..inference.pipeline import TTSRequest, run_tts
from .library import get_library

SENTENCES = [
    "The train to Hyderabad leaves at seven in the morning.",
    "Please send me the report before the meeting tomorrow.",
    "My sister bought fresh vegetables from the market.",
    "Thank you very much for your help with the project.",
]
WHISPER_REPO_FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]


def words(s: str) -> list[str]:
    """Lower-case words; digits written by the ASR ("7") become words ("seven")."""
    from num2words import num2words

    s = re.sub(r"\d+", lambda m: " " + num2words(int(m.group(0))) + " ", s.lower())
    return re.sub(r"[^a-z ]", " ", s.replace("-", " ")).split()


def wer(ref: str, hyp: str) -> float:
    r, h = words(ref), words(hyp)
    d = np.zeros((len(r) + 1, len(h) + 1), dtype=int)
    d[:, 0] = range(len(r) + 1)
    d[0, :] = range(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (r[i - 1] != h[j - 1]))
    return float(d[-1, -1] / max(1, len(r)))


def whisper_dir():
    return get_settings().models_dir / "asr" / "base.en"


def main() -> int:
    from faster_whisper import WhisperModel

    if not (whisper_dir() / "model.bin").exists():
        print(f"Whisper model missing in {whisper_dir()}. Run: python setup.py --with-asr")
        return 2
    asr = WhisperModel(str(whisper_dir()), device="cpu", compute_type="int8")
    tmp = get_settings().data_dir / "asr_tmp"
    out: dict[str, float] = {}
    for v in get_library().all():
        if v["kind"] != "builtin":
            continue
        scores = []
        for i, s in enumerate(SENTENCES):
            res = run_tts(
                TTSRequest(text=s, voice_id=v["id"], language="en", formats=["wav"], normalize_loudness=False),
                out_dir=tmp,
            )
            audio, sr = load_audio(res.files["wav"])
            res.files["wav"].unlink()
            segs, _ = asr.transcribe(resample(audio, sr, 16000), language="en", beam_size=5)
            hyp = " ".join(x.text for x in segs).strip()
            scores.append(wer(s, hyp))
            if i == 0:
                print(f"  {v['id']}: '{hyp}'")
        out[v["id"]] = round(float(np.mean(scores)), 3)
        print(f"{v['id']:10s} English WER = {out[v['id']]:.3f}", flush=True)
    out["_mean"] = round(float(np.mean([x for k, x in out.items() if not k.startswith("_")])), 3)
    out["_asr"] = "faster-whisper base.en int8, beam 5"
    (get_settings().data_dir / "english_wer.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("mean WER", out["_mean"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

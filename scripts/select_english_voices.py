"""Choose the built-in English voices from the 904 LibriTTS-R speakers by measurement (developer tool).

    python scripts/select_english_voices.py

1. Median pitch (F0, YIN) of every speaker reading the same sentence.
2. The 14 lowest- and 14 highest-pitched speakers are transcribed with Whisper base.en; word error rate (WER)
   over three sentences measures intelligibility.
3. Among the clearest candidates of each pitch group, speakers are picked greedily so that their WeSpeaker
   embeddings are as different from each other as possible.
Writes data/english_voice_selection.json (all measurements) and prints the chosen speakers.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voicegen.config import get_settings  # noqa: E402
from voicegen.models.piper_engine import PiperEngine  # noqa: E402
from voicegen.voices import similarity as S  # noqa: E402
from voicegen.voices.intelligibility import wer, whisper_dir  # noqa: E402

PITCH_TEXT = "The quick brown fox jumps over the lazy dog, and then it runs away into the forest."
WER_TEXTS = [
    "The train to London leaves at seven in the morning.",
    "Please send me the report before the meeting tomorrow.",
    "Thank you very much for your help with the project.",
]
PER_GROUP = 14
PICK = 3


def median_f0(audio: np.ndarray, sr: int) -> float:
    import librosa

    f0 = librosa.yin(audio, fmin=60, fmax=400, sr=sr, frame_length=1024)
    rms = librosa.feature.rms(y=audio, frame_length=1024, hop_length=256)[0][: len(f0)]
    voiced = f0[: len(rms)][rms > 0.3 * rms.max()]
    return float(np.median(voiced)) if len(voiced) else 0.0


def main() -> int:
    from faster_whisper import WhisperModel

    s = get_settings()
    eng = PiperEngine(ROOT / "models" / "piper" / "en_US-libritts_r-medium.onnx")
    speakers = eng.config.speaker_id_map
    pitch = {}
    for name, sid in speakers.items():
        a = eng.synthesize(PITCH_TEXT, speaker_id=sid, seed=7)
        pitch[name] = median_f0(a, eng.sample_rate)
    order = sorted(pitch, key=pitch.get)
    groups = {"male": order[:PER_GROUP], "female": order[-PER_GROUP:]}

    asr = WhisperModel(str(whisper_dir()), device="cpu", compute_type="int8")
    from voicegen.audio.processing import resample

    result = {"pitch_hz": pitch, "candidates": {}, "chosen": {}}
    for group, names in groups.items():
        scored = []
        for name in names:
            errs = []
            emb = []
            for i, t in enumerate(WER_TEXTS):
                a = eng.synthesize(t, speaker_id=speakers[name], seed=11 + i)
                segs, _ = asr.transcribe(resample(a, eng.sample_rate, 16000), language="en", beam_size=5)
                errs.append(wer(t, " ".join(x.text for x in segs)))
                emb.append(S.embed(a, eng.sample_rate, s.models_dir))
            e = np.mean(emb, axis=0)
            scored.append(
                {
                    "speaker": name,
                    "f0": round(pitch[name], 1),
                    "wer": round(float(np.mean(errs)), 3),
                    "emb": (e / np.linalg.norm(e)).tolist(),
                }
            )
        clear = sorted(scored, key=lambda x: (x["wer"], x["f0"]))[: PICK * 2]
        picked = [clear[0]]
        while len(picked) < PICK:
            best = max(
                (c for c in clear if c not in picked),
                key=lambda c: min(1 - float(np.dot(c["emb"], p["emb"])) for p in picked),
            )
            picked.append(best)
        result["candidates"][group] = [{k: v for k, v in c.items() if k != "emb"} for c in scored]
        result["chosen"][group] = [{k: v for k, v in c.items() if k != "emb"} for c in picked]
        print(group, [(c["speaker"], c["f0"], c["wer"]) for c in picked], flush=True)
    out = s.data_dir / "english_voice_selection.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

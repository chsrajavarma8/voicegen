"""Measure the built-in voices: speaker-embedding similarity table, pitch, previews.

    python -m voicegen.voices.analyze            # similarity + pitch + previews
    python -m voicegen.voices.analyze --no-previews
    python -m voicegen.voices.analyze --parler   # also measure Indic Parler-TTS voice genders (slow)

Writes data/voice_similarity.json and docs/VOICES.md tables.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import numpy as np

from ..config import get_settings
from ..inference.pipeline import TTSRequest, run_tts
from ..logging_setup import setup_logging
from ..models.manager import get_manager
from . import similarity as S
from .library import get_library

TEXT_A = (
    "ప్రతి రోజు ఉదయం నేను పార్కులో నడుస్తాను. అక్కడ చెట్లు, పక్షులు, పిల్లలు ఉంటారు. "
    "ఆ తర్వాత ఇంటికి వచ్చి వేడి కాఫీ తాగుతాను. మా అమ్మ రుచికరమైన టిఫిన్ చేస్తుంది."
)
TEXT_B = "హైదరాబాద్ ఒక పెద్ద నగరం. ఇక్కడ చాలా మంది ప్రజలు నివసిస్తున్నారు. బిర్యానీ ఇక్కడ చాలా ప్రసిద్ధి చెందింది. సాయంత్రం ట్యాంక్ బండ్ దగ్గర గాలి బాగుంటుంది."

TEXT_HI = "हर सुबह मैं पार्क में टहलता हूँ। वहाँ पेड़, पक्षी और बच्चे होते हैं। फिर मैं घर आकर गरम चाय पीता हूँ।"


def _raw(voice: dict, text: str, seed: int) -> tuple[np.ndarray, int]:
    mgr = get_manager()
    if voice["engine"] == "piper":
        eng = mgr.piper(voice["model"])
        sid = eng.info.speaker_id_map.get(voice["speaker"]) if voice.get("speaker") else None
        return eng.synthesize(text, speaker_id=sid, seed=seed), eng.sample_rate
    if voice["engine"] == "parler":
        eng = mgr.parler()
        return eng.synthesize(text, voice["description"], seed), eng.sample_rate
    raise ValueError(f"cannot analyse engine {voice['engine']}")


def analyze(make_previews: bool = True, parler: bool = False) -> dict:
    s = get_settings()
    lib = get_library()
    voices = [v for v in lib.all() if v["kind"] == "builtin"]
    ids = [v["id"] for v in voices]
    embs, baseline, pitch = [], {}, {}
    for v in voices:
        a, sr = _raw(v, TEXT_A, v["seed"])
        b, _ = _raw(v, TEXT_B, v["seed"] + 7)
        ea, eb = S.embed(a, sr, s.models_dir), S.embed(b, sr, s.models_dir)
        embs.append(ea)
        baseline[v["id"]] = round(float(ea @ eb), 3)
        pitch[v["id"]] = round(S.median_f0(a, sr), 1)
        print(
            f"{v['id']:10s} f0={pitch[v['id']]:6.1f} Hz ({S.gender_from_f0(pitch[v['id']])}, labelled {v['gender']})"
            f"  same-speaker={baseline[v['id']]:.3f}",
            flush=True,
        )
    m = S.cosine_matrix(np.stack(embs))
    best = (0, 1, -2.0)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if m[i, j] > best[2]:
                best = (i, j, float(m[i, j]))
    table = {
        "model": "WeSpeaker ResNet34-LM (VoxCeleb) via sherpa-onnx",
        "voices": ids,
        "matrix": [[round(float(x), 3) for x in row] for row in m],
        "same_speaker_baseline": baseline,
        "pitch_hz": pitch,
        "gender_by_pitch": {k: S.gender_from_f0(f) for k, f in pitch.items()},
        "max_cross_pair": {"a": ids[best[0]], "b": ids[best[1]], "cosine": round(best[2], 3)},
        "texts": [TEXT_A, TEXT_B],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    wer_file = s.data_dir / "english_wer.json"
    if wer_file.exists():
        table["english_wer"] = json.loads(wer_file.read_text(encoding="utf-8"))
    (s.data_dir / "voice_similarity.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nMost similar pair of different voices: {table['max_cross_pair']}")
    print(f"Same-speaker baseline range: {min(baseline.values()):.3f}–{max(baseline.values()):.3f}")

    # optional voices (Hindi, Parler): measure gender by pitch instead of assuming it from a name
    genders = lib.measured_genders()
    for v in lib.optional_voices():
        if v["engine"] == "parler" and not parler:
            continue
        text = TEXT_HI if "hi" in v["languages"] and "te" not in v["languages"] else TEXT_A
        a, sr = _raw(v, text, v["seed"])
        f0 = S.median_f0(a, sr)
        genders[v["id"]] = S.gender_from_f0(f0)
        print(f"{v['id']:16s} f0={f0:6.1f} Hz -> {genders[v['id']]}")
    (s.data_dir / "measured_genders.json").write_text(json.dumps(genders, indent=1), encoding="utf-8")

    if make_previews:
        for v in lib.all():
            if v.get("engine_ready") is False:
                continue
            lang = "te" if "te" in v["languages"] else v["languages"][0]
            from ..api.app import PREVIEW_TEXT

            try:
                res = run_tts(
                    TTSRequest(text=PREVIEW_TEXT[lang], voice_id=v["id"], language=lang, formats=["mp3"]),
                    out_dir=s.previews_dir / "_tmp",
                )
            except Exception as e:  # noqa: BLE001
                print(f"preview {v['id']} skipped: {e}")
                continue
            res.files["mp3"].replace(lib.preview_path(v["id"]))
            print(f"preview {v['id']}: {res.duration_s:.1f} s")
    return table


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-previews", action="store_true")
    ap.add_argument("--parler", action="store_true")
    args = ap.parse_args(argv)
    setup_logging()
    analyze(make_previews=not args.no_previews, parler=args.parler)
    return 0


if __name__ == "__main__":
    sys.exit(main())

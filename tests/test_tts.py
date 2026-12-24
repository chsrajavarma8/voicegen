"""Speech generation with the real models: Telugu, English, mixed, long text, all 10 voices, formats."""

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from voicegen.audio.processing import soft_limit
from voicegen.export import verify_file
from voicegen.inference.pipeline import GenerationError, TTSRequest, run_tts
from voicegen.voices.library import get_library

TE = "నమస్కారం! ఈ రోజు వాతావరణం చాలా బాగుంది."
EN = "Hello! The weather is very nice today."
MIX = "నేను office కి bus లో వెళ్తాను. Meeting 10:30 కి ఉంది."


@pytest.fixture(scope="module")
def voices(models_present):
    vs = [v for v in get_library().all() if v["kind"] == "builtin" and "te" in v["languages"]]
    assert len(vs) == 10
    return vs


def test_ten_builtin_voices_five_per_gender(voices):
    assert sum(v["gender"] == "male" for v in voices) == 5
    assert sum(v["gender"] == "female" for v in voices) == 5
    for v in voices:
        assert {"model", "seed", "languages", "license"} <= v.keys()
        assert "te" in v["languages"]


@pytest.mark.parametrize("vid", [f"male-0{i}" for i in range(1, 6)] + [f"female-0{i}" for i in range(1, 6)])
def test_every_voice_speaks_telugu_and_english(vid, settings, models_present):
    for text, lang in ((TE, "te"), (EN, "en")):
        r = run_tts(TTSRequest(text=text, voice_id=vid, language=lang, formats=["wav"]))
        info = verify_file(r.files["wav"])
        assert info["format"] == "WAV" and info["duration_s"] > 1.0
        assert r.stats["clipped_samples"] == 0 and r.stats["peak"] <= 0.9
        assert r.stats["rms_db"] > -40, "audio is (near) silent"


def test_mixed_text(models_present):
    r = run_tts(TTSRequest(text=MIX, voice_id="female-02", language="te", formats=["wav"]))
    assert r.sentences == 2 and r.duration_s > 2
    assert "పది గంటల ముప్పై నిమిషాలు" in r.normalized_text


def test_long_text_and_pauses(models_present):
    text = " ".join([TE, EN.replace("Hello! ", "")] * 15)  # 45 sentences
    r1 = run_tts(TTSRequest(text=text, voice_id="male-02", language="te", formats=["mp3"], pause_ms=100))
    r2 = run_tts(TTSRequest(text=text, voice_id="male-02", language="te", formats=["mp3"], pause_ms=800))
    assert r1.sentences == r2.sentences >= 30
    # 700 ms more pause per gap must make the file correspondingly longer
    assert r2.duration_s - r1.duration_s > 0.6 * 0.7 * (r1.sentences - 1)


def test_all_formats_valid_and_unique_names(models_present):
    r = run_tts(
        TTSRequest(text=TE, voice_id="female-01", language="te", formats=["wav", "mp3", "flac"], quality="high")
    )
    names = {p.name for p in r.files.values()}
    assert len(names) == 3
    for fmt, p in r.files.items():
        info = verify_file(p)
        assert info["format"] == {"wav": "WAV", "mp3": "MP3", "flac": "FLAC"}[fmt]
        assert info["sample_rate"] == 44100 and abs(info["duration_s"] - r.duration_s) < 0.15
    with open(r.files["wav"], "rb") as f:
        assert f.read(4) == b"RIFF"
    with open(r.files["mp3"], "rb") as f:
        head = f.read(3)
        assert head == b"ID3" or head[0] == 0xFF
    with open(r.files["flac"], "rb") as f:
        assert f.read(4) == b"fLaC"
    r2 = run_tts(TTSRequest(text=TE, voice_id="female-01", language="te", formats=["wav"]))
    assert r2.files["wav"].name not in names


def test_fixed_seed_is_reproducible(models_present):
    a = run_tts(TTSRequest(text=TE, voice_id="male-03", language="te", formats=["wav"]))
    b = run_tts(TTSRequest(text=TE, voice_id="male-03", language="te", formats=["wav"]))
    c = run_tts(TTSRequest(text=TE, voice_id="male-03", language="te", formats=["wav"], seed=12345))
    da, db, dc = (sf.read(str(x.files["wav"]))[0] for x in (a, b, c))
    assert np.array_equal(da, db)
    assert da.shape != dc.shape or not np.array_equal(da, dc)


def test_volume_speed_pitch_change_audio(models_present):
    base = run_tts(TTSRequest(text=TE, voice_id="female-04", language="te", formats=["wav"]))
    fast = run_tts(TTSRequest(text=TE, voice_id="female-04", language="te", formats=["wav"], speed=1.5))
    quiet = run_tts(TTSRequest(text=TE, voice_id="female-04", language="te", formats=["wav"], volume=0.3))
    high = run_tts(TTSRequest(text=TE, voice_id="female-04", language="te", formats=["wav"], pitch=4))
    assert fast.duration_s < base.duration_s * 0.8
    assert quiet.stats["rms_db"] < base.stats["rms_db"] - 8
    from voicegen.voices.similarity import median_f0

    f_base = median_f0(*sf.read(str(base.files["wav"]), dtype="float32"))
    f_high = median_f0(*sf.read(str(high.files["wav"]), dtype="float32"))
    assert f_high > f_base * 1.15  # +4 semitones ≈ +26 %


def test_loud_volume_never_clips(models_present):
    r = run_tts(TTSRequest(text=TE, voice_id="male-04", language="te", formats=["wav"], volume=2.0))
    data, _ = sf.read(str(r.files["wav"]))
    assert np.max(np.abs(data)) <= 0.8915 and r.stats["clipped_samples"] == 0


def test_limiter_guarantee():
    x = np.sin(np.linspace(0, 200, 22050)).astype(np.float32) * 3.0
    y = soft_limit(x, 22050)
    assert np.max(np.abs(y)) <= 0.891 + 1e-6


def test_unsupported_language_raises(models_present):
    with pytest.raises(GenerationError, match="does not speak Hindi"):
        run_tts(TTSRequest(text="नमस्ते", voice_id="male-01", language="hi"))
    with pytest.raises(GenerationError, match="unsupported script"):
        run_tts(TTSRequest(text="வணக்கம் நண்பா", voice_id="male-01", language="te"))


def test_similarity_table_shows_distinct_speakers(settings):
    p = Path(settings.data_dir) / "voice_similarity.json"
    if not p.exists():
        pytest.skip("run python -m voicegen.voices.analyze first")
    t = json.loads(p.read_text(encoding="utf-8"))
    assert len(t["voices"]) == 10
    assert t["max_cross_pair"]["cosine"] < min(t["same_speaker_baseline"].values()) - 0.3
    assert all(t["gender_by_pitch"][v] == ("male" if v.startswith("male") else "female") for v in t["voices"])

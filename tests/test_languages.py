"""Text processors beyond espeak-ng, CJK sentence splitting, number words and exact speed."""

from __future__ import annotations

import numpy as np
import pytest

from voicegen.models import catalog, phonemizers
from voicegen.text.normalize import normalize
from voicegen.text.segment import split_sentences


def test_processors_without_extra_packages_are_always_available():
    assert {"espeak", "text", "hebrew", "lithuanian"} <= phonemizers.available()


def test_catalog_support_follows_installed_processors():
    for v in catalog.voices():
        assert v["supported"] == phonemizers.is_available(v["phoneme_type"])


def test_every_catalog_voice_runs_when_language_packages_are_installed():
    missing = {p for p, mods in phonemizers.NEEDS.items() if not phonemizers.is_available(p)}
    if missing:
        pytest.skip(f"language packages not installed: {sorted(missing)}")
    assert all(v["supported"] for v in catalog.voices())


def test_cjk_sentences_split_without_spaces_and_keep_closing_quotes():
    assert [s.text for s in split_sentences("你好！今天天气很好。我们去北京吧？")] == [
        "你好！",
        "今天天气很好。",
        "我们去北京吧？",
    ]
    assert [s.text for s in split_sentences("「こんにちは。」と言った。")] == ["「こんにちは。」", "と言った。"]
    assert [s.text for s in split_sentences("Hello there. How are you?")] == ["Hello there.", "How are you?"]


def test_long_text_without_spaces_is_split_into_bounded_chunks():
    chunks = split_sentences("天" * 700, max_chars=280)
    assert [len(c.text) for c in chunks] == [280, 280, 140]


def test_numbers_become_words_for_hebrew_and_ukrainian():
    assert normalize("У мене 25 книжок", "uk") == "У мене двадцять п'ять книжок"
    assert "עשרים וחמש" in normalize("יש לי 25 ספרים", "he")
    assert normalize("Код 0123", "uk") == "Код нуль один два три"
    # espeak-ng languages keep digits (espeak-ng reads them itself)
    assert "25" in normalize("Turiu 25 knygas", "lt")


@pytest.fixture(scope="module")
def engine(models_present):
    from voicegen.models.piper_engine import PiperEngine

    return PiperEngine(catalog.find_model("te_IN-venkatesh-medium"))


def test_duration_model_predicts_the_exact_output_length(engine):
    assert engine.duration_session is not None
    phonemes = engine.phonemize("ఈ రోజు వాతావరణం చాలా బాగుంది.")[0]
    ids = engine._voice.phonemes_to_ids(phonemes)
    args = {
        "input": np.array([ids], dtype=np.int64),
        "input_lengths": np.array([len(ids)], dtype=np.int64),
        "scales": np.array([0.667, 1.3, 0.8], dtype=np.float32),
        "ovs_seed": np.array([3], dtype=np.int64),
    }
    if "ovs_spk_mix" in engine._input_names:
        args["ovs_spk_mix"] = engine.speaker_weights(None, None)
    args = {k: v for k, v in args.items() if k in engine._input_names}
    raw = engine.duration_session.run(None, {k: v for k, v in args.items() if k in engine._duration_inputs})[0]
    audio = engine.session.run(None, args)[0].squeeze()
    assert len(audio) == int(np.ceil(raw.reshape(-1) * 1.3).sum()) * 256


@pytest.mark.parametrize("factor", [0.5, 0.75, 1.5, 2.0])
def test_duration_factor_is_exact(engine, factor):
    text = "ఈ రోజు వాతావరణం చాలా బాగుంది."
    base = engine.synthesize(text, seed=4, duration_factor=1.0)
    out = engine.synthesize(text, seed=4, duration_factor=factor)
    assert abs(len(out) / len(base) / factor - 1) < 0.03


def test_letter_based_voices_get_lowercase_text():
    if catalog.find_model("uk_UA-ukrainian_tts-medium") is None:
        pytest.skip("Ukrainian voice not downloaded")
    from voicegen.models.piper_engine import PiperEngine

    e = PiperEngine(catalog.find_model("uk_UA-ukrainian_tts-medium"))
    assert e.phonemize("У мене")[0][0] == "у"

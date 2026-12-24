"""Voice Studio: every control must measurably change the audio; custom voices persist; blending is real."""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf
from conftest import wait_job

from voicegen.inference.pipeline import TTSRequest, run_tts

EN = "The quick brown fox jumps over the lazy dog, then it runs into the forest, and sleeps."
TE = "నమస్కారం, ఈ రోజు వాతావరణం చాలా బాగుంది, మీరు ఎలా ఉన్నారు?"


def gen(**kw):
    base = {"text": EN, "voice_id": "en-male-01", "language": "en", "formats": ["wav"], "seed": 7}
    base.update(kw)
    r = run_tts(TTSRequest(**base))
    audio, sr = sf.read(str(r.files["wav"]), dtype="float32")
    return r, audio, sr


def f0(audio, sr):
    import librosa

    f = librosa.yin(audio, fmin=60, fmax=500, sr=sr, frame_length=1024)
    rms = librosa.feature.rms(y=audio, frame_length=1024, hop_length=256)[0][: len(f)]
    return float(np.median(f[: len(rms)][rms > 0.3 * rms.max()]))


def band_ratio(audio, sr):
    spec = np.abs(np.fft.rfft(audio)) ** 2
    freqs = np.fft.rfftfreq(len(audio), 1 / sr)
    return float(spec[freqs > 3500].sum() / spec[(freqs > 60) & (freqs < 300)].sum())


@pytest.fixture(scope="module")
def ref(models_present):
    return gen()


def test_speed_changes_duration(ref):
    fast = gen(speed=1.5)[0]
    assert fast.duration_s < ref[0].duration_s * 0.8


def test_pitch_raises_f0_and_keeps_duration(ref):
    _, a, sr = gen(pitch=4)
    assert f0(a, sr) > f0(ref[1], ref[2]) * 1.15
    assert abs(len(a) - len(ref[1])) / len(ref[1]) < 0.03


def test_voice_depth_moves_pitch_keeps_duration(ref):
    r, a, sr = gen(timbre=-3)
    assert f0(a, sr) < f0(ref[1], ref[2]) * 0.92
    # VITS rounds phoneme durations up, so the length compensation is approximate (documented)
    assert abs(r.duration_s - ref[0].duration_s) / ref[0].duration_s < 0.2


def test_tone_eq(ref):
    bright = gen(treble_db=9, bass_db=-6)
    warm = gen(treble_db=-6, bass_db=9)
    assert band_ratio(bright[1], bright[2]) > band_ratio(ref[1], ref[2]) * 2
    assert band_ratio(warm[1], warm[2]) < band_ratio(ref[1], ref[2]) / 2


def test_expressiveness_and_rhythm_are_model_inputs(ref):
    calm = gen(noise_scale=0.1)[1]
    lively = gen(noise_scale=1.2)[1]
    assert not np.array_equal(calm, lively)
    r1 = gen(noise_w=0.0)[0]
    r2 = gen(noise_w=1.4)[0]
    assert r1.duration_s != r2.duration_s


def test_comma_pause_adds_silence(ref):
    r = gen(comma_pause_ms=600)[0]
    assert r.duration_s > ref[0].duration_s + 3 * 0.6 * 0.7  # 3 commas


def test_volume_and_seed(ref):
    quiet = gen(volume=0.3)[1]
    assert np.abs(quiet).max() < np.abs(ref[1]).max() * 0.5
    assert np.array_equal(gen()[1], ref[1])  # same seed -> identical
    assert not np.array_equal(gen(seed=8)[1], ref[1])


def test_pronunciation(models_present):
    r = gen(text="Read SQL at 10 am.", lexicon=[{"word": "SQL", "say": "sequel"}])[0]
    assert "sequel" in r.normalized_text
    r = gen(text="Code 2024.", number_mode="digits")[0]
    assert "two zero two four" in r.normalized_text
    r = gen(text="NASA is here.", spell_acronyms=True)[0]
    assert "N A S A" in r.normalized_text


def test_speaker_blend_is_between_both_speakers(models_present, settings):
    from voicegen.voices import similarity as S

    def emb(mix):
        r = run_tts(TTSRequest(text=TE, voice_id="male-02", language="te", formats=["wav"], seed=3, speaker_mix=mix))
        a, sr = sf.read(str(r.files["wav"]), dtype="float32")
        return S.embed(a, sr, settings.models_dir)

    if not S.speaker_model_path(settings.models_dir).exists():
        pytest.skip("speaker embedding model not downloaded")
    a = emb([{"speaker": "tem_07220", "weight": 1}])
    b = emb([{"speaker": "tef_04261", "weight": 1}])
    m = emb([{"speaker": "tem_07220", "weight": 0.5}, {"speaker": "tef_04261", "weight": 0.5}])
    ab = float(np.dot(a, b))
    assert float(np.dot(m, a)) > ab and float(np.dot(m, b)) > ab


def test_blend_on_single_speaker_model_is_a_clear_error(models_present):
    from voicegen.inference.pipeline import GenerationError

    with pytest.raises(GenerationError) as e:
        gen(voice_id="en-female-04", speaker_mix=[{"speaker": "x", "weight": 1}])
    assert e.value.info.code == "BLEND_UNSUPPORTED"


VOICE = {
    "name": "Narrator Test",
    "description": "deep and slow",
    "gender": "male",
    "base_voice_id": "en-male-02",
    "language": "en",
    "style": "narration",
    "speaker_mix": [],
    "params": {
        "speed": 0.8,
        "pitch": -1,
        "timbre": -1,
        "volume": 1.0,
        "bass_db": 3,
        "treble_db": 0,
        "noise_scale": 0.5,
        "noise_w": 0.6,
        "pause_ms": 500,
        "paragraph_pause_ms": 900,
        "comma_pause_ms": 100,
        "seed": 42,
    },
    "pronunciation": {
        "lexicon": [{"word": "VoiceGen", "say": "voice gen"}],
        "number_mode": "words",
        "spell_acronyms": False,
    },
    "preview_text": "Hello from my custom voice.",
}


def test_custom_voice_lifecycle(client):
    r = client.post("/api/custom-voices", json=VOICE)
    assert r.status_code == 201, r.text
    v = r.json()
    vid = v["id"]
    assert vid.startswith("custom-narrator-test") and v["kind"] == "custom" and v["languages"] == ["en"]

    # saved voices survive a restart: a fresh library reads them from disk
    from voicegen.voices.library import VoiceLibrary

    assert VoiceLibrary().get(vid)["custom"]["params"]["speed"] == 0.8

    # the saved settings drive generation (slow speed -> longer than the base voice)
    text = "VoiceGen makes speech on your computer, quickly and privately."

    def run(voice):
        j = client.post("/api/tts", json={"text": text, "voice_id": voice, "language": "en", "formats": ["wav"]})
        assert j.status_code == 202, j.text
        return wait_job(client, j.json()["job_id"])

    custom, base = run(vid), run("en-male-02")
    assert custom["status"] == base["status"] == "done"
    assert custom["result"]["duration_s"] > base["result"]["duration_s"] * 1.15
    assert "voice gen" in custom["result"]["normalized_text"]

    # cached preview, rename, edit, duplicate, delete
    assert client.get(f"/api/voices/{vid}/preview").status_code == 200
    assert client.patch(f"/api/custom-voices/{vid}/name", json={"name": "Renamed"}).json()["name"] == "Renamed"
    edited = {**VOICE, "name": "Renamed", "params": {**VOICE["params"], "speed": 1.3}}
    assert client.put(f"/api/custom-voices/{vid}", json=edited).json()["custom"]["params"]["speed"] == 1.3
    dup = client.post(f"/api/custom-voices/{vid}/duplicate").json()
    assert dup["name"] == "Renamed (copy)" and dup["id"] != vid
    names = [x["name"] for x in client.get("/api/custom-voices").json()]
    assert "Renamed" in names and "Renamed (copy)" in names
    for x in (vid, dup["id"]):
        assert client.delete(f"/api/voices/{x}").status_code == 200
    assert client.get(f"/api/voices/{vid}").status_code == 404


def test_custom_voice_validation(client):
    bad = {**VOICE, "params": {**VOICE["params"], "speed": 5}}
    r = client.post("/api/custom-voices", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"
    r = client.post("/api/custom-voices", json={**VOICE, "base_voice_id": "nope"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "VOICE_NOT_FOUND"
    r = client.post("/api/custom-voices", json={**VOICE, "name": "   "})
    assert r.status_code == 422


def test_blended_custom_voice_and_studio_preview(client):
    body = {
        **VOICE,
        "name": "Blend",
        "base_voice_id": "male-02",
        "language": "te",
        "speaker_mix": [{"speaker": "tem_07220", "weight": 0.6}, {"speaker": "tef_04261", "weight": 0.4}],
        "pronunciation": {"lexicon": [], "number_mode": "words", "spell_acronyms": False},
    }
    v = client.post("/api/custom-voices", json=body).json()
    assert "blend of tem_07220 60%, tef_04261 40%" in v["source"]
    r = client.post(
        "/api/studio/preview",
        json={
            "text": TE,
            "language": "te",
            "base_voice_id": "male-02",
            "speaker_mix": body["speaker_mix"],
            "params": VOICE["params"],
        },
    )
    assert r.status_code == 202
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "done", job
    audio = client.get(job["result"]["url"])
    assert audio.status_code == 200 and audio.content[:4] == b"RIFF"
    client.delete(f"/api/voices/{v['id']}")


def test_structured_errors(client):
    r = client.post("/api/tts", json={"text": "  ", "voice_id": "male-01", "language": "te"})
    e = r.json()["error"]
    assert r.status_code == 400 and e["code"] == "TEXT_EMPTY"
    assert e["title"] and e["description"] and e["solution"] and e["category"] == "input"
    r = client.post("/api/tts", json={"text": "வணக்கம்", "voice_id": "male-01", "language": "te"})
    assert r.json()["error"]["category"] == "language" and r.json()["error"]["reason"]
    r = client.post("/api/tts", json={"text": "Hallo", "voice_id": "male-01", "language": "zz"})
    assert r.json()["error"]["code"] == "LANGUAGE_UNSUPPORTED"


def test_languages_catalog_and_flags_data(client, monkeypatch):
    langs = {x["code"]: x for x in client.get("/api/languages").json()}
    assert len(langs) > 40 and langs["te"]["installed_voices"] >= 10 and langs["en"]["installed_voices"] >= 7
    assert {r["region"] for r in langs["en"]["regions"]} >= {"US", "GB"}
    de = client.get("/api/catalog?language=de").json()
    assert de and all({"license", "size_bytes", "installed", "supported"} <= x.keys() for x in de)
    assert any(x["license"]["class"] == "permissive" for x in de)
    ja = client.get("/api/catalog?language=ja").json()
    unsupported = [x for x in ja if not x["supported"]]
    if unsupported:
        r = client.post(f"/api/catalog/{unsupported[0]['key']}/install")
        assert r.status_code == 409 and r.json()["error"]["code"] == "VOICE_UNSUPPORTED"
    assert client.post("/api/catalog/nope/install").status_code == 404

    # installing goes through a progress job (network replaced by a local failure here)
    from voicegen.models import catalog as cat

    def boom(key, progress=None, cancel=None):
        progress(50, 100)
        raise RuntimeError("offline")

    monkeypatch.setattr(cat, "install", boom)
    key = next(x["key"] for x in de if not x["installed"] and x["supported"])
    job = wait_job(client, client.post(f"/api/catalog/{key}/install").json()["job_id"])
    assert job["status"] == "failed" and job["error_info"]["code"] == "NETWORK_FAILED"
    assert job["error_info"]["category"] == "network"


def test_diagnostics_and_logs_are_redacted(client):
    import os
    from pathlib import Path

    d = client.get("/api/diagnostics").json()
    assert d["app"]["version"] == "1.0.0" and d["voices"]["installed"] >= 17
    blob = str(d) + str(client.get("/api/logs?lines=50").json())
    assert str(Path.home()) not in blob
    user = os.environ.get("USERNAME")
    if user and len(user) > 2:
        assert user.lower() not in blob.lower()


def test_history_search_and_clear(client):
    j = client.post(
        "/api/tts",
        json={"text": "Searchable unique words.", "voice_id": "en-female-01", "language": "en", "formats": ["mp3"]},
    ).json()
    wait_job(client, j["job_id"])
    found = client.get("/api/history?q=unique").json()
    assert found and found[0]["text"] == "Searchable unique words."
    assert client.get("/api/history?q=%25_nothing").json() == []
    r = client.delete("/api/history").json()
    assert r["deleted"] >= 1 and client.get("/api/history").json() == []

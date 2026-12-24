"""Recording intake with synthetic audio (TTS speech + generated noise) in every input format."""

import hashlib
from pathlib import Path

import av
import numpy as np
import pytest
import soundfile as sf
from conftest import wait_job

from voicegen.audio.io import load_audio
from voicegen.inference.pipeline import TTSRequest, run_tts
from voicegen.training.recordings import process_file


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def speech(models_present, tmp_path_factory):
    """~9 s of synthetic Telugu speech at 22.05 kHz."""
    text = "ఇది ఒక పరీక్ష రికార్డింగ్. నేను ఈ రోజు మార్కెట్‌కు వెళ్లాను. అక్కడ చాలా పండ్లు ఉన్నాయి."
    r = run_tts(
        TTSRequest(text=text, voice_id="female-03", language="te", formats=["wav"], pause_ms=300),
        out_dir=tmp_path_factory.mktemp("src"),
    )
    data, sr = sf.read(str(r.files["wav"]), dtype="float32")
    pad = np.zeros(int(sr * 0.8), dtype=np.float32)
    return np.concatenate([pad, data, pad]), sr


def write_m4a(path: Path, audio: np.ndarray, sr: int) -> None:
    with av.open(str(path), "w", format="mp4") as c:
        st = c.add_stream("aac", rate=sr)
        st.codec_context.layout = "mono"
        frame_size = 1024
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        for i in range(0, len(pcm), frame_size):
            chunk = pcm[i : i + frame_size]
            fr = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16", layout="mono")
            fr.sample_rate = sr
            for pkt in st.encode(fr):
                c.mux(pkt)
        for pkt in st.encode(None):
            c.mux(pkt)


@pytest.mark.parametrize("ext", ["wav", "mp3", "flac", "ogg", "m4a"])
def test_every_format_processed_original_untouched(speech, tmp_path, ext):
    audio, sr = speech
    src = tmp_path / f"rec.{ext}"
    if ext == "m4a":
        write_m4a(src, audio, sr)
    else:
        sf.write(str(src), audio, sr, format={"wav": "WAV", "mp3": "MP3", "flac": "FLAC", "ogg": "OGG"}[ext])
    before = sha(src)
    rep = process_file(src, "female", out_dir=tmp_path / "out")
    assert sha(src) == before and rep["original_unchanged"]
    assert rep["usable"], rep["checks"]
    out = Path(rep["output"]["path"])
    data, osr = sf.read(str(out))
    assert osr == 24000 and data.ndim == 1
    assert rep["output"]["duration_s"] < rep["input"]["duration_s"]  # edge silence trimmed
    assert np.max(np.abs(data)) <= 0.8915
    assert (tmp_path / "out" / f"{rep['id']}.report.json").exists()
    assert any("noise reduction skipped" in s for s in rep["steps"])


def test_noisy_recording_gets_denoised(speech, tmp_path):
    audio, sr = speech
    rng = np.random.default_rng(0)
    noisy = audio + rng.normal(0, 0.02, len(audio)).astype(np.float32)
    src = tmp_path / "noisy.wav"
    sf.write(str(src), noisy, sr)
    rep = process_file(src, "male", out_dir=tmp_path / "out")
    assert rep["input"]["snr_db_estimate"] < 20
    assert any(s.startswith("noise reduction (stationary") for s in rep["steps"])
    clean_out, _ = load_audio(Path(rep["output"]["path"]))
    # noise floor in the processed file must be lower than in the input
    from voicegen.training.recordings import measure

    assert measure(clean_out, 24000)["noise_floor_db"] < rep["input"]["noise_floor_db"] - 3


def test_too_short_and_silent_rejected(tmp_path):
    sr = 16000
    short = tmp_path / "short.wav"
    sf.write(str(short), np.sin(np.linspace(0, 300, sr)).astype(np.float32) * 0.3, sr)
    rep = process_file(short, "male", out_dir=tmp_path / "out")
    assert not rep["usable"] and rep["output"] is None
    assert any(c["name"] == "duration" and c["level"] == "error" for c in rep["checks"])
    silent = tmp_path / "silent.wav"
    sf.write(str(silent), np.zeros(sr * 5, dtype=np.float32), sr)
    rep = process_file(silent, "male", out_dir=tmp_path / "out")
    assert not rep["usable"]


def test_unsupported_format(tmp_path):
    p = tmp_path / "x.aiff"
    p.write_bytes(b"0000")
    with pytest.raises(ValueError, match="Unsupported"):
        process_file(p, "male", out_dir=tmp_path)


def test_consent_required_and_label(client, speech, settings):
    audio, sr = speech
    src = Path(settings.input_dir) / "female" / "my_sample.wav"
    sf.write(str(src), audio, sr)
    try:
        items = client.get("/api/recordings").json()["items"]
        assert [i["name"] for i in items] == ["my_sample.wav"]
        job = wait_job(client, client.post("/api/recordings/process").json()["id"])
        assert job["result"]["processed"] == 1 and job["result"]["reports"][0]["usable"]
        rid = items[0]["id"]
        body = {
            "recording_id": rid,
            "name": "My Voice",
            "gender": "female",
            "reference_text": "ఇది ఒక పరీక్ష",
            "consent": {
                "is_my_voice_or_have_permission": True,
                "speaker_name": "Test Speaker",
                "will_not_impersonate": False,
                "understands_non_commercial": True,
            },
        }
        r = client.post("/api/voices/reference", json=body)
        assert r.status_code == 400 and "consent" in r.json()["detail"]
        body["consent"]["will_not_impersonate"] = True
        r = client.post("/api/voices/reference", json=body)
        assert r.status_code == 201, r.text
        v = r.json()
        assert v["kind"] == "reference-conditioned" and "not trained" in v["source"]
        assert v["non_commercial"] is True and "reference_audio" not in v
        listed = {x["id"]: x for x in client.get("/api/voices").json()}
        assert listed[v["id"]]["kind"] == "reference-conditioned"
        # generating with it fails clearly when OmniVoice is not installed (it is not, by default)
        if not listed[v["id"]]["engine_ready"]:
            j = wait_job(
                client,
                client.post(
                    "/api/tts", json={"text": "ఇది ఒక పరీక్ష.", "voice_id": v["id"], "language": "te", "formats": ["mp3"]}
                ).json()["job_id"],
            )
            assert j["status"] == "failed" and "OmniVoice" in j["error"] and j["error_info"]["code"] == "MODEL_MISSING"
        assert client.delete(f"/api/voices/{v['id']}").status_code == 200
        assert src.exists(), "original recording must never be deleted"
    finally:
        src.unlink(missing_ok=True)

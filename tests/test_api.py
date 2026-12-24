"""API: the main flow, error handling, empty input/ folder, web-mode limits."""

import io

import soundfile as sf
from conftest import wait_job

TE = "నమస్కారం! ఇది ఒక పరీక్ష."


def test_health_config_system(client):
    assert client.get("/api/health").json()["status"] == "ok"
    cfg = client.get("/api/config").json()
    assert set(cfg["formats"]) == {"wav", "mp3", "flac"}
    assert {lang["code"] for lang in cfg["languages"]} >= {"te", "en", "hi"}
    sysinfo = client.get("/api/system").json()
    assert sysinfo["ram_total_gb"] > 0 and "capabilities" in sysinfo


def test_voice_filters(client):
    allv = [v for v in client.get("/api/voices").json() if v["kind"] == "builtin"]
    assert len(allv) == 17  # 10 Telugu (+ accented English) and 7 native English
    assert len([v for v in allv if v["languages"] == ["en"]]) == 7
    male = client.get("/api/voices?gender=male&language=te").json()
    female = client.get("/api/voices?gender=female&language=te").json()
    assert len([v for v in male if v["kind"] == "builtin"]) == 5
    assert len([v for v in female if v["kind"] == "builtin"]) == 5
    assert all(v["engine_ready"] for v in allv)
    assert client.get("/api/voices?gender=robot").status_code == 422
    assert client.get("/api/voices/nope").status_code == 404


def test_full_flow_telugu_to_mp3_download(client):
    r = client.post("/api/tts", json={"text": TE, "voice_id": "female-01", "language": "te", "formats": ["mp3", "wav"]})
    assert r.status_code == 202, r.text
    job = wait_job(client, r.json()["job_id"])
    assert job["status"] == "done", job
    res = job["result"]
    mp3 = client.get(res["files"]["mp3"] + "?download=true")
    assert mp3.status_code == 200 and mp3.headers["content-type"] == "audio/mpeg"
    assert "attachment" in mp3.headers["content-disposition"]
    data, sr = sf.read(io.BytesIO(mp3.content))
    assert len(data) / sr > 1.0
    wav = client.get(res["files"]["wav"])
    assert wav.content[:4] == b"RIFF"
    hist = client.get("/api/history").json()
    assert hist[0]["id"] == res["history_id"] and hist[0]["status"] == "done"


def test_preview(client):
    r = client.get("/api/voices/male-05/preview")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and len(r.content) > 5000


def test_api_errors(client):
    base = {"voice_id": "male-01", "language": "te"}
    assert client.post("/api/tts", json={**base, "text": ""}).status_code == 400
    assert client.post("/api/tts", json={**base, "text": "  "}).status_code == 400
    assert client.post("/api/tts", json={"text": TE, "voice_id": "ghost", "language": "te"}).status_code == 404
    r = client.post("/api/tts", json={**base, "text": "வணக்கம்"})
    assert r.status_code == 400 and "unsupported script" in r.json()["detail"]
    r = client.post("/api/tts", json={**base, "text": "Hello", "language": "hi"})
    assert r.status_code == 400 and "does not speak Hindi" in r.json()["detail"]
    assert client.post("/api/tts", json={**base, "text": "x" * 20001}).status_code == 400
    assert client.post("/api/tts", json={**base, "text": TE, "formats": ["ogg"]}).status_code == 400
    assert client.post("/api/tts", json={**base, "text": TE, "speed": 9}).status_code == 400
    assert client.post("/api/tts", json={"text": TE}).status_code == 422
    assert client.post("/api/tts", content=b"not json", headers={"content-type": "application/json"}).status_code == 422
    assert client.get("/api/jobs/doesnotexist").status_code == 404
    assert client.get("/api/files/..%2F..%2Fsetup.py").status_code in (400, 404)
    assert client.get("/api/files/evil.exe").status_code == 400
    assert client.get("/api/files/tts_missing.mp3").status_code == 404


def test_cancel_job(client):
    long = " ".join(["ఇది ఒక పొడవైన వాక్యం, దీనిని రద్దు చేయాలి."] * 120)
    r = client.post("/api/tts", json={"text": long, "voice_id": "male-02", "language": "te", "formats": ["wav"]})
    jid = r.json()["job_id"]
    client.post(f"/api/jobs/{jid}/cancel")
    job = wait_job(client, jid)
    assert job["status"] == "cancelled"
    hist = {h["id"]: h for h in client.get("/api/history").json()}
    assert hist[r.json()["history_id"]]["status"] == "cancelled"


def test_empty_input_folder(client):
    r = client.get("/api/recordings").json()
    assert r["items"] == []
    job = client.post("/api/recordings/process").json()
    done = wait_job(client, job["id"])
    assert done["status"] == "done" and done["result"]["processed"] == 0
    assert "nothing to do" in done["result"]["message"]
    t = client.get("/api/training/status?gender=male").json()
    assert t["can_start"] is False and t["dataset"]["files_found"] == 0
    assert any("No recordings" in e for e in t["reasons"])
    assert client.post("/api/training/start", json={"gender": "male"}).status_code == 409
    # the app still generates speech normally
    r = client.post("/api/tts", json={"text": TE, "voice_id": "male-01", "language": "te", "formats": ["mp3"]})
    assert wait_job(client, r.json()["job_id"])["status"] == "done"


def test_models_endpoint(client):
    ms = {m["id"]: m for m in client.get("/api/models").json()}
    assert ms["te_IN-google-medium"]["installed"]
    assert ms["omnivoice"]["commercial"] is False
    assert ms["indic-parler-tts"]["requires_login"] is True


def test_settings_roundtrip(client):
    s = client.get("/api/settings").json()
    s["speed"] = 1.2
    assert client.put("/api/settings", json=s).json()["speed"] == 1.2
    assert client.get("/api/settings").json()["speed"] == 1.2


def test_web_mode_limits(models_present, monkeypatch):
    from fastapi.testclient import TestClient

    from voicegen.api import app as app_mod
    from voicegen.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "web_mode", True)
    monkeypatch.setattr(s, "rate_limit_per_minute", 3)
    app_mod.limiter.hits.clear()
    with TestClient(app_mod.create_app()) as c:
        r = c.post("/api/tts", json={"text": "a" * 2001, "voice_id": "male-01", "language": "en"})
        assert r.status_code == 400 and "limit is 2,000" in r.json()["detail"]
        codes = [
            c.post(
                "/api/tts", json={"text": "Hi there.", "voice_id": "male-01", "language": "en", "formats": ["mp3"]}
            ).status_code
            for _ in range(3)
        ]
        assert (
            429 in codes
            and "Retry-After"
            in c.post("/api/tts", json={"text": "Hi.", "voice_id": "male-01", "language": "en"}).headers
        )
        assert c.post("/api/training/start", json={"gender": "male"}).status_code == 403
        assert (
            c.post(
                "/api/recordings/upload", data={"gender": "male"}, files={"file": ("a.wav", b"RIFF", "audio/wav")}
            ).status_code
            == 403
        )
    app_mod.limiter.hits.clear()


def test_foreign_host_header_is_refused(client):
    """DNS-rebinding protection: local mode only answers requests addressed to this computer."""
    r = client.get("/api/health", headers={"host": "evil.example:8790"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "HOST_NOT_ALLOWED"
    for ok in ("127.0.0.1:8790", "localhost:8790", "[::1]:8790"):
        assert client.get("/api/health", headers={"host": ok}).status_code == 200

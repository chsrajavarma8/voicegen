"""Central error log, redaction of secrets/personal data, diagnostic checks."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from voicegen import diagnostics, errorlog
from voicegen.db import get_db
from voicegen.privacy import REDACTED, RedactingFormatter, redact, redact_obj

# ------------------------------------------------------------------ redaction
# Fake credentials, assembled at runtime so secret scanners never see a token-shaped literal in the repository.
_FAKE_HF = "hf" + "_" + "abcdefghijklmnopqrstuvwxyz123"
_FAKE_GH = "gh" + "p_" + "1234567890abcdefghijABCDEFGHIJ"
_FAKE_AWS = "AK" + "IA" + "ABCDEFGHIJKLMNOP"


@pytest.mark.parametrize(
    "text, secret",
    [
        ("password=hunter2", "hunter2"),
        ("VOICEGEN_HF_TOKEN=" + _FAKE_HF, _FAKE_HF),
        ('{"api_key": "k-123456"}', "k-123456"),
        ("Authorization: Bearer abcdefghijklmnop", "abcdefghijklmnop"),
        ("https://alice:s3cret@example.com/x", "s3cret"),
        (f"token {_FAKE_GH} used", _FAKE_GH),
        ("key sk-proj-abcdefghijklmnopqrstuv", "sk-proj-abcdefghijklmnopqrstuv"),
        ("CSC_KEY_PASSWORD: 'pfxpass'", "pfxpass"),
        (f"aws {_FAKE_AWS}", _FAKE_AWS),
    ],
)
def test_redact_removes_secrets(text, secret):
    out = redact(text)
    assert secret not in out
    assert REDACTED in out


@pytest.mark.parametrize("text", ["tokenizer: bert-base", "author: Raja", "Reason: token expired", "speed=1.5"])
def test_redact_keeps_ordinary_text(text):
    assert redact(text) == text


def test_redact_home_folder():
    home = str(Path.home())
    assert home not in redact(f"failed to open {home}{'/'}file.wav")
    assert redact(f"{home}/x").startswith("~")


def test_redact_obj_by_key():
    out = redact_obj({"hf_token": "abc", "nested": [{"password": "p"}], "name": "ok", "token": None})
    assert out == {"hf_token": REDACTED, "nested": [{"password": REDACTED}], "name": "ok", "token": None}


def test_log_formatter_redacts():
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "login with password=%s", ("hunter2",), None)
    assert "hunter2" not in RedactingFormatter("%(message)s").format(rec)


# ------------------------------------------------------------------ error log
def _info(**kw):
    base = {
        "code": "TEST_ERROR",
        "title": "Test",
        "description": "Something failed",
        "category": "storage",
        "reason": "cause",
        "solution": "fix",
        "technical": "detail",
    }
    return {**base, **kw}


def test_record_stores_all_fields_and_redacts():
    row = errorlog.record(_info(technical=f"token=XYZ987 in {Path.home()}"), source="engine", context="unit")
    assert row and row["code"] == "TEST_ERROR" and row["category"] == "storage" and row["category_label"] == "Storage"
    assert row["reason"] == "cause" and row["solution"] == "fix" and row["context"] == "unit"
    assert row["app_version"] == "1.0.0" and row["platform"] and row["created_at"]
    assert "XYZ987" not in row["technical"] and str(Path.home()) not in row["technical"]


def test_record_deduplicates_repeats():
    a = errorlog.record(_info(code="DUP_ONE", description="same"), context="dup")
    b = errorlog.record(_info(code="DUP_ONE", description="same"), context="dup")
    assert a["id"] == b["id"] and b["count"] == 2


def test_unknown_category_and_source_are_normalised():
    row = errorlog.record(_info(code="ODD", category="nonsense"), source="hacker")
    assert row["category"] == "internal" and row["source"] == "engine"


def test_filters_and_limit():
    db = get_db()
    errorlog.record(_info(code="FILTER_ME", title="Unique filter title", category="network"))
    assert any(r["code"] == "FILTER_ME" for r in db.list_errors(category="network"))
    assert all(r["category"] == "network" for r in db.list_errors(category="network"))
    assert [r["code"] for r in db.list_errors(q="Unique filter")] == ["FILTER_ME"]
    assert db.list_errors(q="100%_nothing") == []


def test_log_is_capped(monkeypatch):
    db = get_db()
    monkeypatch.setattr(type(db), "ERROR_LIMIT", 5)
    for i in range(8):
        errorlog.record(_info(code=f"CAP_{i}", description=f"cap {i}"))
    assert len(db.list_errors(limit=100)) <= 5


def test_ingest_shell_errors(tmp_path):
    f = tmp_path / "shell-errors.jsonl"
    f.write_text(
        json.dumps(
            {
                "code": "ENGINE_TIMEOUT",
                "title": "The speech engine did not start",
                "category": "engine",
                "description": "No answer",
                "technical": "secret=abc",
                "context": "engine start-up",
            }
        )
        + "\nnot json\n",
        encoding="utf-8",
    )
    assert errorlog.ingest_shell_errors(tmp_path) == 1
    assert not f.exists()
    row = next(r for r in get_db().list_errors(source="desktop") if r["code"] == "ENGINE_TIMEOUT")
    assert "abc" not in row["technical"] and row["context"] == "engine start-up"


# ------------------------------------------------------------------ API
def test_api_errors_recorded_and_managed(client):
    r = client.post("/api/tts", json={"text": "hello", "voice_id": "does-not-exist", "language": "en"})
    assert r.status_code == 404
    rows = client.get("/api/errors", params={"q": "does-not-exist"}).json()
    assert rows and rows[0]["code"] == "VOICE_NOT_FOUND" and rows[0]["context"] == "POST /api/tts"
    assert rows[0]["solution"] and rows[0]["source_label"] == "Speech engine"

    created = client.post("/api/errors", json={"title": "UI exploded", "technical": "password=pw1", "context": "Home"})
    assert created.status_code == 201 and "pw1" not in created.json()["technical"]
    assert client.post("/api/errors", json={"title": "x", "code": "lower-case"}).status_code == 422

    summary = client.get("/api/errors/summary").json()
    assert summary["total"] >= 2 and "voice" in summary["by_category"] and "storage" in summary["categories"]

    eid = created.json()["id"]
    assert client.delete(f"/api/errors/{eid}").status_code == 200
    assert client.delete(f"/api/errors/{eid}").status_code == 404
    assert client.delete("/api/errors").json()["deleted"] >= 1
    assert client.get("/api/errors").json() == []


def test_unknown_static_paths_are_not_logged(client):
    client.delete("/api/errors")
    client.get("/favicon-does-not-exist.png")
    assert client.get("/api/errors").json() == []


def test_failed_background_job_is_logged(client):
    client.delete("/api/errors")
    from voicegen import errors
    from voicegen.inference.jobs import get_jobs

    def boom(job):
        raise errors.storage_failed("a test file", PermissionError("denied"))

    job = get_jobs().submit("test", boom)
    from tests.conftest import wait_job

    assert wait_job(client, job.id)["status"] == "failed"
    rows = client.get("/api/errors").json()
    assert rows and rows[0]["context"] == "background task: test"


def test_config_reports_platform(client):
    assert client.get("/api/config").json()["platform"] in ("windows", "linux", "macos", "other")


# ------------------------------------------------------------------ diagnostics
def test_all_checks_pass_on_a_working_install(client):
    r = client.post("/api/diagnostics/run")
    assert r.status_code == 200
    checks = {c["id"]: c for c in r.json()["checks"]}
    assert set(checks) == {"system", "dependencies", "permissions", "configuration", "models", "resources", "engine"}
    for c in checks.values():
        assert c["status"] in ("ok", "warn"), c
        assert c["summary"] and c["name"] and c["category"]
    assert checks["engine"]["status"] == "ok"
    assert list(checks)[-1] == "engine"


def test_damaged_settings_file_fails_configuration_check(settings):
    p = settings.data_dir / "user_settings.json"
    old = p.read_text(encoding="utf-8") if p.exists() else None
    try:
        p.write_text("{not json", encoding="utf-8")
        c = diagnostics.check_configuration()
        assert c.status == "fail" and c.solution
        recorded = diagnostics.run_checks(["configuration"])
        assert recorded[0]["status"] == "fail"
        assert any(r["code"] == "CHECK_CONFIGURATION_FAILED" for r in get_db().list_errors(source="diagnostics"))
    finally:
        if old is None:
            p.unlink(missing_ok=True)
        else:
            p.write_text(old, encoding="utf-8")


def test_damaged_model_is_detected(settings, monkeypatch, tmp_path):
    from voicegen.models import catalog

    v = catalog.voices()[0]
    bad = tmp_path / catalog.model_filename(v["key"])
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"truncated")
    monkeypatch.setattr(type(settings), "model_dirs", property(lambda self: [tmp_path]))
    c = diagnostics.check_models()
    assert c.status == "fail" and any(v["key"] in d for d in c.details)


def test_unwritable_folder_fails_permission_check(monkeypatch):
    real = Path.write_bytes

    def deny(self, data):
        if self.name.startswith(".vg-write-test"):
            raise PermissionError(13, "Permission denied")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", deny)
    c = diagnostics.check_permissions()
    assert c.status == "fail" and "NOT writable" in c.details[0]


def test_broken_check_is_reported_not_raised(monkeypatch):
    @diagnostics._timed
    def check_boom():
        raise RuntimeError("kaput")

    c = check_boom()
    assert c.status == "fail" and "kaput" in c.details[0]

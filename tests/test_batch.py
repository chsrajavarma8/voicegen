"""Batch conversion: a zip of text scripts in, one zip of audio files out."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import pytest
from conftest import wait_job

from voicegen import batch
from voicegen.errors import AppError

TE = "నమస్కారం. ఇది ఒక పరీక్ష."


def make_zip(path: Path, files: dict[str, bytes | str], **kw) -> Path:
    with zipfile.ZipFile(path, "w", compression=kw.get("compression", zipfile.ZIP_DEFLATED)) as zf:
        for name, data in files.items():
            zf.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)
    return path


def zip_bytes(files: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)
    return buf.getvalue()


# ------------------------------------------------------------------ reading the zip
def test_inspect_reads_scripts_in_natural_order(tmp_path):
    z = make_zip(
        tmp_path / "s.zip",
        {
            "book/chapter10.txt": "Ten.",
            "book/chapter2.txt": "Two.",
            "book/chapter1.md": "One.",
            "notes.TXT": "\ufeffWith a byte order mark.\r\nSecond line.",
            "cover.png": b"\x89PNG",
            "__MACOSX/book/._chapter1.md": "junk",
            ".hidden.txt": "hidden",
            "run.bat": "del *",
        },
    )
    ins = batch.inspect(z, 20000)
    assert [s.path for s in ins.scripts] == ["book/chapter1.md", "book/chapter2.txt", "book/chapter10.txt", "notes.TXT"]
    assert [s.output for s in ins.scripts][:3] == ["book/chapter1", "book/chapter2", "book/chapter10"]
    notes = ins.scripts[3]
    assert notes.text == "With a byte order mark.\nSecond line." and notes.chars == len(notes.text)
    assert sorted(ins.ignored) == ["cover.png", "run.bat"]  # never read, never run
    assert all(not s.problem for s in ins.scripts)


def test_inspect_reports_problems_per_file(tmp_path):
    z = make_zip(
        tmp_path / "p.zip",
        {
            "empty.txt": "   \n",
            "latin1.txt": "caf\xe9".encode("latin-1"),
            "long.txt": "a" * 101,
            "utf16.txt": "తెలుగు".encode("utf-16"),
            "ok.txt": TE,
        },
    )
    ins = batch.inspect(z, 100)
    by = {s.path: s for s in ins.scripts}
    assert "empty" in by["empty.txt"].problem
    assert "UTF-8" in by["latin1.txt"].problem
    assert "limit per script is 100" in by["long.txt"].problem
    assert by["utf16.txt"].text == "తెలుగు" and not by["utf16.txt"].problem
    assert [s.path for s in ins.ready] == ["ok.txt", "utf16.txt"]


def test_output_names_are_safe_and_unique(tmp_path):
    z = make_zip(
        tmp_path / "n.zip",
        {
            "../../evil.txt": "x",
            "/abs/path.txt": "x",
            "C:/win/drive.txt": "x",
            'a<b>:"c|d?.txt': "x",
            "dup/Same.txt": "x",
            "dup/same.md": "x",
            "con.txt": "x",
            "తెలుగు కథ.txt": "x",
        },
    )
    outs = [s.output for s in batch.inspect(z, 100).scripts]
    for o in outs:
        assert ".." not in o.split("/") and not o.startswith("/") and ":" not in o
        assert not any(ch in o for ch in '<>"|?*\\')
    assert "evil" in outs and "abs/path" in outs and "win/drive" in outs
    assert "_con" in outs and "తెలుగు కథ" in outs
    assert {"dup/same", "dup/Same (2)"} <= set(outs)


def test_bad_zips_are_refused(tmp_path):
    (tmp_path / "bad.zip").write_bytes(b"not a zip")
    with pytest.raises(AppError) as e:
        batch.inspect(tmp_path / "bad.zip", 100)
    assert e.value.info.code == "BATCH_ZIP_INVALID"
    with pytest.raises(AppError, match="no text scripts"):
        batch.inspect(make_zip(tmp_path / "none.zip", {"a.png": b"x"}), 100)


def test_zip_bomb_and_limits(tmp_path, monkeypatch):
    # highly compressible entry larger than the per-script limit: refused without reading it all
    bomb = make_zip(tmp_path / "bomb.zip", {"bomb.txt": b"a" * (batch.MAX_SCRIPT_BYTES + 10)})
    ins = batch.inspect(bomb, 10**9)
    assert "too large" in ins.scripts[0].problem
    monkeypatch.setattr(batch, "MAX_SCRIPTS", 3)
    many = make_zip(tmp_path / "many.zip", {f"{i}.txt": "x" for i in range(5)})
    with pytest.raises(AppError, match="more than 3 text scripts"):
        batch.inspect(many, 100)


def test_build_output_zip(tmp_path):
    a = tmp_path / "a.mp3"
    a.write_bytes(b"ID3audio")
    dest = tmp_path / "out.zip"
    n = batch.build_output_zip(
        dest,
        [
            {"path": "ch/1.txt", "output": "ch/1", "status": "done", "duration_s": 1.5, "paths": {"mp3": a}},
            {"path": "bad.txt", "output": "bad", "status": "skipped", "problem": "The file is empty."},
        ],
    )
    assert n == 1 and not dest.with_suffix(".part").exists()
    with zipfile.ZipFile(dest) as zf:
        assert sorted(zf.namelist()) == ["VoiceGen-batch-report.csv", "ch/1.mp3"]
        rows = list(csv.reader(io.StringIO(zf.read("VoiceGen-batch-report.csv").decode("utf-8-sig"))))
    assert rows[1][:3] == ["ch/1.txt", "done", "ch/1.mp3"] and rows[2][4] == "The file is empty."


# ------------------------------------------------------------------ API
def test_batch_end_to_end(client, settings):
    data = zip_bytes({"scripts/one.txt": TE, "scripts/two.txt": "ఇది రెండవది.", "scripts/empty.txt": "", "x.exe": b"MZ"})
    r = client.post("/api/batch", files={"file": ("my scripts.zip", data, "application/zip")})
    assert r.status_code == 201, r.text
    up = r.json()
    assert up["ready"] == 2 and up["ignored"] == ["x.exe"] and up["file_name"] == "my scripts.zip"
    assert [s["path"] for s in up["scripts"]] == ["scripts/empty.txt", "scripts/one.txt", "scripts/two.txt"]
    assert "text" not in up["scripts"][0]

    r = client.post(
        f"/api/batch/{up['batch_id']}/start", json={"voice_id": "female-01", "language": "te", "formats": ["mp3"]}
    )
    assert r.status_code == 202, r.text
    assert r.json()["scripts"] == 2
    job = wait_job(client, r.json()["job_id"], timeout=300)
    assert job["status"] == "done", job
    res = job["result"]
    assert res["summary"] == {"done": 2, "failed": 0, "skipped": 1, "cancelled": 0}
    assert all("paths" not in it for it in res["items"])
    assert str(settings.output_dir) not in str(res)

    z = client.get(res["zip"]["url"])
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        names = sorted(zf.namelist())
        assert names == ["VoiceGen-batch-report.csv", "scripts/one.mp3", "scripts/two.mp3"]
        assert zf.read("scripts/one.mp3")[:2] in (b"ID", b"\xff\xfb", b"\xff\xf3", b"\xff\xfa")
    assert (settings.output_dir / res["zip"]["name"]).is_file()

    hist = client.get("/api/history?q=" + "రెండవది").json()
    assert hist and hist[0]["status"] == "done"
    # the uploaded zip is removed after the conversion
    assert client.post(f"/api/batch/{up['batch_id']}/start", json={"voice_id": "female-01"}).status_code == 404


def test_batch_failures_are_isolated_and_logged(client):
    data = zip_bytes({"good.txt": TE, "tamil.txt": "வணக்கம்"})  # Tamil script cannot be read by a Telugu voice
    up = client.post("/api/batch", files={"file": ("s.zip", data)}).json()
    r = client.post(f"/api/batch/{up['batch_id']}/start", json={"voice_id": "female-01", "language": "te"})
    job = wait_job(client, r.json()["job_id"], timeout=300)
    assert job["status"] == "done"
    items = {it["path"]: it for it in job["result"]["items"]}
    assert items["good.txt"]["status"] == "done" and items["tamil.txt"]["status"] == "failed"
    assert items["tamil.txt"]["problem"]
    errs = client.get("/api/errors?source=engine").json()
    assert any("tamil.txt" in (e.get("context") or "") for e in errs)


def test_batch_rejects_bad_input(client):
    assert client.post("/api/batch", files={"file": ("s.rar", b"x")}).json()["error"]["code"] == "BATCH_ZIP_INVALID"
    assert (
        client.post("/api/batch", files={"file": ("s.zip", b"garbage")}).json()["error"]["code"] == "BATCH_ZIP_INVALID"
    )
    up = client.post("/api/batch", files={"file": ("s.zip", zip_bytes({"a.txt": TE}))}).json()
    bid = up["batch_id"]
    assert client.post(f"/api/batch/{bid}/start", json={"voice_id": "ghost"}).status_code == 404
    assert client.post(f"/api/batch/{bid}/start", json={"voice_id": "female-01", "speed": 9}).status_code == 400
    assert client.post(f"/api/batch/{bid}/start", json={"voice_id": "female-01", "formats": []}).status_code == 422
    assert client.post("/api/batch/../start", json={"voice_id": "female-01"}).status_code in (404, 405)
    assert (
        client.post("/api/batch/" + "0" * 32 + "/start", json={"voice_id": "female-01"}).json()["error"]["code"]
        == "BATCH_EXPIRED"
    )
    assert client.get("/api/batch-files/..%2Fsecret.zip").status_code in (400, 404)
    assert client.get("/api/batch-files/other.zip").status_code == 400
    assert client.delete(f"/api/batch/{bid}").status_code == 200

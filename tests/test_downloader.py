"""Resumable, checksum-verified downloads against a local HTTP server that supports Range."""

import hashlib
import http.server
import threading

import pytest

from voicegen.models.downloader import ChecksumError, download, file_digest

PAYLOAD = bytes(range(256)) * 4000  # ~1 MB


class Handler(http.server.BaseHTTPRequestHandler):
    fail_after: int | None = None  # drop the connection after N bytes on the first request
    calls = 0

    def do_GET(self):  # noqa: N802
        Handler.calls += 1
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(PAYLOAD) - 1}/{len(PAYLOAD)}")
        else:
            self.send_response(200)
        body = PAYLOAD[start:]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if Handler.fail_after is not None and Handler.calls == 1:
            self.wfile.write(body[: Handler.fail_after])
            self.wfile.flush()
            self.connection.close()
            return
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    Handler.calls = 0
    yield f"http://127.0.0.1:{srv.server_address[1]}/file"
    srv.shutdown()


def test_resume_after_interruption(server, tmp_path):
    Handler.fail_after = 300_000
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    dest = tmp_path / "model.bin"
    download(server, dest, len(PAYLOAD), digest, retries=3)
    assert dest.read_bytes() == PAYLOAD
    assert Handler.calls >= 2, "second request should resume with Range"
    Handler.fail_after = None


def test_checksum_mismatch_rejected(server, tmp_path):
    Handler.fail_after = None
    dest = tmp_path / "bad.bin"
    with pytest.raises(ChecksumError):
        download(server, dest, len(PAYLOAD), "0" * 64)
    assert not dest.exists() and not (tmp_path / "bad.bin.part").exists()


def test_already_valid_file_not_redownloaded(server, tmp_path):
    Handler.fail_after = None
    dest = tmp_path / "ok.bin"
    dest.write_bytes(PAYLOAD)
    download(server, dest, len(PAYLOAD), hashlib.sha256(PAYLOAD).hexdigest())
    assert Handler.calls == 0


def test_git_sha1(tmp_path):
    p = tmp_path / "f.txt"
    p.write_bytes(b"hello\n")
    assert file_digest(p, "gitsha1") == "ce013625030ba8dba906f756967f9e9ca394464a"  # `git hash-object`

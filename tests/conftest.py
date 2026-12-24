"""Test setup: isolate data/, outputs/ and input/ in a temp folder; use the real downloaded models."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="voicegen-test-"))
os.environ["VOICEGEN_DATA_DIR"] = str(_TMP / "data")
os.environ["VOICEGEN_OUTPUT_DIR"] = str(_TMP / "outputs")
os.environ["VOICEGEN_INPUT_DIR"] = str(_TMP / "input")
os.environ["VOICEGEN_MODELS_DIR"] = str(ROOT / "models")
os.environ["VOICEGEN_OPEN_BROWSER"] = "false"
os.environ["VOICEGEN_WEB_MODE"] = "false"

# copy the measured voice-similarity table so the API can serve it
_real_sim = ROOT / "data" / "voice_similarity.json"
(_TMP / "data").mkdir(parents=True, exist_ok=True)
if _real_sim.exists():
    shutil.copy(_real_sim, _TMP / "data" / "voice_similarity.json")

from voicegen.config import get_settings  # noqa: E402

get_settings()  # creates the temp dirs (input/male, input/female empty)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def settings():
    return get_settings()


@pytest.fixture(scope="session")
def models_present():
    p = ROOT / "models" / "piper" / "te_IN-venkatesh-medium.onnx"
    if not p.exists():
        pytest.skip("Models not downloaded; run python setup.py")
    return True


@pytest.fixture(scope="session")
def client(models_present):
    from fastapi.testclient import TestClient

    from voicegen.api.app import create_app

    with TestClient(create_app()) as c:
        yield c


def wait_job(client, job_id: str, timeout: float = 120.0) -> dict:
    import time

    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.1)
    raise TimeoutError(job_id)

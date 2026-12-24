"""Start the app for browser tests with isolated data/, outputs/ and input/ folders.

Default: runs main.py from the source checkout.
With VOICEGEN_E2E_ENGINE=<path to voicegen-engine.exe>: runs the frozen engine exactly as the installed
desktop app does (empty writable data folder, read-only bundled models from desktop/staging/models).
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="voicegen-e2e-"))
for sub in ("data", "outputs", "input/male", "input/female"):
    (tmp / sub).mkdir(parents=True, exist_ok=True)

engine = os.environ.get("VOICEGEN_E2E_ENGINE")
args = sys.argv[1:]
try:
    if engine:
        port = args[args.index("--port") + 1]
        env = {
            **os.environ,
            "VOICEGEN_DATA_DIR": str(tmp / "data"),
            "VOICEGEN_DESKTOP": "true",
            "VOICEGEN_BUNDLED_MODELS_DIR": str(ROOT / "desktop" / "staging" / "models"),
            "VOICEGEN_WEB_MODE": "false",
        }
        for k in ("VOICEGEN_OUTPUT_DIR", "VOICEGEN_INPUT_DIR", "VOICEGEN_MODELS_DIR"):
            env.pop(k, None)
        code = subprocess.call([engine, "--port", port, "--parent-pid", str(os.getpid())], env=env)
    else:
        sim = ROOT / "data" / "voice_similarity.json"
        if sim.exists():
            shutil.copy(sim, tmp / "data" / sim.name)
        env = {
            **os.environ,
            "VOICEGEN_DATA_DIR": str(tmp / "data"),
            "VOICEGEN_OUTPUT_DIR": str(tmp / "outputs"),
            "VOICEGEN_INPUT_DIR": str(tmp / "input"),
            "VOICEGEN_WEB_MODE": "false",
        }
        code = subprocess.call([sys.executable, str(ROOT / "main.py"), "--no-browser", *args], env=env)
    sys.exit(code)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

"""Start VoiceGen: API + web interface, then open the browser.

python main.py                 local mode (http://127.0.0.1:8790)
python main.py --web           web mode: rate limits, text limits, no uploads/training
python main.py --port 9000 --no-browser
"""

from __future__ import annotations

import argparse
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")


def in_venv() -> bool:
    return Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def main() -> int:
    if not in_venv():
        if not VENV_PY.exists():
            print("The environment is not installed yet. Run:  python setup.py")
            return 1
        # re-launch inside the project's virtual environment
        return subprocess.call([str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]])

    ap = argparse.ArgumentParser(description="Start VoiceGen")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--web", action="store_true", help="web mode with rate and length limits")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    if args.web:
        os.environ["VOICEGEN_WEB_MODE"] = "true"

    sys.path.insert(0, str(ROOT))
    from voicegen.config import get_settings
    from voicegen.logging_setup import setup_logging

    setup_logging()
    s = get_settings()
    host = args.host or s.host
    port = args.port or s.port
    if not port_free(host, port):
        for p in range(port + 1, port + 50):
            if port_free(host, p):
                print(f"Port {port} is in use by another program; using {p} instead.", flush=True)
                port = p
                break
        else:
            print(f"No free port found near {port}. Use --port.")
            return 1

    missing = [
        p
        for p in ("models/piper/te_IN-venkatesh-medium.onnx", "models/piper/en_US-libritts_r-medium.onnx")
        if not (ROOT / p).exists()
    ]
    if missing:
        print("Models are missing. Run:  python setup.py")
        return 1

    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}"  # noqa: S104 - a comparison, not a bind
    print(f"\nVoiceGen is starting at {url}  (Ctrl+C to stop)\n", flush=True)
    if s.open_browser and not args.no_browser:

        def open_later():
            import urllib.request

            for _ in range(60):
                try:
                    urllib.request.urlopen(f"{url}/api/health", timeout=1)  # noqa: S310 - fixed http:// URL
                    webbrowser.open(url)
                    return
                except OSError:
                    time.sleep(0.5)

        threading.Thread(target=open_later, daemon=True).start()

    import uvicorn

    uvicorn.run("voicegen.api.app:app", host=host, port=port, log_level="info", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

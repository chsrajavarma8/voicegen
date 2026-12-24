"""Entry point of the frozen VoiceGen backend (voicegen-engine.exe) started by the Electron shell.

The shell passes --port and --parent-pid. The engine listens on 127.0.0.1 only and exits by itself if the
shell process disappears (crash, Task Manager), so no orphaned engine keeps running in the background.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading


def _watch_parent(pid: int) -> None:
    """Exit as soon as the given process ends (Windows: wait on its handle; elsewhere: poll)."""
    if sys.platform == "win32":
        import ctypes

        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            os._exit(0)
        ctypes.windll.kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)
        os._exit(0)
    else:
        import time

        while True:
            try:
                os.kill(pid, 0)
            except OSError:
                os._exit(0)
            time.sleep(2)


def main() -> int:
    ap = argparse.ArgumentParser(prog="voicegen-engine")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--parent-pid", type=int, default=0)
    args = ap.parse_args()

    os.environ.setdefault("VOICEGEN_DESKTOP", "true")
    os.environ["VOICEGEN_HOST"] = "127.0.0.1"
    if args.parent_pid:
        threading.Thread(target=_watch_parent, args=(args.parent_pid,), daemon=True).start()

    from voicegen.logging_setup import setup_logging

    setup_logging()
    import uvicorn

    from voicegen.api.app import app

    print(f"VOICEGEN_READY_PORT={args.port}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

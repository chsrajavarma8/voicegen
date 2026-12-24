"""Logging: console + rotating file in data/logs, with secrets and personal paths redacted."""

from __future__ import annotations

import logging
import logging.handlers

from .config import get_settings
from .privacy import RedactingFormatter

_CONFIGURED = False


def setup_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    s = get_settings()
    # every line passes through the redactor: no passwords, tokens, keys or home-folder paths in any log
    fmt = RedactingFormatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(s.log_level.upper())
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)
    # third-party loggers that would otherwise log every request or download
    for noisy in ("httpx", "httpx2", "urllib3", "numba", "matplotlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    fh = logging.handlers.RotatingFileHandler(
        s.logs_dir / "studio.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    root.addHandler(fh)
    _CONFIGURED = True


def read_log_tail(lines: int = 200) -> list[str]:
    """Last lines of the log file (for Errors → System information). The log never contains the user's text."""
    path = get_settings().logs_dir / "studio.log"
    if not path.exists():
        return []
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 256 * 1024))
        data = f.read().decode("utf-8", "replace")
    return data.splitlines()[-lines:]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"voicegen.{name}")

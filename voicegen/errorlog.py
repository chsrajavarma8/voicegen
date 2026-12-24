"""The central error log shown in the Errors section.

Every error the user can see is recorded here with a timestamp, category, explanation, likely cause, solution
and diagnostic details: errors returned by the API, failed background jobs (generation, downloads), failed
diagnostic checks, errors reported by the interface and errors of the desktop shell (startup failures and engine
crashes, which the shell writes to ``logs/shell-errors.jsonl`` because the engine may not be running then).

Everything stored is passed through :mod:`voicegen.privacy` first, and the user's text is never part of an
error, so the log is safe to copy into a bug report.
"""

from __future__ import annotations

import json
import platform
import uuid

from . import __version__
from .db import get_db, now
from .errors import CATEGORIES
from .logging_setup import get_logger
from .privacy import redact

log = get_logger("errorlog")
SOURCES = {"engine": "Speech engine", "interface": "Interface", "desktop": "Desktop app", "diagnostics": "Diagnostics"}
_FIELDS_MAX = {
    "title": 200,
    "description": 2000,
    "reason": 2000,
    "solution": 2000,
    "technical": 8000,
    "context": 300,
    "code": 80,
}


def _platform() -> str:
    return f"{platform.system()} {platform.release()} {platform.machine()}"


def record(info: dict, source: str = "engine", context: str = "") -> dict | None:
    """Store one error (an ``ErrorInfo.to_dict()``-shaped dict). Never raises."""
    try:
        category = info.get("category") or "internal"
        row = {
            "id": uuid.uuid4().hex[:12],
            "created_at": info.get("created_at") or now(),
            "source": source if source in SOURCES else "engine",
            "code": str(info.get("code") or "UNKNOWN"),
            "category": category if category in CATEGORIES else "internal",
            "title": str(info.get("title") or "Error"),
            "description": str(info.get("description") or info.get("title") or ""),
            "reason": str(info.get("reason") or ""),
            "solution": str(info.get("solution") or ""),
            "technical": str(info.get("technical") or ""),
            "context": str(context or info.get("context") or ""),
            "app_version": str(info.get("version") or __version__),
            "platform": _platform(),
        }
        for k, n in _FIELDS_MAX.items():
            row[k] = redact(row[k])[:n]
        return decorate(get_db().add_error(row))
    except Exception:  # noqa: BLE001 - the error log must never cause another error
        log.exception("Could not record an error")
        return None


def decorate(row: dict) -> dict:
    row["category_label"] = CATEGORIES.get(row["category"], row["category"].title())
    row["source_label"] = SOURCES.get(row["source"], row["source"].title())
    return row


def ingest_shell_errors(logs_dir) -> int:
    """Import errors the desktop shell wrote while the engine was not running, then remove the file."""
    path = logs_dir / "shell-errors.jsonl"
    if not path.exists():
        return 0
    n = 0
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        path.unlink(missing_ok=True)
    except OSError:
        return 0
    for line in lines[-200:]:
        try:
            info = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(info, dict) and record(info, source="desktop", context=info.get("context", "")):
            n += 1
    return n

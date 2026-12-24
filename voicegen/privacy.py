"""Redaction of secrets and personal data before anything is logged, stored in the error log or shown.

Two kinds of data are removed:

* **Secrets**: passwords, tokens, API keys, cookies, Bearer/Basic credentials, credentials inside URLs and
  well-known token formats (Hugging Face, GitHub, OpenAI-style, AWS, Slack, JWT).
* **Personal paths**: the user's home folder becomes ``~`` and the account name becomes ``<user>``, so a
  copied error report does not reveal who the user is.

The functions are pure and cheap; every log record and every error-log entry passes through ``redact``.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

REDACTED = "<redacted>"

# key=value, key: value, "key": "value" where the key names a secret
# A key is secret when it ENDS with one of these words (VOICEGEN_HF_TOKEN, db_password), so "tokenizer" or
# "author" are not touched.
_KEY_WORDS = (
    r"(?:pass(?:word|wd|phrase)?|pwd|secret|token|authorization|auth[_-]?token|api[_-]?key|apikey|"
    r"access[_-]?key|private[_-]?key|session[_-]?id|cookie|credentials?)s?"
)
_KV = re.compile(rf"""(?ix)
    (?P<key>\b["']?[\w.-]*?{_KEY_WORDS}["']?)(?![\w])   # the key, possibly quoted, e.g. VOICEGEN_HF_TOKEN
    (?P<sep>\s*[:=]\s*)
    (?P<val>"[^"]*"|'[^']*'|[^\s,;&}}\])]+)               # the value up to a separator
""")
_AUTH_HEADER = re.compile(r"(?i)\b(Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=-]{8,}")
_URL_CREDS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@")
_TOKENS = [
    re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),  # Hugging Face
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),  # GitHub
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),  # OpenAI-style keys
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),  # AWS access key id
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),  # Slack
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),  # JWT
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
]


def _user_name() -> str | None:
    for var in ("USERNAME", "USER", "LOGNAME"):
        v = os.environ.get(var)
        if v and len(v) > 2 and v.lower() not in ("root", "runner", "user"):
            return v
    return None


def redact_secrets(text: str) -> str:
    if not text:
        return text
    out = _URL_CREDS.sub(rf"\1{REDACTED}@", text)
    out = _AUTH_HEADER.sub(rf"\1 {REDACTED}", out)
    for rx in _TOKENS:
        out = rx.sub(REDACTED, out)
    return _KV.sub(lambda m: f"{m.group('key')}{m.group('sep')}{REDACTED}", out)


def redact_paths(text: str) -> str:
    if not text:
        return text
    home = str(Path.home())
    out = text
    if len(home) > 3:
        for h in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
            out = out.replace(h, "~")
    user = _user_name()
    if user:
        out = re.sub(rf"(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])", "<user>", out, flags=re.IGNORECASE)
    return out


def redact(text: str) -> str:
    """Remove secrets and personal paths. Safe to call on any string."""
    if not isinstance(text, str):
        text = str(text)
    return redact_paths(redact_secrets(text))


def redact_obj(obj):
    """Redact every string inside a JSON-like structure; keys whose name is a secret lose their value."""
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and re.fullmatch(rf"(?i)[\w.-]*?{_KEY_WORDS}", k) and v not in (None, ""):
                out[k] = REDACTED
            else:
                out[k] = redact_obj(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact_obj(x) for x in obj]
    return obj


class RedactingFormatter(logging.Formatter):
    """A log formatter whose output never contains secrets or the user's home folder."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))

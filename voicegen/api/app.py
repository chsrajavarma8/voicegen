"""FastAPI application: REST API + the built React frontend."""

from __future__ import annotations

import json
import platform
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__, errorlog, errors
from .. import batch as batchmod
from .. import diagnostics as diag
from ..config import FROZEN, get_settings
from ..db import get_db
from ..export import FORMATS, QUALITY
from ..hardware import detect
from ..inference.jobs import get_jobs
from ..inference.pipeline import DEFAULTS, LIMITS, TTSRequest, run_tts
from ..logging_setup import get_logger, read_log_tail, setup_logging
from ..models import catalog
from ..models.manager import get_manager
from ..privacy import redact
from ..text import LANGUAGES
from ..text.samples import SAMPLES, sample_for
from ..voices.library import get_library

log = get_logger("api")

_preview_lock = threading.Lock()
_SAFE_FILE = re.compile(r"^[A-Za-z0-9_.-]+\.(wav|mp3|flac)$")
_BATCH_ID = re.compile(r"^[0-9a-f]{32}$")
_BATCH_FILE = re.compile(r"^VoiceGen-batch-[0-9]{8}-[0-9]{6}(-[0-9]+)?\.zip$")
MEDIA = {"wav": "audio/wav", "mp3": "audio/mpeg", "flac": "audio/flac"}


# ---------------- rate limiting (web mode) ----------------
class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float = 60.0) -> None:
        now = time.time()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                raise errors.rate_limited(limit, int(window_s - (now - q[0])) + 1)
            q.append(now)


limiter = RateLimiter()


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _web_guard(request: Request, what: str) -> None:
    s = get_settings()
    if s.web_mode:
        limiter.check(f"{what}:{_client(request)}", s.rate_limit_per_minute)


def _local_only(feature: str) -> None:
    if get_settings().web_mode:
        raise errors.disabled_in_web_mode(feature)


# ---------------- schemas ----------------
class MixEntry(BaseModel):
    speaker: str = Field(..., min_length=1, max_length=40)
    weight: float = Field(..., ge=0.0, le=1.0)


class LexiconEntry(BaseModel):
    word: str = Field(..., min_length=1, max_length=60)
    say: str = Field(..., min_length=1, max_length=120)


class TTSIn(BaseModel):
    text: str = Field(..., description="Text to speak")
    voice_id: str
    language: str = "te"
    speed: float | None = None
    volume: float | None = None
    pitch: float | None = None
    timbre: float | None = None
    bass_db: float | None = None
    treble_db: float | None = None
    noise_scale: float | None = None
    noise_w: float | None = None
    pause_ms: int | None = None
    paragraph_pause_ms: int | None = None
    comma_pause_ms: int | None = None
    quality: str = "standard"
    formats: list[str] = Field(default_factory=lambda: ["mp3", "wav"])
    normalize_loudness: bool = True
    seed: int | None = Field(None, ge=0, le=2_000_000_000)
    speaker_mix: list[MixEntry] | None = Field(None, max_length=4)
    lexicon: list[LexiconEntry] | None = Field(None, max_length=500)
    number_mode: Literal["words", "digits"] | None = None
    spell_acronyms: bool | None = None


class BatchIn(BaseModel):
    voice_id: str
    language: str = "te"
    speed: float | None = None
    volume: float | None = None
    pitch: float | None = None
    pause_ms: int | None = None
    quality: str = "standard"
    formats: list[str] = Field(default_factory=lambda: ["mp3"], min_length=1)


class VoiceParams(BaseModel):
    speed: float = Field(1.0, ge=LIMITS["speed"][0], le=LIMITS["speed"][1])
    pitch: float = Field(0.0, ge=LIMITS["pitch"][0], le=LIMITS["pitch"][1])
    timbre: float = Field(0.0, ge=LIMITS["timbre"][0], le=LIMITS["timbre"][1])
    volume: float = Field(1.0, ge=LIMITS["volume"][0], le=LIMITS["volume"][1])
    bass_db: float = Field(0.0, ge=LIMITS["bass_db"][0], le=LIMITS["bass_db"][1])
    treble_db: float = Field(0.0, ge=LIMITS["treble_db"][0], le=LIMITS["treble_db"][1])
    noise_scale: float | None = Field(None, ge=LIMITS["noise_scale"][0], le=LIMITS["noise_scale"][1])
    noise_w: float | None = Field(None, ge=LIMITS["noise_w"][0], le=LIMITS["noise_w"][1])
    pause_ms: int = Field(350, ge=0, le=3000)
    paragraph_pause_ms: int = Field(800, ge=0, le=5000)
    comma_pause_ms: int = Field(0, ge=0, le=1500)
    seed: int | None = Field(None, ge=0, le=2_000_000_000)


class Pronunciation(BaseModel):
    lexicon: list[LexiconEntry] = Field(default_factory=list, max_length=500)
    number_mode: Literal["words", "digits"] = "words"
    spell_acronyms: bool = False


class CustomVoiceIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    description: str = Field("", max_length=300)
    gender: Literal["male", "female", "neutral"] = "neutral"
    base_voice_id: str = Field(..., min_length=1, max_length=120)
    language: str | None = None
    style: str = Field("neutral", max_length=30)
    speaker_mix: list[MixEntry] = Field(default_factory=list, max_length=4)
    params: VoiceParams = Field(default_factory=VoiceParams)
    pronunciation: Pronunciation = Field(default_factory=Pronunciation)
    preview_text: str = Field("", max_length=1000)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class RenameIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)


class PreviewIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    language: str
    base_voice_id: str
    speaker_mix: list[MixEntry] = Field(default_factory=list, max_length=4)
    params: VoiceParams = Field(default_factory=VoiceParams)
    pronunciation: Pronunciation = Field(default_factory=Pronunciation)


class ConsentIn(BaseModel):
    is_my_voice_or_have_permission: bool
    speaker_name: str = Field(..., min_length=1, max_length=100)
    will_not_impersonate: bool
    understands_non_commercial: bool


class ReferenceVoiceIn(BaseModel):
    recording_id: str
    name: str = Field(..., min_length=1, max_length=40)
    gender: str
    languages: list[str] = Field(default_factory=lambda: ["te", "en"])
    reference_text: str = Field(..., min_length=2, max_length=2000)
    consent: ConsentIn


class TrainingIn(BaseModel):
    gender: str
    voice_name: str = Field("my_voice", pattern=r"^[A-Za-z0-9_-]{1,40}$")
    epochs: int = Field(500, ge=1, le=20000)
    batch_size: int = Field(16, ge=1, le=64)


class UserSettingsIn(BaseModel):
    default_language: str = "te"
    default_voice_id: str = "female-01"
    default_format: Literal["mp3", "wav", "flac"] = "mp3"
    formats: list[Literal["mp3", "wav", "flac"]] = Field(default_factory=lambda: ["mp3", "wav"], min_length=1)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    volume: float = Field(1.0, ge=0.0, le=2.0)
    pitch: float = Field(0.0, ge=-8, le=8)
    pause_ms: int = Field(350, ge=0, le=3000)
    quality: str = "standard"
    theme: Literal["system", "light", "dark"] = "system"
    autoplay: bool = True
    reduce_motion: bool = False
    delete_files_with_history: bool = True
    onboarding_done: bool = False


class ChecksIn(BaseModel):
    only: list[str] = Field(default_factory=list, max_length=20)


class ClientErrorIn(BaseModel):
    """An error the interface caught (failed request, script error). Text fields are redacted on storage."""

    code: str = Field("UI_ERROR", max_length=80, pattern=r"^[A-Z0-9_]+$")
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=2000)
    category: str = Field("internal", max_length=40)
    reason: str = Field("", max_length=2000)
    solution: str = Field("", max_length=2000)
    technical: str = Field("", max_length=8000)
    context: str = Field("", max_length=300)


def now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _user_settings_path() -> Path:
    return get_settings().data_dir / "user_settings.json"


def _load_user_settings() -> dict:
    p = _user_settings_path()
    base = UserSettingsIn().model_dump()
    if p.exists():
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))
            merged = {**base, **{k: v for k, v in saved.items() if k in base}}
            return UserSettingsIn(**merged).model_dump()
        except (json.JSONDecodeError, OSError, ValueError) as e:
            log.warning("user_settings.json unreadable (%s); using defaults", e.__class__.__name__)
    return base


def _file_url(path: Path) -> str:
    return f"/api/files/{Path(path).name}"


def _redact(text: str) -> str:
    """Hide secrets and the user's name/home folder in anything shown in diagnostics or logs."""
    return redact(text)


def _cleanup_scratch(keep: int = 40, max_age_s: float = 6 * 3600) -> None:
    d = get_settings().scratch_dir
    files = sorted((p for p in d.glob("*.*") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    now = time.time()
    for i, p in enumerate(files):
        if i >= keep or now - p.stat().st_mtime > max_age_s:
            p.unlink(missing_ok=True)


def _voice_public(v: dict) -> dict:
    v = dict(v)
    v.pop("reference_audio", None)
    return v


def _base_voice_models() -> list[dict]:
    """Installed multi-speaker Piper models with their speaker lists (for blending in Voice Studio)."""
    from ..models.registry import PACKAGES

    out = []
    pitch = _speaker_pitch()
    for v in get_library().all():
        if v.get("engine") != "piper" or v["kind"] == "custom" or not v.get("installed"):
            continue
        key = v["model"]
        if any(m["key"] == key for m in out):
            continue
        entry = catalog.get(key)
        speakers = entry["speakers"] if entry else []
        if len(speakers) <= 1:
            continue
        pkg = PACKAGES.get(key)
        out.append(
            {
                "key": key,
                "name": pkg.name if pkg else key,
                "languages": v["languages"],
                "speakers": speakers,
                "pitch_hz": pitch.get(key, {}),
            }
        )
    return out


_PITCH_FILE = Path(__file__).resolve().parent.parent / "voices" / "speaker_pitch.json"


def _speaker_pitch() -> dict:
    try:
        return json.loads(_PITCH_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _languages_payload() -> list[dict]:
    lib_voices = get_library().all()
    out = []
    by_family: dict[str, list[dict]] = {}
    for v in catalog.voices():
        by_family.setdefault(v["language"]["family"], []).append(v)
    for code, lang in LANGUAGES.items():
        cv = by_family.get(code, [])
        usable = [v for v in lib_voices if code in v["languages"] and v.get("installed") and v["kind"] != "custom"]
        regions = []
        for r in lang.regions or ():
            country = next((v["language"]["country_english"] for v in cv if v["language"]["region"] == r), "")
            regions.append({"region": r, "country": country})
        out.append(
            {
                "code": code,
                "name": lang.name,
                "native": lang.native,
                "script": lang.script,
                "rules": lang.rules,
                "regions": regions,
                "catalog_voices": len(cv),
                "supported_voices": sum(v["supported"] for v in cv),
                "installed_voices": len(usable),
                "sample": sample_for(code),
            }
        )
    out.sort(key=lambda x: (x["installed_voices"] == 0, x["name"]))
    return out


def _catalog_entry(v: dict) -> dict:
    return {
        "key": v["key"],
        "name": v["name"].replace("_", " ").title(),
        "quality": v["quality"],
        "language": v["language"],
        "num_speakers": v["num_speakers"],
        "supported": v["supported"],
        "phoneme_type": v["phoneme_type"],
        "size_bytes": v["files"]["onnx"]["size"] + v["files"]["json"]["size"],
        "installed": catalog.is_installed(v["key"]),
        "bundled": catalog.is_bundled(v["key"]),
        "license": catalog.license_summary(v),
    }


# ---------------- app ----------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    get_db()
    s = get_settings()
    log.info("VoiceGen %s ready (desktop=%s, frozen=%s, web_mode=%s)", __version__, s.desktop, FROZEN, s.web_mode)
    n = errorlog.ingest_shell_errors(s.logs_dir)
    if n:
        log.info("Imported %d error(s) reported by the desktop app", n)
    _cleanup_scratch()
    yield
    get_jobs().shutdown()
    get_manager().unload_all()
    log.info("VoiceGen backend stopped")


def _error_response(e: errors.AppError) -> JSONResponse:
    headers = {"Retry-After": str(e.info.extra["retry_after"])} if "retry_after" in e.info.extra else None
    return JSONResponse(
        status_code=e.status, content={"error": e.to_dict(), "detail": e.info.description}, headers=headers
    )


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="VoiceGen API",
        version=__version__,
        lifespan=lifespan,
        description="Local text-to-speech. See docs/API.md.",
    )

    # Local mode listens on 127.0.0.1 without authentication. Reject requests whose Host header is not this
    # computer, so a web page cannot reach the API through DNS rebinding.
    loopback_only = not s.web_mode and s.host in ("127.0.0.1", "localhost", "::1")
    allowed_hosts = {"127.0.0.1", "localhost", "[::1]", "testserver"}

    @app.middleware("http")
    async def _host_guard(request: Request, call_next):
        if loopback_only:
            host = (
                (request.headers.get("host") or "").rsplit(":", 1)[0]
                if "]" not in (request.headers.get("host") or "")
                else (request.headers.get("host") or "").split("]")[0] + "]"
            )
            if host.lower() not in allowed_hosts:
                return _error_response(
                    errors.AppError(
                        "HOST_NOT_ALLOWED",
                        "Request refused",
                        "VoiceGen only accepts requests from this computer.",
                        category="permission",
                        status=403,
                        solution="Open VoiceGen at http://127.0.0.1 (the address the app shows).",
                        technical=f"Host header: {request.headers.get('host')!r}",
                    )
                )
        return await call_next(request)

    def _log_error(request: Request, e: errors.AppError) -> None:
        # Only API calls: a missing static file or a probe of an unknown URL is not an application error.
        if request.url.path.startswith("/api/") and e.info.code not in ("PREVIEW_EXPIRED",):
            errorlog.record(e.to_dict(), source="engine", context=f"{request.method} {request.url.path}")

    @app.exception_handler(errors.AppError)
    async def _app_error(request: Request, exc: errors.AppError):
        _log_error(request, exc)
        return _error_response(exc)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "TOO_LARGE"}.get(exc.status_code, "HTTP_ERROR")
        e = errors.AppError(
            code,
            "Request failed" if exc.status_code != 404 else "Not found",
            str(exc.detail),
            category="backend",
            status=exc.status_code,
            solution="Refresh the window. If this keeps happening, restart VoiceGen.",
        )
        _log_error(request, e)
        return _error_response(e)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        msgs = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            msgs.append(f"{loc}: {err.get('msg')}")
        e = errors.AppError(
            "INVALID_REQUEST",
            "Some values are not valid",
            "; ".join(msgs),
            category="input",
            status=422,
            reason="A setting is missing, too long or outside its allowed range.",
            solution="Check the highlighted values and try again.",
        )
        _log_error(request, e)
        return _error_response(e)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        e = errors.internal(exc)
        _log_error(request, e)
        return _error_response(e)

    # ----- system -----
    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__, "web_mode": s.web_mode}

    @app.get("/api/system")
    def system():
        return detect()

    @app.get("/api/config")
    def config():
        return {
            "app_name": "VoiceGen",
            "version": __version__,
            "web_mode": s.web_mode,
            "desktop": s.desktop,
            "max_text_chars": s.effective_max_chars,
            "formats": list(FORMATS),
            "quality": {k: v.description for k, v in QUALITY.items()},
            "languages": [
                {"code": x.code, "name": x.name, "native": x.native, "regions": list(x.regions)}
                for x in LANGUAGES.values()
            ],
            "defaults": DEFAULTS,
            "limits": {k: list(v) for k, v in LIMITS.items()},
            "samples": SAMPLES,
            "platform": {"Windows": "windows", "Linux": "linux", "Darwin": "macos"}.get(platform.system(), "other"),
        }

    @app.get("/api/settings")
    def get_user_settings():
        return _load_user_settings()

    @app.put("/api/settings")
    def put_user_settings(body: UserSettingsIn):
        _local_only("Changing settings")
        path = _user_settings_path()
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(body.model_dump(), indent=2), encoding="utf-8")
            tmp.replace(path)
        except OSError as e:
            raise errors.storage_failed("your settings", e) from e
        return body.model_dump()

    @app.delete("/api/settings")
    def reset_user_settings():
        _local_only("Changing settings")
        _user_settings_path().unlink(missing_ok=True)
        return _load_user_settings()

    # ----- diagnostics -----
    @app.get("/api/diagnostics")
    def diagnostics():
        mgr = get_manager()
        sysinfo = detect()
        lib = get_library().all()
        return {
            "app": {
                "name": "VoiceGen",
                "version": __version__,
                "build": "desktop" if s.desktop or FROZEN else "source",
                "frozen": FROZEN,
                "web_mode": s.web_mode,
            },
            "platform": {
                "os": f"{platform.system()} {platform.release()} ({platform.version()})",
                "machine": platform.machine(),
                "python": platform.python_version(),
            },
            "paths": {
                k: _redact(str(v))
                for k, v in {
                    "data": s.data_dir,
                    "outputs": s.output_dir,
                    "models": s.models_dir,
                    "bundled_models": s.bundled_models_dir or "(none)",
                    "logs": s.logs_dir,
                }.items()
            },
            "hardware": {
                k: sysinfo.get(k)
                for k in (
                    "cpu",
                    "cpu_cores_physical",
                    "cpu_threads",
                    "ram_total_gb",
                    "ram_available_gb",
                    "disk_free_gb",
                    "nvidia_gpus",
                    "onnxruntime",
                    "warnings",
                )
            },
            "voices": {
                "total": len(lib),
                "installed": sum(1 for v in lib if v.get("installed")),
                "custom": sum(1 for v in lib if v["kind"] == "custom"),
            },
            "models_loaded": mgr.loaded(),
            "models": [{k: m[k] for k in ("id", "installed", "bundled", "loaded")} for m in mgr.status()],
            "languages": len(LANGUAGES),
            "history_entries": get_db().count_history(),
        }

    @app.post("/api/diagnostics/run")
    def run_diagnostics(body: ChecksIn | None = None):
        _local_only("Running diagnostic checks")
        return {"checks": diag.run_checks((body.only if body else None) or None), "ran_at": now_iso()}

    # ----- error log (Errors section) -----
    @app.get("/api/errors")
    def list_errors(
        category: str | None = None,
        source: str | None = None,
        q: str | None = Query(None, max_length=200),
        limit: int = Query(200, ge=1, le=2000),
    ):
        rows = get_db().list_errors(limit=limit, category=category, source=source, q=q)
        return [errorlog.decorate(r) for r in rows]

    @app.get("/api/errors/summary")
    def errors_summary():
        counts = get_db().error_counts()
        latest = get_db().list_errors(limit=1)
        return {
            "total": sum(counts.values()),
            "by_category": counts,
            "latest_at": latest[0]["last_seen"] if latest else None,
            "categories": errors.CATEGORIES,
            "sources": errorlog.SOURCES,
        }

    @app.post("/api/errors", status_code=201)
    def report_error(body: ClientErrorIn, request: Request):
        _web_guard(request, "errors")
        row = errorlog.record(body.model_dump(), source="interface", context=body.context)
        if row is None:
            raise errors.storage_failed("the error log", OSError("database unavailable"))
        return row

    @app.delete("/api/errors/{eid}")
    def delete_error(eid: str):
        _local_only("Changing the error log")
        if not get_db().delete_error(eid):
            raise errors.not_found("This error entry")
        return {"deleted": eid}

    @app.delete("/api/errors")
    def clear_errors():
        _local_only("Changing the error log")
        return {"deleted": get_db().clear_errors()}

    @app.get("/api/logs")
    def logs(lines: int = Query(200, ge=1, le=2000)):
        return {"lines": [_redact(x) for x in read_log_tail(lines)]}

    # ----- languages & catalog (Flags) -----
    @app.get("/api/languages")
    def languages():
        return _languages_payload()

    @app.get("/api/catalog")
    def catalog_list(language: str | None = None):
        vs = [v for v in catalog.voices() if language is None or v["language"]["family"] == language]
        return [_catalog_entry(v) for v in vs]

    @app.post("/api/catalog/{key}/install", status_code=202)
    def catalog_install(key: str):
        _local_only("Downloading voices")
        v = catalog.get(key)
        if v is None:
            raise errors.not_found(f"Voice '{key}'")
        if not v["supported"]:
            raise errors.AppError(
                "VOICE_UNSUPPORTED",
                "This voice cannot run in this version",
                f"'{key}' needs the '{v['phoneme_type']}' text processor, which is not installed.",
                category="dependency",
                status=409,
                reason="Japanese, Thai and Chinese voices need extra language packages (for example a Japanese "
                "dictionary) that are missing from this installation.",
                solution="Use the installed desktop app, which includes them, or run: pip install -r requirements.txt",
            )
        if catalog.is_installed(key):
            return {"job_id": None, "installed": True}

        def work(job):
            def progress(done: int, total: int):
                job.progress = done / max(1, total)
                job.message = f"Downloading {done / 1e6:.0f} of {total / 1e6:.0f} MB"

            from ..models.downloader import ChecksumError

            try:
                catalog.install(key, progress, job.cancel_event)
            except ChecksumError as e:
                raise errors.checksum_failed(key, e) from e
            except PermissionError as e:
                raise errors.storage_failed("the downloaded voice", e) from e
            except RuntimeError as e:
                if e.__class__.__name__ == "DownloadCancelled":
                    raise
                raise errors.network_failed(f"the voice '{key}'", e) from e
            except OSError as e:
                raise errors.storage_failed("the downloaded voice", e) from e
            from ..text.languages import all_languages

            all_languages.cache_clear()
            return {"key": key, "installed": True}

        job = get_jobs().submit("download", work, pool="download")
        return {"job_id": job.id, "installed": False}

    @app.delete("/api/catalog/{key}")
    def catalog_remove(key: str):
        _local_only("Removing voices")
        v = catalog.get(key)
        if v is None:
            raise errors.not_found(f"Voice '{key}'")
        if catalog.is_bundled(key) and not (s.models_dir / catalog.model_filename(key)).exists():
            raise errors.AppError(
                "VOICE_BUNDLED",
                "Built-in voices cannot be removed",
                "This voice ships with VoiceGen and is part of the installation.",
                category="voice",
                solution="Uninstall VoiceGen to remove all of its files.",
            )
        get_manager().unload(key)
        try:
            removed = catalog.remove(key)
        except OSError as e:
            raise errors.storage_failed("the change (remove voice)", e) from e
        users = [r["name"] for r in get_library().custom_records() if get_library().get(r["id"]).get("model") == key]
        return {"removed": removed, "affected_custom_voices": users}

    # ----- voices -----
    @app.get("/api/voices")
    def voices(gender: str | None = Query(None, pattern="^(male|female)$"), language: str | None = None):
        vs = get_library().list(gender=gender, language=language)
        mgr = get_manager()
        from ..models.registry import PACKAGES

        for v in vs:
            if v.get("engine") in ("parler", "omnivoice"):
                pkg = PACKAGES.get(v["model"])
                v["engine_ready"] = bool(pkg and mgr.package_installed(pkg))
            else:
                v["engine_ready"] = bool(v.get("installed"))
            v.pop("reference_audio", None)
        return vs

    @app.get("/api/voices/similarity")
    def similarity():
        p = s.data_dir / "voice_similarity.json"
        bundled = Path(__file__).resolve().parent.parent / "voices" / "voice_similarity.json"
        for f in (p, bundled):
            if f.exists():
                return json.loads(f.read_text(encoding="utf-8"))
        raise errors.not_found("The voice similarity table")

    @app.get("/api/base-voices")
    def base_voices():
        vs = [
            _voice_public(v)
            for v in get_library().all()
            if v.get("engine") == "piper" and v["kind"] != "custom" and v.get("installed")
        ]
        defaults = {}
        for v in vs:
            entry = catalog.get(v["model"])
            if entry:
                defaults[v["model"]] = {"noise_scale": entry["noise_scale"], "noise_w": entry["noise_w"]}
        return {"voices": vs, "models": _base_voice_models(), "model_defaults": defaults}

    @app.get("/api/voices/{voice_id}")
    def voice(voice_id: str):
        return _voice_public(get_library().get(voice_id))

    @app.get("/api/voices/{voice_id}/preview")
    def preview(voice_id: str, request: Request):
        lib = get_library()
        v = lib.get(voice_id)
        path = lib.preview_path(voice_id)
        if v["kind"] == "custom" and path.exists() and path.stat().st_mtime < _mtime(v):
            path.unlink(missing_ok=True)  # the voice was edited after the cached preview was made
        if not path.exists():
            _web_guard(request, "preview")
            lang = "te" if "te" in v["languages"] else (v["languages"] or ["en"])[0]
            text = (v.get("custom") or {}).get("preview_text") or sample_for(lang) or v["name"]
            with _preview_lock:
                if not path.exists():
                    res = run_tts(
                        TTSRequest(text=text, voice_id=voice_id, language=lang, formats=["mp3"]), out_dir=s.scratch_dir
                    )
                    res.files["mp3"].replace(path)
        return FileResponse(path, media_type="audio/mpeg", filename=f"{voice_id}-preview.mp3")

    def _mtime(v: dict) -> float:
        try:
            return (s.custom_voices_dir / f"{v['id']}.json").stat().st_mtime
        except OSError:
            return 0.0

    @app.delete("/api/voices/{voice_id}")
    def delete_voice(voice_id: str):
        _local_only("Deleting voices")
        lib = get_library()
        if voice_id.startswith("custom-"):
            lib.delete_custom(voice_id)
            lib.preview_path(voice_id).unlink(missing_ok=True)
            return {"deleted": voice_id}
        try:
            lib.delete_user_voice(voice_id)
        except ValueError as e:
            raise errors.AppError(
                "VOICE_NOT_DELETABLE",
                "This voice cannot be deleted",
                str(e),
                category="voice",
                solution="Only your own custom voices can be deleted. Downloaded voices can be "
                "removed in the Flags section.",
            ) from e
        except KeyError as e:
            raise errors.unknown_voice(voice_id) from e
        return {"deleted": voice_id}

    # ----- Voice Studio -----
    @app.get("/api/custom-voices")
    def custom_voices():
        return [v for v in get_library().all() if v["kind"] == "custom"]

    @app.post("/api/custom-voices", status_code=201)
    def create_custom(body: CustomVoiceIn):
        _local_only("Creating voices")
        return get_library().save_custom(body.model_dump())

    @app.put("/api/custom-voices/{voice_id}")
    def update_custom(voice_id: str, body: CustomVoiceIn):
        _local_only("Editing voices")
        lib = get_library()
        lib.custom_record(voice_id)
        v = lib.save_custom(body.model_dump(), voice_id)
        lib.preview_path(voice_id).unlink(missing_ok=True)
        return v

    @app.patch("/api/custom-voices/{voice_id}/name")
    def rename_custom(voice_id: str, body: RenameIn):
        _local_only("Renaming voices")
        lib = get_library()
        rec = lib.custom_record(voice_id)
        rec["name"] = body.name.strip() or rec["name"]
        data = {k: rec[k] for k in CustomVoiceIn.model_fields if k in rec}
        return lib.save_custom(data, voice_id)

    @app.post("/api/custom-voices/{voice_id}/duplicate", status_code=201)
    def duplicate_custom(voice_id: str):
        _local_only("Creating voices")
        lib = get_library()
        rec = lib.custom_record(voice_id)
        data = {k: rec[k] for k in CustomVoiceIn.model_fields if k in rec}
        data["name"] = (rec["name"] + " (copy)")[:60]
        return lib.save_custom(data)

    @app.post("/api/studio/preview", status_code=202)
    def studio_preview(body: PreviewIn, request: Request):
        _web_guard(request, "preview")
        lib = get_library()
        base = lib.get(body.base_voice_id)
        p = body.params
        req = TTSRequest(
            text=body.text,
            voice_id=base["id"],
            language=body.language,
            speed=p.speed,
            volume=p.volume,
            pitch=p.pitch,
            timbre=p.timbre,
            bass_db=p.bass_db,
            treble_db=p.treble_db,
            noise_scale=p.noise_scale,
            noise_w=p.noise_w,
            pause_ms=p.pause_ms,
            paragraph_pause_ms=p.paragraph_pause_ms,
            comma_pause_ms=p.comma_pause_ms,
            seed=p.seed,
            formats=["wav"],
            speaker_mix=[m.model_dump() for m in body.speaker_mix] or None,
            lexicon=[x.model_dump() for x in body.pronunciation.lexicon],
            number_mode=body.pronunciation.number_mode,
            spell_acronyms=body.pronunciation.spell_acronyms,
        )
        req.check(min(1000, s.effective_max_chars))
        _cleanup_scratch()

        def work(job):
            def progress(pr: float, msg: str):
                job.progress, job.message = pr, msg

            res = run_tts(req, progress=progress, cancel=job.cancel_event, out_dir=s.scratch_dir)
            return {
                "url": f"/api/scratch/{res.files['wav'].name}",
                "duration_s": res.duration_s,
                "elapsed_s": res.elapsed_s,
                "warnings": res.warnings,
                "normalized_text": res.normalized_text,
            }

        job = get_jobs().submit("preview", work)
        return {"job_id": job.id}

    @app.get("/api/scratch/{name}")
    def scratch_file(name: str):
        if not _SAFE_FILE.match(name):
            raise errors.AppError(
                "BAD_FILE_NAME", "Invalid file name", "The file name is not allowed.", category="input"
            )
        path = (s.scratch_dir / name).resolve()
        if path.parent != s.scratch_dir.resolve() or not path.exists():
            raise errors.AppError(
                "PREVIEW_EXPIRED",
                "Preview expired",
                "This preview was cleaned up automatically.",
                category="storage",
                status=404,
                solution="Press Preview again.",
            )
        return FileResponse(path, media_type=MEDIA[path.suffix[1:]])

    # ----- generation -----
    def _usable_voice(voice_id: str) -> dict:
        voice = get_library().get(voice_id)
        if not voice.get("installed", True):
            raise errors.model_missing(
                voice["name"], "Open the Flags section and download this voice's model, or choose another voice."
            )
        if voice.get("base_missing"):
            raise errors.model_missing(
                voice["name"],
                "The base voice of this custom voice is not installed. "
                "Download it in Flags or edit the voice in Voice Studio.",
            )
        return voice

    @app.post("/api/tts", status_code=202)
    def tts(body: TTSIn, request: Request):
        _web_guard(request, "tts")
        data = body.model_dump()
        data["speaker_mix"] = data["speaker_mix"] or None
        req = TTSRequest(**data)
        voice = _usable_voice(req.voice_id)
        resolved = req.resolve(voice)
        resolved.check(s.effective_max_chars)
        from ..text import validate_text

        if req.language not in LANGUAGES:
            raise errors.unsupported_language(req.language, sorted(LANGUAGES))
        val = validate_text(req.text, req.language, voice["languages"])
        if not val.ok:
            raise errors.unsupported_text(val.errors)
        hid = uuid.uuid4().hex
        settings = {k: v for k, v in data.items() if k not in ("text", "voice_id", "language")}
        db = get_db()
        try:
            db.add_history(hid, req.text, req.language, req.voice_id, voice["name"], settings)
        except Exception as e:  # noqa: BLE001 - sqlite errors
            raise errors.storage_failed("the history entry", e) from e

        def work(job):
            db.update_history(hid, status="running")

            def progress(p: float, msg: str):
                job.progress, job.message = p, msg

            res = run_tts(req, progress=progress, cancel=job.cancel_event)
            out = {
                "history_id": hid,
                "files": {k: _file_url(v) for k, v in res.files.items()},
                "duration_s": res.duration_s,
                "sample_rate": res.sample_rate,
                "sentences": res.sentences,
                "warnings": res.warnings,
                "stats": res.stats,
                "elapsed_s": res.elapsed_s,
                "normalized_text": res.normalized_text,
            }
            db.update_history(
                hid,
                status="done",
                files=out["files"],
                duration_s=res.duration_s,
                elapsed_s=res.elapsed_s,
                warnings=res.warnings,
            )
            return out

        def finish(job):
            if job.status in ("failed", "cancelled"):
                db.update_history(hid, status=job.status, error=job.error)

        job = get_jobs().submit("tts", work, on_finish=finish)
        return {"job_id": job.id, "history_id": hid, "warnings": val.warnings}

    # ----- batch: a zip of text scripts -> one zip of audio files -----
    def _batch_dir() -> Path:
        d = s.scratch_dir / "batch"
        d.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for old in d.glob("*.zip"):
            if now - old.stat().st_mtime > 24 * 3600:
                old.unlink(missing_ok=True)
        return d

    def _inspect_batch(batch_id: str) -> batchmod.Inspection:
        if not _BATCH_ID.match(batch_id):
            raise errors.not_found("This batch")
        path = _batch_dir() / f"{batch_id}.zip"
        if not path.is_file():
            raise errors.AppError(
                "BATCH_EXPIRED",
                "The uploaded zip file is no longer available",
                "Uploaded zip files are kept for 24 hours, or until VoiceGen removes them after the conversion.",
                category="input",
                status=404,
                solution="Choose the zip file again.",
            )
        return batchmod.inspect(path, s.effective_max_chars)

    @app.post("/api/batch", status_code=201)
    async def batch_upload(file: UploadFile = File(...)):
        _local_only("Batch conversion")
        if Path(file.filename or "").suffix.lower() != ".zip":
            raise batchmod.bad_zip("Only .zip files can be used for batch conversion.", "Zip the folder of scripts.")
        batch_id = uuid.uuid4().hex
        dest = _batch_dir() / f"{batch_id}.zip"
        size, limit = 0, s.max_upload_mb * 1024 * 1024
        with open(dest, "wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise errors.AppError(
                        "TOO_LARGE",
                        "File too large",
                        f"The limit is {s.max_upload_mb} MB.",
                        category="input",
                        status=413,
                    )
                f.write(chunk)
        try:
            ins = batchmod.inspect(dest, s.effective_max_chars)
        except errors.AppError:
            dest.unlink(missing_ok=True)
            raise
        return {
            "batch_id": batch_id,
            "file_name": Path(file.filename or "scripts.zip").name,
            "scripts": [x.public() for x in ins.scripts],
            "ready": len(ins.ready),
            "total_chars": sum(x.chars for x in ins.ready),
            "ignored": ins.ignored[:50],
            "ignored_count": len(ins.ignored),
            "max_scripts": batchmod.MAX_SCRIPTS,
        }

    @app.delete("/api/batch/{batch_id}")
    def batch_discard(batch_id: str):
        if _BATCH_ID.match(batch_id):
            (_batch_dir() / f"{batch_id}.zip").unlink(missing_ok=True)
        return {"ok": True}

    @app.post("/api/batch/{batch_id}/start", status_code=202)
    def batch_start(batch_id: str, body: BatchIn):
        _local_only("Batch conversion")
        if body.language not in LANGUAGES:
            raise errors.unsupported_language(body.language, sorted(LANGUAGES))
        voice = _usable_voice(body.voice_id)
        ins = _inspect_batch(batch_id)
        if not ins.ready:
            raise batchmod.bad_zip(
                "None of the scripts in this zip can be converted.", "Fix the problems listed for each file."
            )
        from ..text import validate_text

        params = body.model_dump()
        settings = {k: v for k, v in params.items() if k not in ("voice_id", "language")}
        base = TTSRequest(text="x", **params)
        base.resolve(voice).check(s.effective_max_chars)  # settings out of range fail now, not per file
        items = [
            {"path": x.path, "output": x.output, "chars": x.chars, "status": "skipped", "problem": x.problem}
            for x in ins.scripts
        ]
        texts = {x.path: x.text for x in ins.scripts}
        for it in items:
            if not it["problem"]:
                it["status"] = "queued"
        db = get_db()

        def work(job):
            todo = [it for it in items if it["status"] == "queued"]
            job.result = {"items": items, "zip": None}
            audio: dict[str, dict] = {}  # script -> generated files on disk (kept out of the public result)
            for n, it in enumerate(todo):
                if job.cancel_event.is_set():
                    break
                it["status"] = "running"
                text = texts[it["path"]]

                def progress(p: float, msg: str, n=n, name=it["path"]):
                    job.progress = min(0.99, (n + p) / len(todo))
                    job.message = f"File {n + 1} of {len(todo)} · {name} · {msg}"

                progress(0.0, "Starting")
                hid = uuid.uuid4().hex
                try:
                    val = validate_text(text, body.language, voice["languages"])
                    if not val.ok:
                        raise errors.unsupported_text(val.errors)
                    db.add_history(hid, text, body.language, body.voice_id, voice["name"], settings)
                    it["history_id"] = hid
                    db.update_history(hid, status="running")
                    res = run_tts(TTSRequest(text=text, **params), progress=progress, cancel=job.cancel_event)
                except Exception as e:  # noqa: BLE001 - one failed script must not stop the others
                    from ..inference.pipeline import Cancelled

                    if isinstance(e, Cancelled):
                        it["status"] = "cancelled"
                        if it.get("history_id"):
                            db.update_history(hid, status="cancelled", error="Cancelled")
                        break
                    info = e if isinstance(e, errors.AppError) else errors.internal(e)
                    it["status"], it["problem"] = "failed", info.info.description
                    if it.get("history_id"):
                        db.update_history(hid, status="failed", error=info.info.description)
                    errorlog.record(info.to_dict(), source="engine", context=f"batch conversion: {it['path']}")
                    continue
                db.update_history(
                    hid,
                    status="done",
                    files={k: _file_url(v) for k, v in res.files.items()},
                    duration_s=res.duration_s,
                    elapsed_s=res.elapsed_s,
                    warnings=res.warnings,
                )
                audio[it["path"]] = res.files
                it.update(
                    status="done",
                    duration_s=round(res.duration_s, 2),
                    files={k: _file_url(v) for k, v in res.files.items()},
                )
            for it in items:
                if it["status"] in ("queued", "running"):
                    it["status"] = "cancelled"
            done = [it for it in items if it["status"] == "done"]
            if done:
                job.message = "Packing the zip file"
                name = batchmod.output_zip_name()
                dest = s.output_dir / name
                i = 2
                while dest.exists():
                    dest = s.output_dir / name.replace(".zip", f"-{i}.zip")
                    i += 1
                try:
                    batchmod.build_output_zip(dest, [{**it, "paths": audio.get(it["path"])} for it in items])
                except OSError as e:
                    raise errors.storage_failed("the zip file", e) from e
                job.result["zip"] = {"name": dest.name, "url": f"/api/batch-files/{dest.name}"}
            (_batch_dir() / f"{batch_id}.zip").unlink(missing_ok=True)
            job.result["summary"] = {
                k: sum(1 for it in items if it["status"] == k) for k in ("done", "failed", "skipped", "cancelled")
            }
            if job.cancel_event.is_set():
                job.message = "Cancelled"
            return job.result

        count = sum(1 for it in items if it["status"] == "queued")
        job = get_jobs().submit("batch", work)
        return {"job_id": job.id, "scripts": count}

    @app.get("/api/batch-files/{name}")
    def batch_file(name: str):
        if not _BATCH_FILE.match(name):
            raise errors.AppError(
                "BAD_FILE_NAME", "Invalid file name", "The file name is not allowed.", category="input"
            )
        path = s.output_dir / name
        if not path.is_file():
            raise errors.not_found("This zip file")
        return FileResponse(path, media_type="application/zip", filename=name)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        j = get_jobs().get(job_id)
        if not j:
            raise errors.not_found("This job")
        return j.to_dict()

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(job_id: str):
        j = get_jobs().cancel(job_id)
        if not j:
            raise errors.not_found("This job")
        return j.to_dict()

    @app.get("/api/files/{name}")
    def file(name: str, download: bool = False):
        if not _SAFE_FILE.match(name):
            raise errors.AppError(
                "BAD_FILE_NAME", "Invalid file name", "The file name is not allowed.", category="input"
            )
        path = (s.output_dir / name).resolve()
        if path.parent != s.output_dir.resolve() or not path.exists():
            raise errors.AppError(
                "AUDIO_FILE_MISSING",
                "Audio file not found",
                "The audio file for this entry is no longer on disk.",
                category="storage",
                status=404,
                reason="It was deleted or moved outside VoiceGen.",
                solution="Generate the text again from the history entry.",
            )
        return FileResponse(
            path,
            media_type=MEDIA[path.suffix[1:]],
            filename=name if download else None,
            content_disposition_type="attachment" if download else "inline",
        )

    # ----- history -----
    @app.get("/api/history")
    def history(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), q: str | None = None):
        return get_db().list_history(limit, offset, q)

    def _remove_files(row: dict) -> list[str]:
        removed = []
        if isinstance(row.get("files"), dict):
            for url in row["files"].values():
                p = s.output_dir / Path(url).name
                try:
                    if p.exists() and p.parent.resolve() == s.output_dir.resolve():
                        p.unlink()
                        removed.append(p.name)
                except OSError as e:
                    log.warning("Could not delete %s: %s", p.name, e.__class__.__name__)
        return removed

    @app.delete("/api/history/{hid}")
    def delete_history(hid: str, delete_files: bool = True):
        _local_only("Deleting history")
        row = get_db().delete_history(hid)
        if not row:
            raise errors.not_found("This history entry")
        return {"deleted": hid, "files_removed": _remove_files(row) if delete_files else []}

    @app.delete("/api/history")
    def clear_history(delete_files: bool = True):
        _local_only("Deleting history")
        rows = get_db().clear_history()
        removed = []
        if delete_files:
            for row in rows:
                removed += _remove_files(row)
        return {"deleted": len(rows), "files_removed": len(removed)}

    # ----- models -----
    @app.get("/api/models")
    def models():
        return get_manager().status()

    # ----- recordings (developer install: reference-conditioned voices) -----
    @app.get("/api/recordings")
    def recordings():
        from ..training.recordings import scan_input

        processed = {r["id"]: r for r in get_db().list_recordings()}
        items = scan_input()
        for it in items:
            it["processed"] = processed.get(it["id"])
        return {"input_dir": _redact(str(s.input_dir)), "items": items}

    @app.post("/api/recordings/upload")
    async def upload(
        request: Request, gender: str = Form(..., pattern="^(male|female)$"), file: UploadFile = File(...)
    ):
        _local_only("Uploading recordings")
        from ..audio.io import SUPPORTED_INPUT

        name = Path(file.filename or "upload").name
        if Path(name).suffix.lower() not in SUPPORTED_INPUT:
            raise errors.AppError(
                "UNSUPPORTED_FORMAT",
                "Unsupported audio format",
                f"Use one of: {', '.join(sorted(SUPPORTED_INPUT))}.",
                category="audio",
            )
        dest = s.input_dir / gender / name
        if dest.exists():
            dest = dest.with_name(f"{dest.stem}_{uuid.uuid4().hex[:6]}{dest.suffix}")
        size, limit = 0, s.max_upload_mb * 1024 * 1024
        with open(dest, "wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise errors.AppError(
                        "TOO_LARGE",
                        "File too large",
                        f"The limit is {s.max_upload_mb} MB.",
                        category="input",
                        status=413,
                    )
                f.write(chunk)
        return {"saved": dest.name, "size_bytes": size}

    @app.post("/api/recordings/process")
    def process_recordings(gender: str | None = Query(None, pattern="^(male|female)$")):
        _local_only("Processing recordings")
        from ..training.recordings import process_file, scan_input

        def work(job):
            items = [i for i in scan_input() if gender is None or i["gender"] == gender]
            reports = []
            for n, it in enumerate(items):
                if job.cancel_event.is_set():
                    break
                job.message = f"Processing {it['name']}"
                try:
                    rep = process_file(Path(it["path"]), it["gender"])
                except Exception as e:  # noqa: BLE001 - per-file report
                    rep = {"id": it["id"], "source": it["path"], "usable": False, "error": str(e), "checks": []}
                get_db().upsert_recording(
                    rep["id"],
                    it["path"],
                    it["gender"],
                    (rep.get("output") or {}).get("path"),
                    rep,
                    bool(rep.get("usable")),
                )
                reports.append(rep)
                job.progress = (n + 1) / max(1, len(items))
            return {
                "processed": len(reports),
                "reports": reports,
                "message": "No recordings found in input/ – nothing to do." if not items else "",
            }

        return get_jobs().submit("process_recordings", work, pool="misc").to_dict()

    @app.post("/api/voices/reference", status_code=201)
    def create_reference_voice(body: ReferenceVoiceIn):
        _local_only("Creating voices from recordings")
        c = body.consent
        if not (c.is_my_voice_or_have_permission and c.will_not_impersonate and c.understands_non_commercial):
            raise errors.AppError(
                "CONSENT_REQUIRED",
                "Consent is required",
                "All consent boxes must be ticked before a voice can be created.",
                category="input",
                solution="Read and tick all three consent statements.",
            )
        if body.gender not in ("male", "female"):
            raise errors.bad_parameter("gender", "gender must be male or female")
        bad = [x for x in body.languages if x not in LANGUAGES]
        if bad or not body.languages:
            raise errors.unsupported_language(", ".join(bad) or "(none)", sorted(LANGUAGES))
        rows = [r for r in get_db().list_recordings() if r["id"] == body.recording_id]
        if not rows:
            raise errors.not_found("This processed recording")
        rec = rows[0]
        if not rec["usable"] or not rec["processed_path"]:
            raise errors.AppError(
                "RECORDING_UNUSABLE",
                "Recording failed the quality checks",
                "This recording cannot be used to create a voice.",
                category="audio",
                solution="Record again in a quiet room, 5–30 seconds, then process it again.",
            )
        consent = {**c.model_dump(), "accepted_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        v = get_library().create_reference_voice(
            body.name,
            body.gender,
            body.languages,
            Path(rec["processed_path"]),
            body.reference_text,
            Path(rec["source_path"]).name,
            consent,
            rec["report"],
            None,
        )
        from ..models.registry import PACKAGES

        v["engine_ready"] = get_manager().package_installed(PACKAGES["omnivoice"])
        v.pop("reference_audio", None)
        return v

    # ----- training (developer install, NVIDIA GPU) -----
    @app.get("/api/training/status")
    def training_status(gender: str = Query("female", pattern="^(male|female)$")):
        from ..training.piper_finetune import readiness

        r = readiness(gender)
        r["dataset"]["clips"] = r["dataset"]["clips"][:50]
        r["runs"] = get_db().list_training_runs()
        r["web_mode"] = s.web_mode
        return r

    @app.post("/api/training/start", status_code=202)
    def training_start(body: TrainingIn):
        _local_only("Training")
        from ..training.piper_finetune import readiness, run_training

        r = readiness(body.gender)
        if not r["can_start"]:
            raise errors.AppError(
                "TRAINING_NOT_READY", "Training cannot start", " ".join(r["reasons"]), category="dependency", status=409
            )
        tid = uuid.uuid4().hex[:12]
        run_dir = s.training_dir / tid
        get_db().add_training_run(tid, body.model_dump(), str(run_dir / "train.log"))

        def work(job):
            get_db().update_training_run(tid, status="running")
            return run_training(
                job,
                tid,
                body.gender,
                body.voice_name,
                body.epochs,
                body.batch_size,
                on_update=lambda ck: get_db().update_training_run(tid, checkpoints=ck),
            )

        def finish(job):
            get_db().update_training_run(tid, status=job.status, error=job.error)

        job = get_jobs().submit("training", work, pool="training", on_finish=finish)
        return {"job_id": job.id, "run_id": tid}

    # ----- frontend -----
    dist = s.frontend_dist
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(404, "Not found")
            candidate = (dist / full_path).resolve()
            if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
    else:

        @app.get("/", include_in_schema=False)
        def no_frontend():
            return JSONResponse(
                {"message": "API running. Frontend not built: cd frontend; npm run build. API docs at /docs."}
            )

    return app


app = create_app()

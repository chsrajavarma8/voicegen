"""Diagnostic checks shown in the Errors section ("Run checks").

Each check answers one question a user or a bug report needs answered, and returns a ``Check`` with a status
(``ok``, ``warn`` or ``fail``), a one-line summary, details and, when something is wrong, the solution. Failed
checks are also written to the error log. Audio playback devices are checked by the interface itself, because
only the window that plays the audio can see them.

Checks never send anything over the network and never read the user's text or audio.
"""

from __future__ import annotations

import importlib
import json
import os
import platform
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__
from .config import FROZEN, get_settings
from .privacy import redact


@dataclass
class Check:
    id: str
    name: str
    category: str
    status: str = "ok"  # ok | warn | fail
    summary: str = ""
    details: list[str] = field(default_factory=list)
    solution: str = ""
    elapsed_ms: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["summary"] = redact(d["summary"])
        d["details"] = [redact(x) for x in d["details"]]
        return d


def _timed(fn):
    def wrapper(*a, **kw) -> Check:
        t0 = time.perf_counter()
        try:
            c = fn(*a, **kw)
        except Exception as e:  # noqa: BLE001 - a broken check is itself a finding
            c = Check(
                fn.__name__.removeprefix("check_"),
                fn.__name__.removeprefix("check_").replace("_", " ").title(),
                "internal",
                "fail",
                "The check itself failed to run.",
                [f"{type(e).__name__}: {e}"],
                "Copy the details and report the problem on GitHub Issues.",
            )
        c.elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return c

    wrapper.__name__ = fn.__name__
    return wrapper


# ------------------------------------------------------------------ checks
@_timed
def check_engine() -> Check:
    """Synthesize a short phrase with the default voice and confirm the audio is not silent."""
    from .api.app import _load_user_settings
    from .inference.pipeline import TTSRequest, run_tts
    from .voices.library import get_library

    c = Check("engine", "Speech engine", "engine")
    s = get_settings()
    lib = get_library()
    prefs = _load_user_settings()
    voices = [v for v in lib.all() if v.get("installed") and v.get("engine", "piper") == "piper"]
    if not voices:
        c.status, c.summary = "fail", "No installed voice is available."
        c.solution = "Reinstall VoiceGen (the installer includes voices), or download a voice in Flags."
        return c
    voice = next((v for v in voices if v["id"] == prefs.get("default_voice_id")), None) or next(
        (v for v in voices if "en" in v["languages"]), voices[0]
    )
    lang = "en" if "en" in voice["languages"] else voice["languages"][0]
    from .text.samples import sample_for

    text = "VoiceGen check." if lang == "en" else sample_for(lang)[:60]
    t0 = time.perf_counter()
    res = run_tts(TTSRequest(text=text, voice_id=voice["id"], language=lang, formats=["wav"]), out_dir=s.scratch_dir)
    took = time.perf_counter() - t0
    for f in res.files.values():
        Path(f).unlink(missing_ok=True)
    c.summary = f"Generated {res.duration_s:.1f} s of speech in {took:.1f} s with “{voice['name']}”."
    c.details = [
        f"Voice: {voice['name']} ({voice['id']}), language {lang}",
        f"Real-time factor: {took / max(res.duration_s, 0.01):.2f} (below 1 is faster than real time)",
    ]
    if took > 15:
        c.status = "warn"
        c.solution = "Generation works but is slow. Close other heavy programs; long texts will take a while."
    return c


@_timed
def check_models() -> Check:
    """Every installed voice model has its files, with the expected size and a readable config."""
    from .models import catalog
    from .models.manager import get_manager
    from .models.registry import PACKAGES

    c = Check("models", "Installed voice models", "model")
    s = get_settings()
    mgr = get_manager()
    damaged, ok = [], 0
    for v in catalog.voices():
        expected = v["files"]["onnx"]["size"]
        for d in s.model_dirs:
            p = d / catalog.model_filename(v["key"])
            if not p.exists():
                continue
            cfg = Path(str(p) + ".json")
            problem = None
            if p.stat().st_size != expected:
                problem = f"model file has {p.stat().st_size:,} bytes, expected {expected:,}"
            elif not cfg.exists():
                problem = "its .onnx.json configuration file is missing"
            else:
                try:
                    json.loads(cfg.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as e:
                    problem = f"its configuration cannot be read ({type(e).__name__})"
            if problem:
                damaged.append(f"{v['key']}: {problem}")
            else:
                ok += 1
            break
    builtin = [p for p in PACKAGES.values() if p.engine == "piper" and p.bundle]
    missing_builtin = [p.name for p in builtin if not mgr.package_installed(p)]
    c.details = [
        f"{ok} Piper voice model(s) installed and complete",
        f"Model folders: {', '.join(str(d) for d in s.model_dirs)}",
    ]
    if missing_builtin:
        c.details.append("Missing included voices: " + ", ".join(missing_builtin))
    c.details += damaged
    if damaged:
        c.status = "fail"
        c.summary = f"{len(damaged)} voice model(s) are damaged or incomplete."
        c.solution = (
            "Open Flags, remove the damaged voice and download it again. For included voices, reinstall VoiceGen."
        )
    elif missing_builtin:
        c.status = "warn" if ok else "fail"
        c.summary = f"{len(missing_builtin)} included voice(s) are missing."
        c.solution = "Reinstall VoiceGen to restore the included voices."
    elif ok == 0:
        c.status, c.summary = "fail", "No voice models are installed."
        c.solution = "Reinstall VoiceGen, or download a voice in Flags."
    else:
        c.summary = f"{ok} voice model(s) installed; all files are complete."
    return c


@_timed
def check_dependencies() -> Check:
    """The libraries the engine needs can be loaded, and MP3 export is available."""
    c = Check("dependencies", "Required components", "dependency")
    required = {
        "onnxruntime": "ONNX Runtime (runs the voice models)",
        "numpy": "NumPy",
        "scipy": "SciPy",
        "soundfile": "soundfile / libsndfile (audio files)",
        "piper_tts": "Piper TTS",
        "piper_tts.espeakbridge": "espeak-ng bridge",
        "num2words": "num2words (numbers as words)",
        "librosa": "librosa (pitch and tone)",
    }
    optional = {
        "pyopenjtalk": "OpenJTalk (Japanese voices)",
        "tltk": "TLTK (Thai voices)",
        "transformers": "BERT tokenizer (Chinese voices)",
    }
    missing, missing_opt = [], []
    for mod, label in required.items():
        try:
            m = importlib.import_module(mod)
            c.details.append(f"{label}: {getattr(m, '__version__', 'loaded')}")
        except Exception as e:  # noqa: BLE001
            missing.append(f"{label} ({type(e).__name__}: {e})")
    for mod, label in optional.items():
        if importlib.util.find_spec(mod) is None:
            missing_opt.append(label)
    try:
        import piper_tts

        espeak = Path(piper_tts.__file__).parent / "espeak-ng-data"
        if not espeak.is_dir():
            missing.append("espeak-ng-data (pronunciation data for most languages)")
        else:
            c.details.append("espeak-ng-data: present")
    except Exception:  # noqa: BLE001, S110 - a failed import is already listed above
        pass
    try:
        import soundfile as sf

        if "MP3" not in sf.available_formats():
            missing.append("MP3 support in libsndfile (MP3 export)")
        else:
            c.details.append(f"libsndfile: {sf.__libsndfile_version__} with MP3")
    except Exception:  # noqa: BLE001, S110 - a failed import is already listed above
        pass
    if missing_opt:
        c.details.append("Not available (only needed for some languages): " + ", ".join(missing_opt))
    if missing:
        c.status = "fail"
        c.summary = f"{len(missing)} required component(s) cannot be loaded."
        c.details = missing + c.details
        c.solution = (
            "Reinstall VoiceGen. Security software sometimes quarantines files inside the installation "
            "folder; restore them and allow VoiceGen. From source: run python setup.py again."
        )
    elif missing_opt:
        c.status, c.summary = "warn", "All required components load; some optional language processors are missing."
        c.solution = "Only Japanese, Thai or Chinese voices are affected. From source: pip install -r requirements.txt."
    else:
        c.summary = "All required components load."
    return c


@_timed
def check_permissions() -> Check:
    """VoiceGen can create and delete files in each of its folders."""
    c = Check("permissions", "Folder permissions", "permission")
    s = get_settings()
    folders = {
        "Data (voices, history, settings)": s.data_dir,
        "Generated audio": s.output_dir,
        "Downloaded voices": s.models_dir,
        "Logs": s.logs_dir,
    }
    bad = []
    for label, d in folders.items():
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
            probe = Path(d) / f".vg-write-test-{uuid.uuid4().hex[:6]}"
            probe.write_bytes(b"ok")
            probe.unlink()
            c.details.append(f"{label}: writable ({d})")
        except OSError as e:
            bad.append(f"{label}: NOT writable ({d}) – {type(e).__name__}: {e.strerror or e}")
    if bad:
        c.status = "fail"
        c.summary = f"{len(bad)} folder(s) cannot be written."
        c.details = bad + c.details
        c.solution = (
            "Make sure the folders are not read-only and that you own them. On Windows, Controlled "
            "folder access (Windows Security → Ransomware protection) can block writing to Documents: "
            "allow VoiceGen there. On Ubuntu, check ownership with: ls -ld ~/.config/VoiceGen ~/Documents/VoiceGen"
        )
    else:
        c.summary = "All folders can be written."
    return c


@_timed
def check_configuration() -> Check:
    """Saved settings are valid and point to an installed voice and a supported language."""
    from .api.app import UserSettingsIn, _user_settings_path
    from .text import LANGUAGES
    from .voices.library import get_library

    c = Check("configuration", "Saved settings", "config")
    p = _user_settings_path()
    problems = []
    data: dict = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            UserSettingsIn(**{k: v for k, v in data.items() if k in UserSettingsIn.model_fields})
            c.details.append("Settings file: valid")
        except Exception as e:  # noqa: BLE001
            problems.append(f"The settings file is damaged ({type(e).__name__}); defaults are used instead.")
    else:
        c.details.append("Settings file: not created yet (defaults are used)")
    lang = data.get("default_language", UserSettingsIn().default_language)
    voice_id = data.get("default_voice_id", UserSettingsIn().default_voice_id)
    if lang not in LANGUAGES:
        problems.append(f"The default language '{lang}' is not supported.")
    lib = {v["id"]: v for v in get_library().all()}
    v = lib.get(voice_id)
    if v is None:
        c.details.append(f"Default voice '{voice_id}' does not exist; Home uses the first available voice.")
    elif not v.get("installed"):
        c.details.append(f"Default voice '{v['name']}' is not installed; Home uses the first available voice.")
    else:
        c.details.append(f"Default voice: {v['name']}")
    customs = get_library().custom_records()
    broken = [r.get("name", r.get("id")) for r in customs if r.get("base_voice_id") not in lib]
    c.details.append(f"Custom voices: {len(customs)}")
    if broken:
        c.details.append("Custom voices whose base voice is missing: " + ", ".join(map(str, broken)))
    env_overrides = sorted(
        k
        for k in os.environ
        if k.startswith("VOICEGEN_")
        and k
        not in (
            "VOICEGEN_DESKTOP",
            "VOICEGEN_DATA_DIR",
            "VOICEGEN_OUTPUT_DIR",
            "VOICEGEN_BUNDLED_MODELS_DIR",
            "VOICEGEN_WEB_MODE",
            "VOICEGEN_HOST",
        )
    )
    if env_overrides:
        c.details.append("Environment overrides: " + ", ".join(env_overrides))
    if problems:
        c.status, c.summary = "fail", problems[0]
        c.details = problems + c.details
        c.solution = "Open Settings and press Reset settings, then choose your defaults again."
    elif broken:
        c.status = "warn"
        c.summary = f"{len(broken)} custom voice(s) need a base voice that is not installed."
        c.solution = (
            "Download the base voice in Flags, or edit the custom voice in Voice Studio and pick another base voice."
        )
    else:
        c.summary = "Settings are valid."
    return c


@_timed
def check_resources() -> Check:
    """Enough free memory and disk space for generation and downloads."""
    import psutil

    c = Check("resources", "Memory and disk space", "storage")
    s = get_settings()
    vm = psutil.virtual_memory()
    free_gb = shutil.disk_usage(s.output_dir).free / 1024**3
    model_free_gb = shutil.disk_usage(s.models_dir).free / 1024**3
    ram_gb = vm.available / 1024**3
    c.details = [
        f"Memory available: {ram_gb:.1f} GB of {vm.total / 1024**3:.1f} GB",
        f"Free disk (audio folder): {free_gb:.1f} GB",
        f"Free disk (voice folder): {model_free_gb:.1f} GB",
        f"Processor: {os.cpu_count()} threads",
    ]
    issues = []
    if ram_gb < 0.5:
        issues.append("less than 0.5 GB of memory is free")
    if min(free_gb, model_free_gb) < 0.3:
        issues.append("less than 300 MB of disk space is free")
    if issues:
        c.status = "warn"
        c.summary = "Low resources: " + " and ".join(issues) + "."
        c.solution = "Close other programs and free disk space. Each downloaded voice needs 60–80 MB."
    else:
        c.summary = f"{ram_gb:.1f} GB memory and {free_gb:.1f} GB disk free."
    return c


@_timed
def check_system() -> Check:
    """The operating system is one VoiceGen supports."""
    c = Check("system", "Operating system", "config")
    system, release = platform.system(), platform.release()
    c.details = [
        f"{system} {release} ({platform.version()})",
        f"Architecture: {platform.machine()}",
        f"VoiceGen {__version__} ({'installed app' if FROZEN else 'source checkout'})",
    ]
    distro = ""
    if system == "Linux":
        try:
            info = dict(
                line.rstrip().split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line
            )
            distro = info.get("PRETTY_NAME", "").strip('"')
            c.details.insert(0, distro)
        except OSError:
            pass
    supported = (system == "Windows" and release in ("10", "11")) or (system == "Linux" and distro.startswith("Ubuntu"))
    if platform.machine().lower() not in ("amd64", "x86_64"):
        supported = False
    if supported:
        c.summary = f"{distro or system + ' ' + release}, 64-bit: supported."
    else:
        c.status = "warn"
        c.summary = f"{distro or system + ' ' + release} ({platform.machine()}) is not an officially supported system."
        c.solution = "VoiceGen supports Windows 10/11 and Ubuntu 22.04/24.04 on 64-bit x86. It may still work here."
    return c


CHECKS = {
    "system": check_system,
    "dependencies": check_dependencies,
    "permissions": check_permissions,
    "configuration": check_configuration,
    "models": check_models,
    "resources": check_resources,
    "engine": check_engine,
}


def run_checks(only: list[str] | None = None, record_failures: bool = True) -> list[dict]:
    from . import errorlog

    out = []
    for key, fn in CHECKS.items():
        if only and key not in only:
            continue
        c = fn()
        if record_failures and c.status == "fail":
            errorlog.record(
                {
                    "code": f"CHECK_{c.id.upper()}_FAILED",
                    "title": f"Diagnostic check failed: {c.name}",
                    "category": c.category,
                    "description": c.summary,
                    "reason": "; ".join(c.details[:4]),
                    "solution": c.solution,
                },
                source="diagnostics",
                context=f"check:{c.id}",
            )
        out.append(c.to_dict())
    return out

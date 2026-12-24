"""Text -> speech pipeline.

validate -> pronunciation lexicon -> split into sentences (and clauses when a comma pause is set) ->
normalise numbers/dates per language -> synthesise (Piper: speed, expressiveness, rhythm variation, speaker
blend, seed are real model inputs) -> join with pauses -> voice depth (resample) -> pitch -> tone EQ ->
loudness -> volume -> limiter -> export.

Settings left as ``None`` in a request are taken from the voice: a custom Voice Studio voice supplies its saved
settings, every other voice the defaults below.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .. import errors
from ..audio import processing as ap
from ..config import get_settings
from ..export import FORMATS, QUALITY, export_audio
from ..logging_setup import get_logger
from ..models.manager import get_manager
from ..text import normalize, split_sentences, validate_text
from ..text.normalize import apply_lexicon
from ..voices.library import get_library

log = get_logger("pipeline")


class GenerationError(errors.AppError):
    """User-facing generation error (bad input, unsupported language, missing model)."""

    def __init__(
        self,
        description: str,
        code: str = "GENERATION_ERROR",
        title: str = "Cannot generate speech",
        category: str = "input",
        **kw,
    ):
        super().__init__(code, title, description, category=category, **kw)

    @classmethod
    def wrap(cls, e: errors.AppError) -> GenerationError:
        i = e.info
        return cls(
            i.description,
            code=i.code,
            title=i.title,
            category=i.category,
            reason=i.reason,
            solution=i.solution,
            technical=i.technical,
            status=i.status,
            recoverable=i.recoverable,
        )


class Cancelled(Exception):
    pass


# Defaults and limits of every adjustable setting. The UI reads these from /api/config.
DEFAULTS = {
    "speed": 1.0,
    "pitch": 0.0,
    "timbre": 0.0,
    "volume": 1.0,
    "bass_db": 0.0,
    "treble_db": 0.0,
    "noise_scale": None,
    "noise_w": None,
    "pause_ms": 350,
    "paragraph_pause_ms": 800,
    "comma_pause_ms": 0,
    "number_mode": "words",
    "spell_acronyms": False,
}
LIMITS = {
    "speed": (0.5, 2.0),
    "pitch": (-8.0, 8.0),
    "timbre": (-4.0, 4.0),
    "volume": (0.0, 2.0),
    "bass_db": (-12.0, 12.0),
    "treble_db": (-12.0, 12.0),
    "noise_scale": (0.0, 1.5),
    "noise_w": (0.0, 1.5),
    "pause_ms": (0, 3000),
    "paragraph_pause_ms": (0, 5000),
    "comma_pause_ms": (0, 1500),
}
_CLAUSE = re.compile(r"(?<=[,;:])\s+")


@dataclass
class TTSRequest:
    text: str
    voice_id: str
    language: str = "te"
    speed: float | None = None  # 0.5 – 2.0 (Piper length_scale, calibrated per model)
    volume: float | None = None  # 0.0 – 2.0 (applied after loudness normalisation)
    pitch: float | None = None  # semitones, formants preserved (phase vocoder)
    timbre: float | None = None  # "voice depth", semitones; pitch + resonances move together
    bass_db: float | None = None  # low shelf 250 Hz
    treble_db: float | None = None  # high shelf 3.5 kHz
    noise_scale: float | None = None  # expressiveness (VITS noise scale); None = model default
    noise_w: float | None = None  # rhythm variation (VITS duration noise); None = model default
    pause_ms: int | None = None  # between sentences
    paragraph_pause_ms: int | None = None
    comma_pause_ms: int | None = None  # extra pause after , ; :  (0 = the model's natural pause)
    quality: str = "standard"
    formats: list[str] = field(default_factory=lambda: ["mp3", "wav"])
    normalize_loudness: bool = True
    seed: int | None = None  # None = voice's fixed seed
    speaker_mix: list[dict] | None = None  # [{"speaker": name, "weight": w}] for multi-speaker models
    lexicon: list[dict] | None = None  # [{"word": ..., "say": ...}]
    number_mode: str | None = None  # "words" | "digits"
    spell_acronyms: bool | None = None

    def resolve(self, voice: dict) -> TTSRequest:
        """A copy with every None filled from the custom voice's saved settings, then the defaults."""
        custom = voice.get("custom") or {}
        saved = {**(custom.get("params") or {}), **(custom.get("pronunciation") or {})}
        r = TTSRequest(**asdict(self))
        for k, d in DEFAULTS.items():
            if getattr(r, k) is None:
                setattr(r, k, saved.get(k, d))
        if r.seed is None and saved.get("seed") is not None:
            r.seed = saved["seed"]
        if r.speaker_mix is None:
            r.speaker_mix = custom.get("speaker_mix") or None
        own = list(custom.get("lexicon") or saved.get("lexicon") or [])
        r.lexicon = (r.lexicon or []) + own
        return r

    def check(self, max_chars: int) -> None:
        if not self.text or not self.text.strip():
            raise GenerationError.wrap(errors.empty_text())
        if len(self.text) > max_chars:
            raise GenerationError.wrap(errors.text_too_long(len(self.text), max_chars))
        names = {
            "speed": "Speed",
            "volume": "Volume",
            "pitch": "Pitch",
            "timbre": "Voice depth",
            "bass_db": "Bass",
            "treble_db": "Treble",
            "noise_scale": "Expressiveness",
            "noise_w": "Rhythm variation",
            "pause_ms": "Sentence pause",
            "paragraph_pause_ms": "Paragraph pause",
            "comma_pause_ms": "Comma pause",
        }
        for k, (lo, hi) in LIMITS.items():
            v = getattr(self, k)
            if v is not None and not lo <= v <= hi:
                unit = (
                    " semitones"
                    if k in ("pitch", "timbre")
                    else " ms"
                    if k.endswith("_ms")
                    else " dB"
                    if k.endswith("_db")
                    else ""
                )
                raise GenerationError(
                    f"{names[k]} must be between {lo:g} and {hi:g}{unit} (got {v:g}).",
                    code="BAD_PARAMETER",
                    title="A setting is out of range",
                    solution="Move the slider back into range or reset the voice settings.",
                )
        if self.quality not in QUALITY:
            raise GenerationError(f"Quality must be one of: {', '.join(QUALITY)}.", code="BAD_PARAMETER")
        if not self.formats or any(f not in FORMATS for f in self.formats):
            raise GenerationError(
                f"Formats must be chosen from: {', '.join(FORMATS)}.",
                code="BAD_PARAMETER",
                title="Unsupported export format",
                category="export",
            )
        if self.number_mode not in (None, "words", "digits"):
            raise GenerationError("Number reading must be 'words' or 'digits'.", code="BAD_PARAMETER")
        if self.lexicon and len(self.lexicon) > 500:
            raise GenerationError("At most 500 pronunciation entries are allowed.", code="BAD_PARAMETER")


@dataclass
class TTSResult:
    files: dict[str, Path]
    sample_rate: int
    duration_s: float
    sentences: int
    warnings: list[str]
    stats: dict
    elapsed_s: float
    normalized_text: str


ProgressFn = Callable[[float, str], None]


def _mix_indices(eng, mix: list[dict] | None) -> dict[int, float] | None:
    if not mix:
        return None
    if not eng.mix_speakers:
        raise GenerationError(
            "Speaker blending needs a voice model with several speakers.",
            code="BLEND_UNSUPPORTED",
            title="This voice cannot be blended",
            category="voice",
            solution="Remove the blend, or choose a multi-speaker base voice in Voice Studio.",
        )
    ids = eng.config.speaker_id_map
    out: dict[int, float] = {}
    for m in mix:
        sp = str(m.get("speaker"))
        if sp not in ids:
            raise GenerationError(
                f"Speaker '{sp}' does not exist in this model.",
                code="SPEAKER_NOT_FOUND",
                title="Blend speaker not found",
                category="voice",
                solution="Edit the voice in Voice Studio and choose existing speakers.",
            )
        out[ids[sp]] = out.get(ids[sp], 0.0) + float(m.get("weight", 0))
    if sum(out.values()) <= 0:
        raise GenerationError(
            "Blend weights must not all be zero.", code="BAD_PARAMETER", title="Invalid speaker blend", category="voice"
        )
    return out


def _synth(voice: dict, text: str, req: TTSRequest, seed: int) -> tuple[np.ndarray, int]:
    mgr = get_manager()
    engine = voice["engine"]
    ratio = ap.timbre_ratio(req.timbre or 0.0)
    try:
        if engine == "piper":
            eng = mgr.piper(voice["model"])
            sid = None
            if voice.get("speaker"):
                sid = eng.info.speaker_id_map.get(voice["speaker"])
                if sid is None:
                    raise GenerationError(
                        f"Speaker '{voice['speaker']}' not found in model {voice['model']}.",
                        code="SPEAKER_NOT_FOUND",
                        category="voice",
                    )
            audio = eng.synthesize(
                text,
                speaker_id=sid,
                duration_factor=ratio / req.speed,
                seed=seed,
                noise_scale=req.noise_scale,
                noise_w=req.noise_w,
                speaker_mix=_mix_indices(eng, req.speaker_mix),
            )
            return ap.timbre_resample(audio, req.timbre or 0.0), eng.sample_rate
        if engine == "parler":
            eng = mgr.parler()
            audio = eng.synthesize(text, voice["description"], seed)
            return ap.time_stretch(audio, req.speed), eng.sample_rate
        if engine == "omnivoice":
            eng = mgr.omnivoice()
            audio = eng.synthesize(text, Path(voice["reference_audio"]), voice["reference_text"], seed)
            return ap.time_stretch(audio, req.speed), eng.sample_rate
    except errors.AppError as e:
        raise e if isinstance(e, GenerationError) else GenerationError.wrap(e) from e
    except MemoryError as e:
        raise GenerationError.wrap(errors.engine_failed(e)) from e
    except Exception as e:  # noqa: BLE001 - engine crash: report with technical details
        log.exception("Engine failure (voice %s)", voice.get("id"))
        raise GenerationError.wrap(errors.engine_failed(e)) from e
    if engine == "missing":
        raise GenerationError(
            "The base voice of this custom voice is not installed.",
            code="MODEL_MISSING",
            title="Base voice missing",
            category="model",
            solution="Download the base voice in the Flags section, or edit the custom voice "
            "in Voice Studio and pick another base voice.",
        )
    raise GenerationError(f"Unknown engine '{engine}'", code="ENGINE_UNKNOWN", category="engine")


def run_tts(
    req: TTSRequest,
    progress: ProgressFn | None = None,
    cancel: threading.Event | None = None,
    out_dir: Path | None = None,
) -> TTSResult:
    t0 = time.time()
    s = get_settings()
    progress = progress or (lambda p, m: None)
    try:
        voice = get_library().get(req.voice_id)
    except errors.AppError as e:
        raise GenerationError.wrap(e) from e
    req = req.resolve(voice)
    req.check(s.effective_max_chars)

    v = validate_text(req.text, req.language, voice["languages"])
    if not v.ok:
        raise GenerationError.wrap(errors.unsupported_text(v.errors))
    warnings = list(v.warnings)
    if voice.get("license_warning"):
        warnings.append(voice["license_warning"])

    text = apply_lexicon(req.text, req.lexicon)
    sentences = split_sentences(text)
    if not sentences:
        raise GenerationError("No speakable text found.", code="TEXT_EMPTY", title="Nothing to speak")
    base_seed = int(req.seed if req.seed is not None else voice.get("seed", 0))
    segments: list[tuple[np.ndarray, float]] = []
    sr_out: int | None = None
    normalized_parts: list[str] = []
    progress(0.02, f"Prepared {len(sentences)} sentence(s)")

    for i, sent in enumerate(sentences):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        clauses = _CLAUSE.split(sent.text) if req.comma_pause_ms else [sent.text]
        for ci, clause in enumerate(clauses):
            norm = normalize(clause, req.language, req.number_mode, bool(req.spell_acronyms))
            normalized_parts.append(norm)
            if not any(ch.isalpha() for ch in norm):
                continue  # punctuation-only fragment
            audio, sr = _synth(voice, norm, req, base_seed + i + ci * 100003)
            if sr_out is None:
                sr_out = sr
            elif sr != sr_out:
                audio = ap.resample(audio, sr, sr_out)
            audio = ap.trim_edges(audio, sr_out)
            if len(audio) == 0:
                warnings.append(f"Sentence {i + 1} produced no audible speech.")
            last_clause = ci == len(clauses) - 1
            if not last_clause:
                pause = req.comma_pause_ms / 1000.0
            else:
                pause = (req.paragraph_pause_ms if sent.paragraph_end else req.pause_ms) / 1000.0
            segments.append((audio, pause))
        progress(0.05 + 0.85 * (i + 1) / len(sentences), f"Sentence {i + 1} of {len(sentences)}")

    if sr_out is None or not segments:
        raise GenerationError(
            "No speakable text found (only numbers or symbols that could not be read).",
            code="TEXT_EMPTY",
            title="Nothing to speak",
        )
    segments[-1] = (segments[-1][0], 0.0)
    audio = ap.join_segments(segments, sr_out)
    if audio.size == 0 or float(np.max(np.abs(audio))) < 1e-4:
        raise GenerationError.wrap(errors.silent_output())
    if cancel is not None and cancel.is_set():
        raise Cancelled()

    progress(0.92, "Applying voice settings")
    audio = ap.pitch_shift(audio, sr_out, req.pitch)
    audio = ap.tone_eq(audio, sr_out, req.bass_db, req.treble_db)
    if req.normalize_loudness:
        audio = ap.loudness_normalize(audio, sr_out, -18.0)
    audio = ap.apply_volume(audio, req.volume)
    audio = ap.soft_limit(audio, sr_out)
    if req.volume > 0 and float(np.max(np.abs(audio))) < 1e-4:
        raise GenerationError.wrap(errors.silent_output())

    progress(0.96, "Saving audio files")
    out_dir = out_dir or s.output_dir
    files: dict[str, Path] = {}
    written_sr = sr_out
    for fmt in dict.fromkeys(req.formats):
        try:
            path, written_sr = export_audio(audio, sr_out, out_dir, fmt, req.voice_id, req.quality)
        except OSError as e:
            for p in files.values():
                p.unlink(missing_ok=True)
            raise GenerationError.wrap(errors.export_failed(fmt, e)) from e
        except Exception as e:  # noqa: BLE001 - encoder failure
            for p in files.values():
                p.unlink(missing_ok=True)
            raise GenerationError.wrap(errors.export_failed(fmt, e)) from e
        files[fmt] = path
    progress(1.0, "Done")
    return TTSResult(
        files=files,
        sample_rate=written_sr,
        duration_s=round(len(audio) / sr_out, 3),
        sentences=len(sentences),
        warnings=warnings,
        stats=ap.stats(audio, sr_out),
        elapsed_s=round(time.time() - t0, 3),
        normalized_text=" ".join(normalized_parts),
    )

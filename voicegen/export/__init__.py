"""Export audio to WAV, MP3 or FLAC with unique filenames.

All three formats are written by libsndfile (bundled with the `soundfile`
wheel, version >= 1.1 has MP3), so no external ffmpeg is needed.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

from ..audio.processing import resample

FORMATS = ("wav", "mp3", "flac")


@dataclass(frozen=True)
class QualityPreset:
    name: str
    sample_rate: int | None  # None = keep model rate
    wav_subtype: str
    flac_subtype: str
    mp3_compression: float  # soundfile: 0 = highest bitrate/quality, 1 = smallest
    description: str


QUALITY = {
    "standard": QualityPreset(
        "standard", None, "PCM_16", "PCM_16", 0.5, "Model sample rate (22.05 kHz), 16-bit, MP3 VBR medium"
    ),
    "high": QualityPreset(
        "high",
        44100,
        "PCM_24",
        "PCM_24",
        0.1,
        "44.1 kHz, 24-bit, MP3 VBR high. Same voice detail, wider player compatibility",
    ),
    "small": QualityPreset("small", 16000, "PCM_16", "PCM_16", 0.8, "16 kHz, smallest files (good for voice messages)"),
}

_SAFE = re.compile(r"[^A-Za-z0-9_-]+")


def unique_name(voice_id: str, ext: str, prefix: str = "tts") -> str:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{prefix}_{ts}_{_SAFE.sub('', voice_id)[:32]}_{uuid.uuid4().hex[:8]}.{ext}"


def export_audio(
    audio: np.ndarray, sr: int, out_dir: Path, fmt: str, voice_id: str, quality: str = "standard"
) -> tuple[Path, int]:
    """Write audio; returns (path, sample_rate_written). Input must already be clip-safe."""
    fmt = fmt.lower()
    if fmt not in FORMATS:
        raise ValueError(f"Unsupported output format '{fmt}'. Choose one of: {', '.join(FORMATS)}")
    if quality not in QUALITY:
        raise ValueError(f"Unknown quality '{quality}'. Choose one of: {', '.join(QUALITY)}")
    q = QUALITY[quality]
    target_sr = q.sample_rate or sr
    data = resample(audio, sr, target_sr)
    data = np.clip(data, -1.0, 1.0)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / unique_name(voice_id, fmt)
    if fmt == "wav":
        sf.write(str(path), data, target_sr, subtype=q.wav_subtype, format="WAV")
    elif fmt == "flac":
        sf.write(str(path), data, target_sr, subtype=q.flac_subtype, format="FLAC")
    else:
        mp3_sr = target_sr if target_sr in (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000) else 44100
        if mp3_sr != target_sr:
            data = resample(data, target_sr, mp3_sr)
            target_sr = mp3_sr
        sf.write(
            str(path),
            data,
            target_sr,
            format="MP3",
            subtype="MPEG_LAYER_III",
            compression_level=q.mp3_compression,
            bitrate_mode="VARIABLE",
        )
    return path, target_sr


def verify_file(path: Path) -> dict:
    """Decode the written file back and report basic facts (used by tests and the API)."""
    info = sf.info(str(path))
    data, sr = sf.read(str(path), dtype="float32")
    return {
        "format": info.format,
        "subtype": info.subtype,
        "sample_rate": sr,
        "channels": info.channels,
        "duration_s": round(len(data) / sr, 3) if sr else 0,
        "peak": float(np.max(np.abs(data))) if len(data) else 0.0,
    }

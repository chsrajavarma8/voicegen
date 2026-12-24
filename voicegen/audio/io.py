"""Reading audio files of any common format (never modifies the source)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

SUPPORTED_INPUT = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}


def load_audio(path: Path) -> tuple[np.ndarray, int]:
    """Return (mono float32, sample_rate). WAV/FLAC/OGG/MP3 via libsndfile, M4A (and fallback) via PyAV."""
    path = Path(path)
    if path.suffix.lower() not in SUPPORTED_INPUT:
        raise ValueError(f"Unsupported audio format '{path.suffix}'. Supported: {', '.join(sorted(SUPPORTED_INPUT))}")
    if path.suffix.lower() != ".m4a":
        try:
            import soundfile as sf

            data, sr = sf.read(str(path), dtype="float32", always_2d=True)
            return data.mean(axis=1).astype(np.float32), int(sr)
        except Exception:  # noqa: BLE001, S110 - a format libsndfile cannot read; PyAV below handles it
            pass
    return _load_with_av(path)


def _load_with_av(path: Path) -> tuple[np.ndarray, int]:
    import av

    with av.open(str(path)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError(f"No audio stream in {path.name}")
        sr = stream.codec_context.sample_rate or stream.rate
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sr)
        chunks: list[np.ndarray] = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        raise ValueError(f"Could not decode any audio from {path.name}")
    return np.concatenate(chunks).astype(np.float32), int(sr)


def probe(path: Path) -> dict:
    """Basic info without full processing."""
    audio, sr = load_audio(path)
    return {"sample_rate": sr, "duration_s": round(len(audio) / sr, 3) if sr else 0.0, "samples": len(audio)}

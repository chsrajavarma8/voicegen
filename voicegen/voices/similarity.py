"""Speaker embeddings (WeSpeaker ResNet34 via sherpa-onnx) and pitch statistics.

Used to (a) prove the built-in voices are genuinely different speakers and
(b) report how close a reference-conditioned voice is to its recording.
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from ..logging_setup import get_logger

log = get_logger("similarity")

SPEAKER_MODEL_FILE = "wespeaker_en_voxceleb_resnet34_LM.onnx"
EMBED_SR = 16000

_extractor = None
_lock = threading.Lock()


def speaker_model_path(models_dir: Path) -> Path:
    return models_dir / "speaker" / SPEAKER_MODEL_FILE


def _get_extractor(models_dir: Path):
    global _extractor
    with _lock:
        if _extractor is None:
            import sherpa_onnx

            path = speaker_model_path(models_dir)
            if not path.exists():
                raise FileNotFoundError(
                    f"Speaker embedding model missing: {path}. Run 'python setup.py' to download it."
                )
            cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(path), num_threads=2)
            if not cfg.validate():
                raise RuntimeError("Invalid speaker embedding config")
            _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        return _extractor


def _resample(audio: np.ndarray, sr: int, target: int) -> np.ndarray:
    if sr == target:
        return audio.astype(np.float32)
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(sr, target)
    return resample_poly(audio, target // g, sr // g).astype(np.float32)


def embed(audio: np.ndarray, sr: int, models_dir: Path) -> np.ndarray:
    """L2-normalised speaker embedding of mono float audio."""
    ext = _get_extractor(models_dir)
    wav = _resample(audio, sr, EMBED_SR)
    with _lock:
        stream = ext.create_stream()
        stream.accept_waveform(sample_rate=EMBED_SR, waveform=wav)
        stream.input_finished()
        if not ext.is_ready(stream):
            raise ValueError("Audio too short for a speaker embedding")
        e = np.array(ext.compute(stream), dtype=np.float32)
    return e / (np.linalg.norm(e) + 1e-9)


def cosine_matrix(embs: np.ndarray) -> np.ndarray:
    n = embs / (np.linalg.norm(embs, axis=1, keepdims=True) + 1e-9)
    return n @ n.T


def median_f0(audio: np.ndarray, sr: int) -> float:
    """Median fundamental frequency (Hz) over voiced frames, via librosa pYIN."""
    import librosa

    y = _resample(audio, sr, 16000)
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000, frame_length=1024)
    vals = f0[voiced & ~np.isnan(f0)]
    return float(np.median(vals)) if len(vals) else 0.0


def gender_from_f0(f0: float) -> str:
    """Rough perceptual classification. Adult male speech is typically ~85-155 Hz,
    adult female ~165-255 Hz. Values in between are reported as 'ambiguous'."""
    if f0 <= 0:
        return "unknown"
    if f0 < 160:
        return "male"
    if f0 > 170:
        return "female"
    return "ambiguous"


def greedy_diverse(candidates: list[str], sim: dict[tuple[str, str], float], k: int, must: list[str]) -> list[str]:
    """Pick k items maximising the minimum pairwise distance (1 - cosine)."""
    chosen = [m for m in must if m in candidates][:k]
    pool = [c for c in candidates if c not in chosen]
    if not chosen and pool:
        # start from the candidate least similar to everyone else on average
        avg = {c: np.mean([sim[(c, o)] for o in candidates if o != c]) for c in pool}
        first = min(avg, key=avg.get)
        chosen.append(first)
        pool.remove(first)
    while len(chosen) < k and pool:
        best = min(pool, key=lambda c: max(sim[(c, s)] for s in chosen))
        chosen.append(best)
        pool.remove(best)
    return chosen

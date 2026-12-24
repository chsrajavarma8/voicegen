"""Audio processing: joining, pauses, pitch, volume, loudness and clipping protection."""

from __future__ import annotations

from math import gcd

import numpy as np

PEAK_CEILING = 0.891  # -1 dBFS true-ish peak ceiling


def to_mono_float(audio: np.ndarray) -> np.ndarray:
    a = np.asarray(audio)
    if a.dtype.kind in "iu":
        a = a.astype(np.float32) / float(np.iinfo(a.dtype).max)
    a = a.astype(np.float32)
    if a.ndim == 2:
        # soundfile layout (frames, channels); also accept (channels, frames)
        a = a.mean(axis=1) if a.shape[0] >= a.shape[1] else a.mean(axis=0)
    return a


def resample(audio: np.ndarray, sr: int, target: int) -> np.ndarray:
    if sr == target or len(audio) == 0:
        return audio.astype(np.float32)
    from scipy.signal import resample_poly

    g = gcd(sr, target)
    return resample_poly(audio, target // g, sr // g).astype(np.float32)


def silence(seconds: float, sr: int) -> np.ndarray:
    return np.zeros(max(0, int(round(seconds * sr))), dtype=np.float32)


def fade(audio: np.ndarray, sr: int, ms: float = 8.0) -> np.ndarray:
    """Short fade in/out to avoid clicks at segment joins."""
    n = min(len(audio) // 2, int(sr * ms / 1000))
    if n <= 0:
        return audio
    a = audio.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    a[:n] *= ramp
    a[-n:] *= ramp[::-1]
    return a


def trim_edges(audio: np.ndarray, sr: int, threshold_db: float = -45.0, keep_ms: float = 40.0) -> np.ndarray:
    """Trim leading/trailing near-silence (keeps a small margin)."""
    if len(audio) == 0:
        return audio
    frame = max(1, int(sr * 0.01))
    n = len(audio) // frame
    if n == 0:
        return audio
    frames = audio[: n * frame].reshape(n, frame)
    rms = np.sqrt((frames**2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms / (np.max(rms) + 1e-12) + 1e-12)
    voiced = np.where(db > threshold_db)[0]
    if len(voiced) == 0:
        return audio[:0]
    keep = int(sr * keep_ms / 1000)
    start = max(0, voiced[0] * frame - keep)
    end = min(len(audio), (voiced[-1] + 1) * frame + keep)
    return audio[start:end]


def pitch_shift(audio: np.ndarray, sr: int, semitones: float) -> np.ndarray:
    """Pitch change in semitones without changing duration (user setting, not voice creation)."""
    if abs(semitones) < 1e-3 or len(audio) < 2048:
        return audio
    import librosa

    return librosa.effects.pitch_shift(audio.astype(np.float32), sr=sr, n_steps=float(semitones)).astype(np.float32)


def time_stretch(audio: np.ndarray, rate: float) -> np.ndarray:
    """Tempo change without pitch change (used for engines without a native speed control)."""
    if abs(rate - 1.0) < 1e-3 or len(audio) < 2048:
        return audio
    import librosa

    return librosa.effects.time_stretch(audio.astype(np.float32), rate=float(rate)).astype(np.float32)


def peak_normalize(audio: np.ndarray, target: float = PEAK_CEILING) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak < 1e-6:
        return audio
    return (audio * (target / peak)).astype(np.float32)


def loudness_normalize(audio: np.ndarray, sr: int, target_lufs: float = -18.0) -> np.ndarray:
    """Integrated-loudness normalisation (ITU-R BS.1770 via pyloudnorm), then peak safety."""
    if len(audio) < int(0.4 * sr):
        return peak_normalize(audio, 0.7)
    import pyloudnorm as pyln

    meter = pyln.Meter(sr)
    lufs = meter.integrated_loudness(audio.astype(np.float64))
    if not np.isfinite(lufs):
        return audio
    gain = 10 ** ((target_lufs - lufs) / 20)
    return (audio * gain).astype(np.float32)


def soft_limit(audio: np.ndarray, sr: int, ceiling: float = PEAK_CEILING, window_ms: float = 5.0) -> np.ndarray:
    """Prevent clipping with a smooth look-around limiter. Guarantees |x| <= ceiling.

    gain_needed[i] = min(1, ceiling/|x[i]|). A minimum filter of width 2w+1
    followed by a box average of width w+1 gives a smooth gain that is, at every
    sample, <= gain_needed (each averaged value's min-window covers that sample),
    so no sample exceeds the ceiling and there are no hard-clipping edges.
    """
    if len(audio) == 0:
        return audio
    a = audio.astype(np.float32)
    mag = np.abs(a)
    if mag.max() <= ceiling:
        return a
    from scipy.ndimage import minimum_filter1d, uniform_filter1d

    gain_needed = np.minimum(1.0, ceiling / np.maximum(mag, 1e-9)).astype(np.float32)
    w = max(1, int(sr * window_ms / 1000))
    g = minimum_filter1d(gain_needed, size=2 * w + 1, mode="nearest")
    g = uniform_filter1d(g, size=w + 1, mode="nearest")
    out = a * np.minimum(g, gain_needed)
    np.clip(out, -ceiling, ceiling, out=out)
    return out.astype(np.float32)


def apply_volume(audio: np.ndarray, volume: float) -> np.ndarray:
    return (audio * float(volume)).astype(np.float32)


def join_segments(segments: list[tuple[np.ndarray, float]], sr: int) -> np.ndarray:
    """Join (audio, pause_after_seconds) pairs with click-free fades."""
    parts: list[np.ndarray] = []
    for audio, pause in segments:
        if len(audio):
            parts.append(fade(audio, sr))
        if pause > 0:
            parts.append(silence(pause, sr))
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(parts).astype(np.float32)


def stats(audio: np.ndarray, sr: int) -> dict:
    if len(audio) == 0:
        return {"duration_s": 0.0, "peak": 0.0, "rms_db": -120.0, "clipped_samples": 0}
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    return {
        "duration_s": round(len(audio) / sr, 3),
        "peak": round(peak, 4),
        "rms_db": round(20 * np.log10(rms + 1e-12), 2),
        "clipped_samples": int(np.sum(np.abs(audio) >= 0.999)),
    }


def _shelf_sos(sr: int, freq: float, gain_db: float, kind: str) -> np.ndarray:
    """RBJ audio-EQ-cookbook shelving biquad (slope 1) as a second-order section."""
    a = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * freq / sr
    cos, sin = np.cos(w0), np.sin(w0)
    alpha = sin / 2 * np.sqrt(2)
    sq = 2 * np.sqrt(a) * alpha
    if kind == "low":
        b0 = a * ((a + 1) - (a - 1) * cos + sq)
        b1 = 2 * a * ((a - 1) - (a + 1) * cos)
        b2 = a * ((a + 1) - (a - 1) * cos - sq)
        a0 = (a + 1) + (a - 1) * cos + sq
        a1 = -2 * ((a - 1) + (a + 1) * cos)
        a2 = (a + 1) + (a - 1) * cos - sq
    else:
        b0 = a * ((a + 1) + (a - 1) * cos + sq)
        b1 = -2 * a * ((a - 1) + (a + 1) * cos)
        b2 = a * ((a + 1) + (a - 1) * cos - sq)
        a0 = (a + 1) - (a - 1) * cos + sq
        a1 = 2 * ((a - 1) - (a + 1) * cos)
        a2 = (a + 1) - (a - 1) * cos - sq
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def tone_eq(audio: np.ndarray, sr: int, bass_db: float = 0.0, treble_db: float = 0.0) -> np.ndarray:
    """Tone control: low shelf at 250 Hz (warmth/body) and high shelf at 3.5 kHz (brightness/clarity)."""
    if len(audio) == 0 or (abs(bass_db) < 0.05 and abs(treble_db) < 0.05):
        return audio
    from scipy.signal import sosfilt

    x = audio.astype(np.float64)
    if abs(bass_db) >= 0.05:
        x = sosfilt(_shelf_sos(sr, 250.0, bass_db, "low"), x)
    if abs(treble_db) >= 0.05:
        x = sosfilt(_shelf_sos(sr, min(3500.0, sr * 0.4), treble_db, "high"), x)
    return x.astype(np.float32)


def timbre_ratio(semitones: float) -> float:
    return float(2 ** (semitones / 12.0))


def timbre_resample(audio: np.ndarray, semitones: float) -> np.ndarray:
    """Second half of the voice-depth effect.

    The engine first synthesises the speech ``ratio`` times longer (length_scale * ratio); resampling it back
    to the original duration then raises (or lowers) pitch *and* vocal-tract resonances together, like a
    smaller (or larger) speaker. No phase-vocoder artefacts, because no time-stretching happens here.
    """
    if abs(semitones) < 1e-3 or len(audio) == 0:
        return audio
    from scipy.signal import resample_poly

    r = timbre_ratio(semitones)
    up, down = 1000, int(round(1000 * r))
    return resample_poly(audio, up, down).astype(np.float32)

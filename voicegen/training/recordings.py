"""Recording intake: quality checks and preprocessing. Originals are never modified.

Pipeline per file: decode -> mono -> measure (duration, level, clipping, noise
floor, SNR) -> trim edge silence -> denoise ONLY if the estimated SNR is low ->
loudness-normalise -> limit -> resample -> write a new WAV in data/processed/
plus a JSON report.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from ..audio import processing as ap
from ..audio.io import SUPPORTED_INPUT, load_audio
from ..config import get_settings

TARGET_SR = 24000
MIN_SECONDS = 3.0
REF_RECOMMENDED = (6.0, 30.0)
DENOISE_BELOW_SNR_DB = 20.0


@dataclass
class Check:
    name: str
    ok: bool
    level: str  # "ok" | "warning" | "error"
    message: str


def recording_id(path: Path) -> str:
    h = hashlib.sha1(usedforsecurity=False)  # an identifier, not a security hash
    h.update(str(Path(path).resolve()).encode("utf-8"))
    h.update(str(Path(path).stat().st_size).encode())
    return h.hexdigest()[:16]


def _frame_db(audio: np.ndarray, sr: int, frame_s: float = 0.02) -> np.ndarray:
    n = int(sr * frame_s)
    k = len(audio) // n
    if k == 0:
        return np.array([-120.0])
    fr = audio[: k * n].reshape(k, n)
    return 20 * np.log10(np.sqrt((fr**2).mean(axis=1)) + 1e-9)


def measure(audio: np.ndarray, sr: int) -> dict:
    db = _frame_db(audio, sr)
    noise = float(np.percentile(db, 10))
    speech = float(np.percentile(db, 90))
    voiced = db > (noise + 10)
    return {
        "duration_s": round(len(audio) / sr, 3),
        "sample_rate": sr,
        "peak": round(float(np.max(np.abs(audio))) if len(audio) else 0.0, 4),
        "clipping_ratio": round(float(np.mean(np.abs(audio) >= 0.999)) if len(audio) else 0.0, 6),
        "noise_floor_db": round(noise, 1),
        "speech_level_db": round(speech, 1),
        "snr_db_estimate": round(speech - noise, 1),
        "speech_ratio": round(float(voiced.mean()), 3),
    }


def checks_for(m: dict) -> list[Check]:
    c: list[Check] = []
    d = m["duration_s"]
    if d < MIN_SECONDS:
        c.append(
            Check("duration", False, "error", f"Too short ({d:.1f} s). Need at least {MIN_SECONDS:.0f} s of speech.")
        )
    elif not REF_RECOMMENDED[0] <= d <= REF_RECOMMENDED[1]:
        c.append(
            Check(
                "duration",
                True,
                "warning",
                f"{d:.1f} s. {REF_RECOMMENDED[0]:.0f}–{REF_RECOMMENDED[1]:.0f} s works best as a reference; "
                "longer files are trimmed to the best 20 s for voice creation.",
            )
        )
    else:
        c.append(Check("duration", True, "ok", f"{d:.1f} s"))
    if m["sample_rate"] < 16000:
        c.append(
            Check("sample_rate", True, "warning", f"Low sample rate ({m['sample_rate']} Hz); quality will be limited.")
        )
    else:
        c.append(Check("sample_rate", True, "ok", f"{m['sample_rate']} Hz"))
    if m["clipping_ratio"] > 0.001:
        c.append(
            Check(
                "clipping",
                True,
                "warning",
                f"{m['clipping_ratio'] * 100:.2f}% of samples are clipped; re-record at a lower input level if possible.",
            )
        )
    else:
        c.append(Check("clipping", True, "ok", "No significant clipping"))
    if m["speech_level_db"] < -45:
        c.append(Check("level", False, "error", "Recording is almost silent."))
    elif m["speech_level_db"] < -35:
        c.append(Check("level", True, "warning", "Very quiet recording; it will be amplified."))
    else:
        c.append(Check("level", True, "ok", f"Speech level {m['speech_level_db']} dBFS"))
    snr = m["snr_db_estimate"]
    if snr < 10:
        c.append(
            Check(
                "noise",
                True,
                "warning",
                f"Very noisy (SNR ≈ {snr} dB). Noise reduction will be applied; results may be poor.",
            )
        )
    elif snr < DENOISE_BELOW_SNR_DB:
        c.append(
            Check(
                "noise",
                True,
                "warning",
                f"Some background noise (SNR ≈ {snr} dB); light noise reduction will be applied.",
            )
        )
    else:
        c.append(Check("noise", True, "ok", f"Clean (SNR ≈ {snr} dB); no noise reduction needed."))
    if m["speech_ratio"] < 0.3:
        c.append(Check("speech", True, "warning", "Mostly silence or non-speech."))
    return c


def _best_window(audio: np.ndarray, sr: int, seconds: float = 20.0) -> np.ndarray:
    """Pick the loudest-speech window of `seconds` (for over-long references)."""
    n = int(seconds * sr)
    if len(audio) <= n:
        return audio
    hop = sr // 2
    energy = np.convolve(audio**2, np.ones(n, dtype=np.float32), mode="valid")[::hop]
    start = int(np.argmax(energy)) * hop
    return audio[start : start + n]


def process_file(src: Path, gender: str, out_dir: Path | None = None, for_reference: bool = True) -> dict:
    """Process one file. Writes <id>.wav and <id>.report.json; returns the report."""
    src = Path(src)
    if src.suffix.lower() not in SUPPORTED_INPUT:
        raise ValueError(f"Unsupported format {src.suffix}. Use: {', '.join(sorted(SUPPORTED_INPUT))}")
    out_dir = Path(out_dir or get_settings().processed_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    before_stat = src.stat()
    audio, sr = load_audio(src)
    m_in = measure(audio, sr)
    checks = checks_for(m_in)
    steps: list[str] = [f"decoded {src.suffix.lower()} ({sr} Hz) to mono float"]
    usable = all(ch.ok for ch in checks)
    rid = recording_id(src)
    report = {
        "id": rid,
        "source": str(src),
        "gender": gender,
        "input": m_in,
        "checks": [ch.__dict__ for ch in checks],
        "steps": steps,
        "usable": usable,
        "output": None,
    }
    if usable:
        a = ap.trim_edges(audio, sr, threshold_db=-40.0, keep_ms=150)
        steps.append(f"trimmed edge silence ({m_in['duration_s']:.2f} s -> {len(a) / sr:.2f} s)")
        if m_in["snr_db_estimate"] < DENOISE_BELOW_SNR_DB:
            import noisereduce as nr

            prop = 0.9 if m_in["snr_db_estimate"] < 10 else 0.6
            a = nr.reduce_noise(y=a, sr=sr, stationary=True, prop_decrease=prop).astype(np.float32)
            steps.append(
                f"noise reduction (stationary, prop_decrease={prop}) because SNR ≈ {m_in['snr_db_estimate']} dB"
            )
        else:
            steps.append("noise reduction skipped (recording is clean)")
        if for_reference and len(a) / sr > 20.0:
            a = _best_window(a, sr, 20.0)
            steps.append("selected the best 20 s window for the reference")
        a = ap.resample(a, sr, TARGET_SR)
        steps.append(f"resampled to {TARGET_SR} Hz")
        a = ap.loudness_normalize(a, TARGET_SR, -20.0)
        a = ap.soft_limit(a, TARGET_SR)
        steps.append("loudness normalised to -20 LUFS, peak-limited to -1 dBFS")
        out = out_dir / f"{rid}.wav"
        sf.write(str(out), a, TARGET_SR, subtype="PCM_16")
        report["output"] = {"path": str(out), **measure(a, TARGET_SR)}
    after_stat = src.stat()
    report["original_unchanged"] = (
        before_stat.st_size == after_stat.st_size and before_stat.st_mtime_ns == after_stat.st_mtime_ns
    )
    (out_dir / f"{rid}.report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def scan_input(input_dir: Path | None = None) -> list[dict]:
    """List recordings in input/male and input/female. Empty folders are fine."""
    input_dir = Path(input_dir or get_settings().input_dir)
    out = []
    for gender in ("male", "female"):
        d = input_dir / gender
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if f.is_file() and f.suffix.lower() in SUPPORTED_INPUT:
                out.append(
                    {
                        "path": str(f),
                        "name": f.name,
                        "gender": gender,
                        "size_bytes": f.stat().st_size,
                        "id": recording_id(f),
                    }
                )
    return out

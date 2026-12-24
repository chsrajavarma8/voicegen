"""Piper (VITS) fine-tuning on your own recordings – separate from inference.

Dataset layout (one speaker per run):
    input/<male|female>/<clip>.wav|mp3|flac|m4a|ogg
    input/<male|female>/metadata.csv      lines: "<clip file name>|<exact transcript>"

Training only starts when the user presses Start. It runs `python -m piper_tts.train fit`
in a subprocess (so a crash never takes the app down), warm-started from the
public Telugu Piper checkpoint (te_IN maya medium), and streams its log.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from ..audio import processing as ap
from ..audio.io import SUPPORTED_INPUT, load_audio
from ..config import ROOT, get_settings
from ..hardware import detect
from ..text import normalize, validate_text

CKPT_REV = "bcaab0ac11eeae422d699b123bf1d5793394e91d"
BASE_CKPT = {
    "rel_path": "training/te_IN-maya-medium-epoch=3277-step=839202.ckpt",
    "url": f"https://huggingface.co/datasets/rhasspy/piper-checkpoints/resolve/{CKPT_REV}/te/te_IN/maya/medium/"
    "epoch%3D3277-step%3D839202.ckpt",
    "size": 845888150,
    "sha256": "cb5cf7a29c9d1473d38c283eb8cc480b67a9f0a17e971c4487d37a3d86da8bd4",
    "license": "MIT (rhasspy/piper-checkpoints); trained on IIT Madras Indic TTS data (custom license)",
}

MIN_CLIPS = 50
MIN_MINUTES = 10.0
RECOMMENDED_MINUTES = 30.0
CLIP_RANGE_S = (1.0, 15.0)
SAMPLE_RATE = 22050


def _read_metadata(folder: Path) -> tuple[dict[str, str], list[str]]:
    meta = folder / "metadata.csv"
    problems: list[str] = []
    rows: dict[str, str] = {}
    if not meta.exists():
        return rows, [
            f"Missing {meta.relative_to(ROOT) if meta.is_relative_to(ROOT) else meta}: "
            "add one line per clip: <file name>|<exact transcript>"
        ]
    with open(meta, encoding="utf-8-sig", newline="") as f:
        for n, row in enumerate(csv.reader(f, delimiter="|"), 1):
            if not row or not row[0].strip():
                continue
            if len(row) < 2 or not row[1].strip():
                problems.append(f"metadata.csv line {n}: missing transcript")
                continue
            name = row[0].strip()
            if name in rows:
                problems.append(f"metadata.csv line {n}: duplicate entry for {name}")
            rows[name] = row[-1].strip()
    return rows, problems


def check_dataset(gender: str, language: str = "te") -> dict:
    s = get_settings()
    folder = s.input_dir / gender
    files = (
        sorted(f for f in folder.glob("*") if f.is_file() and f.suffix.lower() in SUPPORTED_INPUT)
        if folder.is_dir()
        else []
    )
    meta, problems = _read_metadata(folder) if folder.is_dir() else ({}, [f"Folder {folder} does not exist"])
    clips, errors, warnings = [], [], []
    total = 0.0
    for f in files:
        key = f.name if f.name in meta else f.stem if f.stem in meta else None
        if key is None:
            warnings.append(f"{f.name}: no transcript in metadata.csv – skipped")
            continue
        try:
            if f.suffix.lower() == ".m4a":
                a, a_sr = load_audio(f)
                dur = len(a) / a_sr
            else:
                dur = sf.info(str(f)).duration
        except Exception as e:  # noqa: BLE001
            warnings.append(f"{f.name}: unreadable ({e}) – skipped")
            continue
        if not CLIP_RANGE_S[0] <= dur <= CLIP_RANGE_S[1]:
            warnings.append(f"{f.name}: {dur:.1f} s is outside {CLIP_RANGE_S[0]:.0f}–{CLIP_RANGE_S[1]:.0f} s – skipped")
            continue
        v = validate_text(meta[key], language, [language, "en"])
        if not v.ok:
            warnings.append(f"{f.name}: transcript problem: {' '.join(v.errors)} – skipped")
            continue
        clips.append({"file": str(f), "text": meta[key], "duration_s": round(dur, 2)})
        total += dur
    missing_audio = [
        k
        for k in meta
        if not (folder / k).exists() and not any((folder / f"{k}{ext}").exists() for ext in SUPPORTED_INPUT)
    ]
    if missing_audio:
        warnings.append(f"{len(missing_audio)} transcript(s) have no matching audio file")
    minutes = total / 60
    if not files:
        errors.append(f"No recordings in input/{gender}. That's fine for using the app – training just needs data.")
    if len(clips) < MIN_CLIPS:
        errors.append(f"{len(clips)} usable clips; fine-tuning needs at least {MIN_CLIPS}.")
    if minutes < MIN_MINUTES:
        errors.append(f"{minutes:.1f} minutes of usable audio; fine-tuning needs at least {MIN_MINUTES:.0f}.")
    elif minutes < RECOMMENDED_MINUTES:
        warnings.append(f"{minutes:.1f} minutes: works, but {RECOMMENDED_MINUTES:.0f}+ minutes gives better results.")
    errors = problems + errors if any("Missing" in p or "does not exist" in p for p in problems) else errors
    warnings = [p for p in problems if "Missing" not in p and "does not exist" not in p] + warnings
    return {
        "gender": gender,
        "language": language,
        "files_found": len(files),
        "transcripts": len(meta),
        "usable_clips": len(clips),
        "usable_minutes": round(minutes, 2),
        "errors": errors,
        "warnings": warnings[:100],
        "clips": clips,
        "ok": not errors,
    }


def dependency_status() -> dict:
    mods = {m: importlib.util.find_spec(m) is not None for m in ("torch", "lightning")}
    mono = False
    try:
        mono = importlib.util.find_spec("piper_tts.train.vits.monotonic_align.core") is not None
    except (ImportError, ValueError):
        mono = False
    ckpt = get_settings().models_dir / BASE_CKPT["rel_path"]
    return {**mods, "monotonic_align_built": mono, "base_checkpoint": ckpt.exists(), "base_checkpoint_path": str(ckpt)}


def readiness(gender: str) -> dict:
    hw = detect()
    caps = hw["capabilities"]
    deps = dependency_status()
    ds = check_dataset(gender)
    reasons: list[str] = []
    if not caps["piper_finetune"]:
        reasons.append(caps["piper_finetune_reason"])
    missing = [k for k in ("torch", "lightning", "monotonic_align_built", "base_checkpoint") if not deps[k]]
    if missing:
        reasons.append(
            "Training components are not installed (" + ", ".join(missing) + "). Run: python setup.py --with-training"
        )
    reasons += ds["errors"]
    return {
        "can_start": not reasons,
        "reasons": reasons,
        "hardware": {k: hw[k] for k in ("cpu", "ram_total_gb", "nvidia_gpus", "cuda_available")},
        "dependencies": deps,
        "dataset": ds,
    }


def prepare_dataset(ds: dict, run_dir: Path) -> Path:
    wavs = run_dir / "wavs"
    wavs.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, clip in enumerate(ds["clips"]):
        audio, sr = load_audio(Path(clip["file"]))
        a = ap.trim_edges(audio, sr, threshold_db=-40.0, keep_ms=100)
        a = ap.resample(a, sr, SAMPLE_RATE)
        a = ap.soft_limit(ap.loudness_normalize(a, SAMPLE_RATE, -20.0), SAMPLE_RATE)
        name = f"clip_{i:05d}.wav"
        sf.write(str(wavs / name), a, SAMPLE_RATE, subtype="PCM_16")
        lines.append(f"{name}|{normalize(clip['text'], ds['language'])}")
    csv_path = run_dir / "metadata.csv"
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path


def build_command(run_dir: Path, csv_path: Path, voice_name: str, epochs: int, batch_size: int) -> list[str]:
    ckpt = get_settings().models_dir / BASE_CKPT["rel_path"]
    return [
        sys.executable,
        "-m",
        "piper_tts.train",
        "fit",
        "--data.voice_name",
        voice_name,
        "--data.csv_path",
        str(csv_path),
        "--data.audio_dir",
        str(run_dir / "wavs"),
        "--model.sample_rate",
        str(SAMPLE_RATE),
        "--data.espeak_voice",
        "te",
        "--data.cache_dir",
        str(run_dir / "cache"),
        "--data.config_path",
        str(run_dir / f"{voice_name}.onnx.json"),
        "--data.batch_size",
        str(batch_size),
        "--model.warmstart_ckpt",
        str(ckpt),
        "--trainer.max_epochs",
        str(epochs),
        "--trainer.accelerator",
        "gpu",
        "--trainer.devices",
        "1",
        "--trainer.default_root_dir",
        str(run_dir),
    ]


def list_checkpoints(run_dir: Path) -> list[dict]:
    return [
        {"path": str(p), "name": p.name, "size_bytes": p.stat().st_size, "modified": p.stat().st_mtime}
        for p in sorted(run_dir.rglob("*.ckpt"), key=lambda p: p.stat().st_mtime)
    ]


_EPOCH_RE = re.compile(r"Epoch (\d+)")


def run_training(job, run_id: str, gender: str, voice_name: str, epochs: int, batch_size: int, on_update=None) -> dict:
    """Job body. Re-checks readiness, prepares data, runs the trainer subprocess."""
    ready = readiness(gender)
    if not ready["can_start"]:
        raise RuntimeError("Cannot start training: " + " ".join(ready["reasons"]))
    run_dir = get_settings().training_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "train.log"
    job.message = "Preparing dataset"
    csv_path = prepare_dataset(ready["dataset"], run_dir)
    cmd = build_command(run_dir, csv_path, voice_name, epochs, batch_size)
    (run_dir / "command.json").write_text(json.dumps(cmd, indent=1), encoding="utf-8")
    job.message = "Training"
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            cwd=str(run_dir),
        )
        assert proc.stdout is not None
        last_ckpt_check = 0.0
        for line in proc.stdout:
            log.write(line)
            log.flush()
            job.log_lines.append(line.rstrip())
            if len(job.log_lines) > 2000:
                del job.log_lines[:1000]
            m = _EPOCH_RE.search(line)
            if m:
                job.progress = min(0.99, (int(m.group(1)) + 1) / max(1, epochs))
                job.message = f"Epoch {m.group(1)}/{epochs}"
            if time.time() - last_ckpt_check > 30 and on_update:
                on_update(list_checkpoints(run_dir))
                last_ckpt_check = time.time()
            if job.cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
        code = proc.wait()
    ckpts = list_checkpoints(run_dir)
    if on_update:
        on_update(ckpts)
    if job.cancel_event.is_set():
        return {"run_dir": str(run_dir), "checkpoints": ckpts, "cancelled": True}
    if code != 0:
        raise RuntimeError(f"Trainer exited with code {code}. See {log_path}")
    return {"run_dir": str(run_dir), "checkpoints": ckpts, "log": str(log_path)}


def make_dataset_template(gender: str) -> Path:
    """Create an empty metadata.csv template if none exists (never overwrites)."""
    folder = get_settings().input_dir / gender
    folder.mkdir(parents=True, exist_ok=True)
    meta = folder / "metadata.csv"
    if not meta.exists():
        meta.write_text("", encoding="utf-8")
    return meta


def summarize_durations(clips: list[dict]) -> dict:
    d = np.array([c["duration_s"] for c in clips]) if clips else np.array([0.0])
    return {"min_s": float(d.min()), "max_s": float(d.max()), "mean_s": float(d.mean())}

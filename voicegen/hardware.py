"""Hardware detection: CPU, RAM, disk, NVIDIA GPU and CUDA, with plain-language warnings."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
from functools import lru_cache

import psutil

from .config import get_settings


def _nvidia_smi() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            try:
                vram = round(float(parts[1]) / 1024, 1)
            except ValueError:
                vram = None
            gpus.append({"name": parts[0], "vram_gb": vram, "driver": parts[2]})
    return gpus


def _torch_cuda() -> dict:
    if importlib.util.find_spec("torch") is None:
        return {"torch_installed": False, "cuda_available": False, "cuda_version": None}
    try:
        import torch

        return {
            "torch_installed": True,
            "torch_version": torch.__version__,
            "cuda_available": bool(torch.cuda.is_available()),
            "cuda_version": torch.version.cuda,
        }
    except Exception as e:  # noqa: BLE001
        return {"torch_installed": True, "cuda_available": False, "cuda_version": None, "error": str(e)}


@lru_cache
def detect() -> dict:
    s = get_settings()
    vm = psutil.virtual_memory()
    du = shutil.disk_usage(s.models_dir)
    cpu_name = platform.processor() or platform.machine()
    if platform.system() == "Windows":
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout.strip()
            cpu_name = out or cpu_name
        except (subprocess.SubprocessError, OSError):
            pass
    elif platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu_name = line.split(":", 1)[1].strip()
                        break
        except OSError:
            pass
    gpus = _nvidia_smi()
    torch_info = _torch_cuda()
    import onnxruntime

    info = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "cpu": cpu_name,
        "cpu_cores_physical": psutil.cpu_count(logical=False),
        "cpu_threads": psutil.cpu_count(logical=True) or os.cpu_count(),
        "ram_total_gb": round(vm.total / 1024**3, 1),
        "ram_available_gb": round(vm.available / 1024**3, 1),
        "disk_free_gb": round(du.free / 1024**3, 1),
        "nvidia_gpus": gpus,
        "onnxruntime": onnxruntime.__version__,
        "onnx_providers": onnxruntime.get_available_providers(),
        **torch_info,
    }
    info["warnings"] = warnings_for(info)
    info["capabilities"] = capabilities(info)
    return info


def warnings_for(info: dict) -> list[str]:
    w = []
    if info["ram_total_gb"] < 4:
        w.append("Less than 4 GB RAM: even the small Piper voices may be slow; close other apps.")
    elif info["ram_total_gb"] < 8:
        w.append("Less than 8 GB RAM: optional engines (Indic Parler-TTS, OmniVoice) are not recommended.")
    if (info["cpu_threads"] or 1) < 4:
        w.append("Fewer than 4 CPU threads: generation will be slower than real time for long texts.")
    if info["disk_free_gb"] < 2:
        w.append("Less than 2 GB free disk space: model downloads and exports may fail.")
    if not info["nvidia_gpus"]:
        w.append(
            "No NVIDIA GPU detected: built-in voices run fine on CPU; fine-tuning (Training page) "
            "and the optional large engines will be very slow or unavailable."
        )
    elif not info.get("cuda_available") and info.get("torch_installed"):
        w.append("NVIDIA GPU found but PyTorch cannot use CUDA. Install a CUDA build of PyTorch for GPU speed.")
    return w


def capabilities(info: dict) -> dict:
    vram = max((g["vram_gb"] or 0 for g in info["nvidia_gpus"]), default=0)
    cuda = bool(info.get("cuda_available"))
    return {
        "piper_inference": True,
        "parler_inference": info["ram_total_gb"] >= 8,
        "omnivoice_inference": info["ram_total_gb"] >= 8,
        "piper_finetune": cuda and vram >= 6,
        "piper_finetune_reason": (
            "OK"
            if cuda and vram >= 6
            else "Fine-tuning Piper (VITS) needs an NVIDIA GPU with at least 6 GB VRAM and a CUDA build of PyTorch. "
            + (
                "No NVIDIA GPU was detected on this computer."
                if not info["nvidia_gpus"]
                else f"Detected {vram} GB VRAM."
                if vram < 6
                else "PyTorch with CUDA is not installed (run: python setup.py --with-training)."
            )
        ),
    }

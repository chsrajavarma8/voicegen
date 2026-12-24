"""VoiceGen installer.

    python setup.py                    core install: venv + packages + 10 voices (~350 MB)
    python setup.py --with-hindi       + Piper Hindi voices
    python setup.py --with-parler      + Indic Parler-TTS (needs Hugging Face login, ~4 GB + PyTorch)
    python setup.py --with-omnivoice   + OmniVoice for voices from your recordings (non-commercial, ~3.3 GB + PyTorch)
    python setup.py --with-training    + Piper fine-tuning components (NVIDIA GPU needed to actually train)
    python setup.py --with-asr         + Whisper base.en and test tools (for the English intelligibility check)
    python setup.py --check            verify checksums of downloaded models, change nothing

Downloads resume after interruption and every file is checksum-verified.
This is a plain script (not a setuptools file); it only uses the standard library.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
SUPPORTED = [(3, 12), (3, 11), (3, 10)]
IS_WIN = platform.system() == "Windows"

sys.path.insert(0, str(ROOT))
from voicegen.models.downloader import download, is_valid  # noqa: E402  (stdlib only)
from voicegen.models.registry import PACKAGES, ModelFile  # noqa: E402

WHISPER_REV = "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
WHISPER_FILES = [
    ModelFile(
        "asr/base.en/config.json",
        f"https://huggingface.co/Systran/faster-whisper-base.en/resolve/{WHISPER_REV}/config.json",
        2227,
        "f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb",
    ),
    ModelFile(
        "asr/base.en/model.bin",
        f"https://huggingface.co/Systran/faster-whisper-base.en/resolve/{WHISPER_REV}/model.bin",
        145216508,
        "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
    ),
    ModelFile(
        "asr/base.en/tokenizer.json",
        f"https://huggingface.co/Systran/faster-whisper-base.en/resolve/{WHISPER_REV}/tokenizer.json",
        2128466,
        "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    ),
    ModelFile(
        "asr/base.en/vocabulary.txt",
        f"https://huggingface.co/Systran/faster-whisper-base.en/resolve/{WHISPER_REV}/vocabulary.txt",
        422309,
        "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
    ),
]


def say(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")


def run(cmd: list[str], **kw) -> None:
    print("   $", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def find_python() -> list[str]:
    """A command that runs a supported Python (3.10–3.12)."""
    if sys.version_info[:2] in SUPPORTED:
        return [sys.executable]
    if IS_WIN and shutil.which("py"):
        for major, minor in SUPPORTED:
            r = subprocess.run(["py", f"-{major}.{minor}", "-c", "import sys"], capture_output=True)
            if r.returncode == 0:
                return ["py", f"-{major}.{minor}"]
    for major, minor in SUPPORTED:
        exe = shutil.which(f"python{major}.{minor}")
        if exe:
            return [exe]
    print(
        f"WARNING: Python {platform.python_version()} is not in the tested range (3.10–3.12). "
        "Trying anyway; if package installation fails, install Python 3.12 from python.org."
    )
    return [sys.executable]


def ensure_venv() -> None:
    if venv_python().exists():
        return
    py = find_python()
    say(f"Creating virtual environment in {VENV} with {' '.join(py)}")
    run([*py, "-m", "venv", str(VENV)])
    run([venv_python(), "-m", "pip", "install", "--upgrade", "pip"])


def pip(*args: str) -> None:
    run([venv_python(), "-m", "pip", "install", "--disable-pip-version-check", *args])


def progress_printer(name: str):
    last = [-1]

    def cb(done: int, total: int) -> None:
        pct = int(done * 100 / total) if total else 100
        if pct != last[0] and (pct % 5 == 0 or pct == 100):
            last[0] = pct
            print(f"\r   {name}: {pct:3d}% ({done / 1e6:.1f}/{total / 1e6:.1f} MB)", end="", flush=True)
            if pct == 100:
                print()

    return cb


def fetch(files, models_dir: Path) -> None:
    for f in files:
        dest = models_dir / f.rel_path
        download(f.url, dest, f.size, f.checksum, f.algo, progress=progress_printer(dest.name))


def check(models_dir: Path) -> int:
    say("Verifying downloaded files")
    bad = 0
    for pkg in PACKAGES.values():
        for f in pkg.files:
            p = models_dir / f.rel_path
            if not p.exists():
                state = "missing" if pkg.group == "core" else "not installed (optional)"
                bad += pkg.group == "core"
            else:
                ok = is_valid(p, f.size, f.checksum, f.algo)
                state = "OK" if ok else "CHECKSUM MISMATCH"
                bad += not ok
            print(f"   {f.rel_path}: {state}")
    print("All core files OK." if not bad else f"{bad} problem(s). Re-run: python setup.py")
    return 1 if bad else 0


def has_nvidia() -> bool:
    return shutil.which("nvidia-smi") is not None


def install_torch(with_audio: bool = False) -> None:
    pkgs = ["torch"] + (["torchaudio"] if with_audio else [])
    if has_nvidia():
        say("NVIDIA GPU found: installing PyTorch with CUDA 12.8")
        pip(*pkgs, "--index-url", "https://download.pytorch.org/whl/cu128")
    else:
        say("No NVIDIA GPU: installing CPU-only PyTorch")
        pip(*pkgs, "--index-url", "https://download.pytorch.org/whl/cpu")


def hf_snapshot(repo: str, models_dir: Path, token: str | None) -> None:
    code = (
        "import sys; from huggingface_hub import snapshot_download\n"
        "p = snapshot_download(sys.argv[1], local_dir=sys.argv[2], token=(sys.argv[3] or None))\n"
        "print('downloaded to', p)\n"
    )
    local = models_dir / "hf" / repo.replace("/", "--")
    local.mkdir(parents=True, exist_ok=True)
    # huggingface_hub resumes interrupted downloads and verifies file hashes itself.
    run([venv_python(), "-c", code, repo, str(local), token or ""])
    (local / ".complete").write_text("ok", encoding="utf-8")


def hf_token() -> str | None:
    tok = os.environ.get("VOICEGEN_HF_TOKEN") or os.environ.get("HF_TOKEN")
    env = ROOT / ".env"
    if not tok and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("VOICEGEN_HF_TOKEN=") and line.split("=", 1)[1].strip():
                tok = line.split("=", 1)[1].strip()
    return tok


def build_frontend(force: bool) -> None:
    fe = ROOT / "frontend"
    dist = fe / "dist" / "index.html"
    npm = shutil.which("npm")
    if dist.exists() and not force:
        print("   Frontend already built (frontend/dist). Use --rebuild-frontend to rebuild.")
        return
    if not npm:
        if dist.exists():
            print("   Node.js not found; using the prebuilt frontend in frontend/dist.")
            return
        print(
            "   WARNING: Node.js (npm) not found and no prebuilt frontend. Install Node.js 20+ from nodejs.org "
            "and run: python setup.py --rebuild-frontend. The API still works at /docs."
        )
        return
    say("Building the web interface")
    run([npm, "ci" if (fe / "package-lock.json").exists() else "install", "--no-fund", "--no-audit"], cwd=fe)
    run([npm, "run", "build"], cwd=fe)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Install VoiceGen", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__
    )
    ap.add_argument("--with-hindi", action="store_true")
    ap.add_argument("--with-parler", action="store_true")
    ap.add_argument("--with-omnivoice", action="store_true")
    ap.add_argument("--with-training", action="store_true")
    ap.add_argument("--with-asr", action="store_true")
    ap.add_argument("--model", action="append", default=[], help="download one registry package by id")
    ap.add_argument("--skip-frontend", action="store_true")
    ap.add_argument("--rebuild-frontend", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    models_dir = ROOT / "models"

    if args.check:
        return check(models_dir)

    print(f"VoiceGen setup · {platform.system()} {platform.release()} · Python {platform.python_version()}")
    ensure_venv()
    say("Installing Python packages (CPU, no PyTorch)")
    pip("-r", str(ROOT / "requirements.txt"))

    say("Downloading core models (Telugu and English voices + speaker-embedding model)")
    for pkg in PACKAGES.values():
        if pkg.group == "core":
            fetch(pkg.files, models_dir)
    if args.with_hindi:
        say("Downloading Hindi voices")
        for pkg in PACKAGES.values():
            if pkg.group == "optional" and "hi" in pkg.languages and pkg.engine == "piper":
                fetch(pkg.files, models_dir)
        say("Measuring the Hindi voices (gender by pitch; never assumed from names)")
        run([venv_python(), "-m", "voicegen.voices.analyze", "--no-previews"], cwd=ROOT)
    for mid in args.model:
        if mid not in PACKAGES:
            print(f"Unknown model id {mid}. Known: {', '.join(PACKAGES)}")
            return 2
        fetch(PACKAGES[mid].files, models_dir)

    if args.with_parler:
        tok = hf_token()
        if not tok and not (Path.home() / ".cache" / "huggingface" / "token").exists():
            print("""
   Indic Parler-TTS is gated. To install it:
     1. Create a free account at https://huggingface.co/join
     2. Open https://huggingface.co/ai4bharat/indic-parler-tts and click "Agree and access repository"
     3. Create a read token at https://huggingface.co/settings/tokens
     4. Put VOICEGEN_HF_TOKEN=hf_xxx in the .env file (or run: .venv\\Scripts\\huggingface-cli login)
     5. Run: python setup.py --with-parler
   Skipping Indic Parler-TTS. Everything else works without it.""")
        else:
            install_torch()
            pip("transformers<4.47", "huggingface_hub", "git+https://github.com/huggingface/parler-tts.git")
            say("Downloading Indic Parler-TTS (3.75 GB)")
            hf_snapshot("ai4bharat/indic-parler-tts", models_dir, tok)

    if args.with_omnivoice:
        install_torch(with_audio=True)
        pip("omnivoice", "huggingface_hub")
        say("Downloading OmniVoice (3.3 GB, CC-BY-NC non-commercial weights)")
        hf_snapshot("k2-fsa/OmniVoice", models_dir, hf_token())

    if args.with_training:
        from voicegen.training.piper_finetune import BASE_CKPT

        install_torch()
        pip("lightning", "cython", "piper-tts[train]==1.9.2")
        say(
            "Building piper's monotonic_align extension (needs a C compiler: on Windows install "
            "'Build Tools for Visual Studio' with the C++ workload)"
        )
        code = (
            "import piper_tts.train.vits.monotonic_align as m, pathlib, subprocess, sys; "
            "d = pathlib.Path(m.__file__).parent; "
            "subprocess.run([sys.executable, 'setup.py', 'build_ext', '--inplace'], cwd=d, check=True)"
        )
        try:
            run([venv_python(), "-c", code])
        except subprocess.CalledProcessError:
            print("   WARNING: could not build monotonic_align. Training stays disabled until it builds.")
        say("Downloading the Telugu base checkpoint for fine-tuning (846 MB)")
        download(
            BASE_CKPT["url"],
            models_dir / BASE_CKPT["rel_path"],
            BASE_CKPT["size"],
            BASE_CKPT["sha256"],
            progress=progress_printer("base checkpoint"),
        )

    if args.with_asr:
        pip("-r", str(ROOT / "requirements-dev.txt"))
        pip("--no-deps", "faster-whisper==1.2.1")
        say("Downloading Whisper base.en (for the English intelligibility check)")
        fetch(WHISPER_FILES, models_dir)

    if not args.skip_frontend:
        build_frontend(args.rebuild_frontend)

    for d in ("input/male", "input/female", "outputs", "data"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    rc = check(models_dir)
    say("Done. Start the app with:  python main.py")
    return rc


if __name__ == "__main__":
    sys.exit(main())

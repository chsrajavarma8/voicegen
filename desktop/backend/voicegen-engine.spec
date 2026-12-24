# PyInstaller spec for the VoiceGen speech engine (voicegen-engine.exe on Windows, voicegen-engine on Ubuntu),
# started by the Electron shell. Build on the target system (PyInstaller does not cross-compile):
#   Windows: .venv\Scripts\python -m PyInstaller desktop\backend\voicegen-engine.spec --noconfirm --distpath desktop\dist-engine --workpath desktop\build-engine
#   Ubuntu:  .venv/bin/python -m PyInstaller desktop/backend/voicegen-engine.spec --noconfirm --distpath desktop/dist-engine --workpath desktop/build-engine
# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parent.parent
WINDOWS = sys.platform == "win32"

datas = [
    (str(ROOT / "voicegen" / "models" / "piper_catalog.json"), "voicegen/models"),
    (str(ROOT / "voicegen" / "models" / "calibration.json"), "voicegen/models"),
    (str(ROOT / "voicegen" / "voices" / "builtin_voices.json"), "voicegen/voices"),
    (str(ROOT / "voicegen" / "voices" / "speaker_pitch.json"), "voicegen/voices"),
    (str(ROOT / "voicegen" / "voices" / "voice_similarity.json"), "voicegen/voices"),
    (str(ROOT / "voicegen" / "models" / "zh_data"), "voicegen/models/zh_data"),  # g2pW tables + BERT vocab
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
]
datas += collect_data_files("piper_tts")          # espeak-ng-data
datas += collect_data_files("librosa", include_py_files=False)
datas += collect_data_files("num2words")
# Text processors for the Piper voices that do not use espeak-ng (see voicegen/models/phonemizers.py):
# Japanese (pyopenjtalk-plus + Sudachi dictionary), Thai (TLTK), Chinese (g2pW model is downloaded; the BERT
# tokenizer comes from transformers, which runs without torch here).
for pkg in ("sudachipy", "sudachidict_core", "tltk", "unicode_rbnf", "sentence_stream"):
    datas += collect_data_files(pkg, include_py_files=False)
# the Mei HTS voice (CC BY 3.0) is only for pyopenjtalk's own TTS, which VoiceGen does not use
datas += collect_data_files("pyopenjtalk", include_py_files=False, excludes=["htsvoice", "htsvoice/**"])
datas += copy_metadata("sudachidict_core") + copy_metadata("tokenizers")
binaries = collect_dynamic_libs("piper_tts")       # espeakbridge
binaries += collect_dynamic_libs("pyopenjtalk") + collect_dynamic_libs("sudachipy")

hiddenimports = (
    collect_submodules("voicegen")
    + collect_submodules("num2words")
    + collect_submodules("uvicorn")
    + ["piper_tts", "soundfile", "pyloudnorm", "psutil"]
    + [f"piper_tts.phonemize_{x}" for x in ("chinese", "hebrew", "japanese", "thai", "lithuanian", "rules")]
    + ["piper_tts.g2pw_onnx", "piper_tts.hebrew", "piper_tts.hebrew.hebrew_ipa"]
    + collect_submodules("pyopenjtalk") + collect_submodules("tltk") + collect_submodules("unicode_rbnf")
    + collect_submodules("sentence_stream") + collect_submodules("sudachipy")
    + ["transformers.models.bert.tokenization_bert"]
)

excludes = [
    "torch", "torchaudio", "torchvision", "parler_tts", "g2pw", "piper_tts.train", "omnivoice", "sherpa_onnx",
    "faster_whisper", "ctranslate2", "av", "matplotlib", "tkinter", "IPython", "pytest", "notebook",
    "lightning", "pytorch_lightning", "tensorboard", "sympy", "PIL", "tensorflow", "jax", "flax", "hf_xet",
]

a = Analysis(
    [str(ROOT / "desktop" / "backend" / "server.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    hookspath=[str(ROOT / "desktop" / "backend" / "hooks")],  # rthooks.dat: no nltk import at start-up
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="voicegen-engine",
    icon=str(ROOT / "desktop" / "build" / "icon.ico") if WINDOWS else None,
    console=True,          # started hidden by the shell; a console keeps uvicorn's stdout valid
    version=str(ROOT / "desktop" / "backend" / "version_info.txt") if WINDOWS else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="voicegen-engine")

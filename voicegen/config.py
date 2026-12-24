"""Application configuration: paths and settings loaded from the environment / .env.

Two layouts are supported:

* Source checkout (developers): everything lives next to the code (``models/``, ``data/``, ``outputs/``).
* Desktop app (the installed VoiceGen.exe): the Electron shell starts the bundled backend with
  ``VOICEGEN_DATA_DIR`` pointing to ``%APPDATA%\\VoiceGen`` and ``VOICEGEN_BUNDLED_MODELS_DIR`` pointing to
  the read-only models that ship inside the installer. Voices downloaded later go to the data folder.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

FROZEN = bool(getattr(sys, "frozen", False))
# Source checkout: the repository root. Frozen (PyInstaller): the unpacked bundle folder.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VOICEGEN_",
        env_file=None if FROZEN else str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8790
    open_browser: bool = True
    desktop: bool = False  # set by the Electron shell

    # Web mode: for exposing the app beyond localhost. Enables rate and size limits.
    web_mode: bool = False
    rate_limit_per_minute: int = 20
    max_text_chars: int = 20000
    web_max_text_chars: int = 2000
    max_upload_mb: int = 100

    data_dir: Path = ROOT / "data"
    models_dir: Path | None = None  # writable; default <repo>/models or <data_dir>/models (desktop)
    bundled_models_dir: Path | None = None  # read-only models shipped with the installer
    output_dir: Path | None = None  # default <repo>/outputs or <data_dir>/outputs (desktop)
    input_dir: Path | None = None
    frontend_dist: Path = ROOT / "frontend" / "dist"

    # Optional Hugging Face token for gated models (Indic Parler-TTS). Never required, never logged.
    hf_token: str | None = None

    log_level: str = "INFO"
    inference_threads: int = 0  # 0 = let onnxruntime decide

    def model_post_init(self, __context) -> None:  # noqa: D401 - pydantic hook
        base = self.data_dir if (self.desktop or FROZEN) else ROOT
        self.models_dir = Path(self.models_dir or base / "models")
        self.output_dir = Path(self.output_dir or base / "outputs")
        self.input_dir = Path(self.input_dir or base / "input")

    @property
    def model_dirs(self) -> list[Path]:
        """Where model files are looked up, writable folder first."""
        dirs = [self.models_dir]
        if self.bundled_models_dir and Path(self.bundled_models_dir) != self.models_dir:
            dirs.append(Path(self.bundled_models_dir))
        return dirs

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studio.sqlite3"

    @property
    def voices_dir(self) -> Path:
        return self.data_dir / "voices"

    @property
    def custom_voices_dir(self) -> Path:
        return self.data_dir / "custom_voices"

    @property
    def previews_dir(self) -> Path:
        return self.data_dir / "previews"

    @property
    def scratch_dir(self) -> Path:
        """Short-lived audio (Voice Studio previews); old files are deleted automatically."""
        return self.data_dir / "previews" / "scratch"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def training_dir(self) -> Path:
        return self.data_dir / "training"

    @property
    def effective_max_chars(self) -> int:
        return self.web_max_text_chars if self.web_mode else self.max_text_chars

    def ensure_dirs(self) -> None:
        for p in (
            self.models_dir,
            self.data_dir,
            self.output_dir,
            self.input_dir / "male",
            self.input_dir / "female",
            self.voices_dir,
            self.custom_voices_dir,
            self.previews_dir,
            self.scratch_dir,
            self.processed_dir,
            self.logs_dir,
            self.training_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s

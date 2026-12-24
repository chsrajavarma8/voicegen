"""Loads each model once and reuses it; reports install status of every package."""

from __future__ import annotations

import importlib.util
import threading
from pathlib import Path

from .. import errors
from ..config import get_settings
from ..logging_setup import get_logger
from . import catalog
from .downloader import is_valid
from .registry import PACKAGES, ModelPackage

log = get_logger("models")

# Each loaded Piper model needs roughly 150–250 MB of RAM. Keep only the most recently used ones.
MAX_LOADED_PIPER = 4


class ModelManager:
    def __init__(self, models_dir: Path | None = None):
        s = get_settings()
        self.models_dir = Path(models_dir or s.models_dir)
        self.search_dirs = [self.models_dir] + [d for d in s.model_dirs if d != self.models_dir]
        self._engines: dict[str, object] = {}
        self._lock = threading.Lock()
        self._verified: dict[str, bool] = {}

    # ---------- paths ----------
    def find(self, rel_path: str, size: int | None = None) -> Path | None:
        for d in self.search_dirs:
            p = d / rel_path
            if p.exists() and (size is None or p.stat().st_size == size):
                return p
        return None

    # ---------- status ----------
    def package_installed(self, pkg: ModelPackage, verify: bool = False) -> bool:
        if pkg.hf_repo:
            return self._hf_snapshot_present(pkg.hf_repo) and self._engine_deps_present(pkg.engine)
        for f in pkg.files:
            p = self.find(f.rel_path, f.size)
            if p is None:
                return False
            if verify:
                key = str(p)
                if key not in self._verified:
                    self._verified[key] = is_valid(p, f.size, f.checksum, f.algo)
                if not self._verified[key]:
                    return False
        return True

    def piper_installed(self, key: str) -> bool:
        pkg = PACKAGES.get(key)
        if pkg is not None:
            return self.package_installed(pkg)
        return catalog.is_installed(key)

    def _hf_snapshot_present(self, repo: str) -> bool:
        return (self.hf_local_dir(repo) / ".complete").exists()

    def hf_local_dir(self, repo: str) -> Path:
        return self.models_dir / "hf" / repo.replace("/", "--")

    @staticmethod
    def _engine_deps_present(engine: str) -> bool:
        mods = {"parler": ["torch", "parler_tts"], "omnivoice": ["torch", "omnivoice"]}.get(engine, [])
        return all(importlib.util.find_spec(m) is not None for m in mods)

    def status(self) -> list[dict]:
        out = []
        for pkg in PACKAGES.values():
            out.append({
                "id": pkg.id, "name": pkg.name, "engine": pkg.engine, "group": pkg.group,
                "languages": list(pkg.languages), "installed": self.package_installed(pkg),
                "loaded": pkg.id in self._engines, "bundled": pkg.bundle,
                "size_bytes": pkg.total_size, "code_license": pkg.code_license,
                "weights_license": pkg.weights_license, "data_license": pkg.data_license,
                "commercial": pkg.commercial, "requires_login": pkg.requires_login, "notes": pkg.notes,
                "install_command": self.install_hint(pkg),
            })
        return out

    @staticmethod
    def install_hint(pkg: ModelPackage) -> str:
        if pkg.engine == "piper":
            return "Open Flags, choose the language and download the voice."
        if pkg.engine == "parler":
            return "Developer install only: python setup.py --with-parler"
        if pkg.engine == "omnivoice":
            return "Developer install only: python setup.py --with-omnivoice"
        return "Developer install only: python setup.py"

    # ---------- loading ----------
    def piper(self, key: str):
        from .piper_engine import PiperEngine

        with self._lock:
            if key in self._engines:
                self._engines[key] = self._engines.pop(key)  # mark as most recently used
            else:
                pkg = PACKAGES.get(key)
                entry = catalog.get(key)
                if pkg is None and entry is None:
                    raise errors.model_missing(key, "This voice model is unknown to this version of VoiceGen.")
                if pkg is not None and pkg.engine != "piper":
                    raise KeyError(f"'{key}' is not a Piper model")
                size = pkg.files[0].size if pkg else entry["files"]["onnx"]["size"]
                path = self.find(f"piper/{key}.onnx", size)
                if path is None or not Path(str(path) + ".json").exists():
                    raise errors.model_missing(
                        key, "Open the Flags section, find this voice's language and press Download. "
                             "If you installed from source, run: python setup.py")
                try:
                    self._engines[key] = PiperEngine(path, threads=get_settings().inference_threads)
                except errors.AppError:
                    raise
                except MemoryError as e:
                    raise errors.model_load_failed(key, e) from e
                except Exception as e:  # noqa: BLE001 - damaged file, onnx error, ...
                    log.exception("Loading %s failed", key)
                    raise errors.model_load_failed(key, e) from e
                self._evict_piper()
            return self._engines[key]

    def _evict_piper(self) -> None:
        from .piper_engine import PiperEngine

        pipers = [k for k, e in self._engines.items() if isinstance(e, PiperEngine)]
        for k in pipers[: max(0, len(pipers) - MAX_LOADED_PIPER)]:
            log.info("Unloading %s to free memory", k)
            self._engines.pop(k, None)

    def parler(self):
        from .parler_engine import ParlerEngine

        with self._lock:
            if "indic-parler-tts" not in self._engines:
                pkg = PACKAGES["indic-parler-tts"]
                if not self.package_installed(pkg):
                    raise errors.model_missing("Indic Parler-TTS", self.install_hint(pkg))
                self._engines["indic-parler-tts"] = ParlerEngine(self.hf_local_dir(pkg.hf_repo))
            return self._engines["indic-parler-tts"]

    def omnivoice(self):
        from .omnivoice_engine import OmniVoiceEngine

        with self._lock:
            if "omnivoice" not in self._engines:
                pkg = PACKAGES["omnivoice"]
                if not self.package_installed(pkg):
                    raise errors.model_missing("OmniVoice", self.install_hint(pkg))
                self._engines["omnivoice"] = OmniVoiceEngine(self.hf_local_dir(pkg.hf_repo))
            return self._engines["omnivoice"]

    def unload(self, key: str) -> None:
        with self._lock:
            self._engines.pop(key, None)

    def unload_all(self) -> None:
        with self._lock:
            self._engines.clear()

    def loaded(self) -> list[str]:
        return list(self._engines)


_manager: ModelManager | None = None


def get_manager() -> ModelManager:
    global _manager
    if _manager is None:
        _manager = ModelManager()
    return _manager

"""Voice library.

Sources, in the order they are listed:
  * built-in voices (builtin_voices.json): 10 Telugu (+ English with a Telugu accent) and curated native English
    voices, each a distinct real speaker of an open-source Piper model;
  * Piper voices downloaded from the catalog in the Flags section;
  * custom voices made in Voice Studio (a base voice plus real engine and audio settings);
  * optional engine voices of the developer install (Indic Parler-TTS, reference-conditioned OmniVoice).
"""

from __future__ import annotations

import json
import re
import threading
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path

from .. import errors
from ..config import get_settings
from ..models import catalog
from ..models.registry import PACKAGES

BUILTIN_FILE = Path(__file__).with_name("builtin_voices.json")

# Optional Indic Parler-TTS voices (named speakers from the official model card).
PARLER_VOICES = [
    {"id": "parler-te-prakash", "name": "Telugu HQ – Prakash", "speaker": "Prakash"},
    {"id": "parler-te-lalitha", "name": "Telugu HQ – Lalitha", "speaker": "Lalitha"},
    {"id": "parler-te-kiran", "name": "Telugu HQ – Kiran", "speaker": "Kiran"},
]
# Piper Hindi voices keep their historical ids (history entries refer to them).
HINDI_VOICES = [
    {"id": "hi-pratham", "name": "Hindi – Pratham", "model": "hi_IN-pratham-medium", "seed": 4001},
    {"id": "hi-priyamvada", "name": "Hindi – Priyamvada", "model": "hi_IN-priyamvada-medium", "seed": 4002},
    {"id": "hi-rohan", "name": "Hindi – Rohan", "model": "hi_IN-rohan-medium", "seed": 4003},
]
PARLER_DESCRIPTION = (
    "{speaker}'s voice is clear and expressive, speaking at a moderate pace "
    "with a close-sounding recording and very clear audio."
)
CATALOG_PREFIX = "piper:"
CUSTOM_PREFIX = "custom-"
_ID_RE = re.compile(r"^[a-z0-9-]{3,80}$")


def _catalog_license(v: dict) -> dict:
    return {
        "code": "GPL-3.0-or-later (piper-tts)",
        "weights": "MIT (rhasspy/piper-voices)",
        "data": v["license"],
        "class": v["license_class"],
        "commercial": v["commercial"],
        "attribution": f"Piper voice {v['key']}; dataset: {v['dataset_url'] or 'see model card'}",
    }


class VoiceLibrary:
    def __init__(self):
        self.settings = get_settings()
        self._lock = threading.Lock()
        self._builtin = json.loads(BUILTIN_FILE.read_text(encoding="utf-8"))["voices"]
        for v in self._builtin:
            v["kind"] = "builtin"
            v.setdefault("description", "")

    # ----- helpers -----
    @property
    def user_dir(self) -> Path:
        return self.settings.voices_dir

    @property
    def custom_dir(self) -> Path:
        return self.settings.custom_voices_dir

    def measured_genders(self) -> dict:
        gfile = self.settings.data_dir / "measured_genders.json"
        if gfile.exists():
            try:
                return json.loads(gfile.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def _used_models(self) -> set[str]:
        return {v["model"] for v in self._builtin} | {h["model"] for h in HINDI_VOICES}

    # ----- sources -----
    def _reference_voices(self) -> list[dict]:
        out = []
        for f in sorted(self.user_dir.glob("*/voice.json")):
            try:
                v = json.loads(f.read_text(encoding="utf-8"))
                v["kind"] = "reference-conditioned"
                out.append(v)
            except (OSError, json.JSONDecodeError):
                continue
        return out

    def _parler_voices(self) -> list[dict]:
        from ..models.manager import get_manager

        pkg = PACKAGES["indic-parler-tts"]
        if not get_manager().package_installed(pkg):
            return []
        genders = self.measured_genders()
        out = []
        for i, p in enumerate(PARLER_VOICES):
            out.append(
                {
                    **p,
                    "gender": genders.get(p["id"], "unverified"),
                    "engine": "parler",
                    "model": "indic-parler-tts",
                    "seed": 3001 + i,
                    "languages": ["te", "en"],
                    "kind": "optional",
                    "region": "IN",
                    "description": PARLER_DESCRIPTION.format(speaker=p["speaker"]),
                    "source": "AI4Bharat Indic Parler-TTS named speaker (model card)",
                    "license": {
                        "code": "Apache-2.0",
                        "weights": "Apache-2.0",
                        "data": "see model card",
                        "class": "permissive",
                        "commercial": True,
                        "attribution": "AI4Bharat Indic Parler-TTS",
                    },
                }
            )
        return out

    def _hindi_voices(self) -> list[dict]:
        genders = self.measured_genders()
        out = []
        for h in HINDI_VOICES:
            entry = catalog.get(h["model"])
            if not catalog.is_installed(h["model"]):
                continue
            out.append(
                {
                    **h,
                    "gender": genders.get(h["id"], "unverified"),
                    "engine": "piper",
                    "speaker": None,
                    "speaker_id": None,
                    "languages": ["hi"],
                    "kind": "optional",
                    "description": "",
                    "region": "IN",
                    "source": f"Piper {h['model']} (rhasspy/piper-voices)",
                    "license": _catalog_license(entry) if entry else {},
                }
            )
        return out

    def _catalog_voices(self) -> list[dict]:
        used = self._used_models()
        out = []
        for v in catalog.voices():
            if v["key"] in used or not v["supported"] or not catalog.is_installed(v["key"]):
                continue
            lang = v["language"]
            out.append(
                {
                    "id": CATALOG_PREFIX + v["key"],
                    "name": f"{lang['name_english']} ({lang['region']}) – {v['name'].replace('_', ' ').title()}",
                    "gender": "unverified",
                    "engine": "piper",
                    "model": v["key"],
                    "speaker": None,
                    "speaker_id": None,
                    "seed": 5000 + zlib.crc32(v["key"].encode()) % 1000,
                    "languages": [lang["family"]],
                    "kind": "downloaded",
                    "region": lang["region"],
                    "quality": v["quality"],
                    "num_speakers": v["num_speakers"],
                    "description": f"{v['num_speakers']} speakers available in Voice Studio."
                    if v["num_speakers"] > 1
                    else "",
                    "source": f"Piper {v['key']} (rhasspy/piper-voices, downloaded)",
                    "license": _catalog_license(v),
                }
            )
        return out

    # ----- custom (Voice Studio) voices -----
    def custom_records(self) -> list[dict]:
        out = []
        for f in sorted(self.custom_dir.glob("*.json")):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(out, key=lambda r: r.get("created_at", ""))

    def custom_record(self, voice_id: str) -> dict:
        if not voice_id.startswith(CUSTOM_PREFIX) or not _ID_RE.match(voice_id):
            raise errors.unknown_voice(voice_id)
        p = self.custom_dir / f"{voice_id}.json"
        if not p.exists():
            raise errors.unknown_voice(voice_id)
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise errors.AppError(
                "VOICE_FILE_DAMAGED",
                "The custom voice file is damaged",
                f"The saved settings of voice '{voice_id}' could not be read.",
                category="storage",
                status=500,
                reason="The file was edited by hand or only partly written.",
                solution="Delete this voice in Voice Studio and create it again.",
                technical=errors.technical_of(e),
            ) from e

    def _custom_voices(self, base_index: dict[str, dict]) -> list[dict]:
        out = []
        for rec in self.custom_records():
            base = base_index.get(rec.get("base_voice_id", ""))
            out.append(self._resolve_custom(rec, base))
        return out

    @staticmethod
    def _resolve_custom(rec: dict, base: dict | None) -> dict:
        v = {
            "id": rec["id"],
            "name": rec["name"],
            "gender": rec.get("gender", "neutral"),
            "kind": "custom",
            "description": rec.get("description", ""),
            "custom": rec,
            "base_voice_id": rec.get("base_voice_id"),
            "seed": (rec.get("params") or {}).get("seed") or 0,
        }
        if base is None:
            v.update(
                {
                    "engine": "missing",
                    "model": "",
                    "speaker": None,
                    "languages": [],
                    "region": "",
                    "source": "Base voice is not installed",
                    "license": {},
                    "base_missing": True,
                }
            )
            return v
        v.update({k: base.get(k) for k in ("engine", "model", "speaker", "languages", "region")})
        v["seed"] = (rec.get("params") or {}).get("seed") or base.get("seed", 0)
        mix = rec.get("speaker_mix") or []
        src = f"Custom voice based on {base['name']}"
        if len(mix) > 1:
            src += " (blend of " + ", ".join(f"{m['speaker']} {round(m['weight'] * 100)}%" for m in mix) + ")"
        v["source"] = src
        v["license"] = base.get("license", {})
        v["installed"] = base.get("installed", True)
        v["base_missing"] = False
        return v

    def save_custom(self, data: dict, voice_id: str | None = None) -> dict:
        """Create (voice_id None) or replace a custom voice. Atomic write; raises AppError on failure."""
        base = self.get(data["base_voice_id"])  # validates the base exists
        if base["kind"] == "custom":
            raise errors.AppError(
                "BAD_BASE_VOICE",
                "A custom voice cannot be based on another custom voice",
                "Choose a built-in or downloaded voice as the base.",
                category="voice",
                solution="Pick a built-in or downloaded base voice.",
            )
        if base.get("engine") != "piper":
            raise errors.AppError(
                "BAD_BASE_VOICE",
                "This base voice cannot be customised",
                "Voice Studio supports Piper voices (all built-in and downloaded voices).",
                category="voice",
                solution="Choose a built-in or downloaded voice as the base.",
            )
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            if voice_id is None:
                slug = re.sub(r"[^a-z0-9]+", "-", data["name"].lower()).strip("-")[:30] or "voice"
                voice_id = f"{CUSTOM_PREFIX}{slug}-{uuid.uuid4().hex[:6]}"
                created = now
            else:
                created = self.custom_record(voice_id).get("created_at", now)
            rec = {**data, "id": voice_id, "created_at": created, "updated_at": now, "version": 1}
            path = self.custom_dir / f"{voice_id}.json"
            tmp = path.with_suffix(".tmp")
            try:
                self.custom_dir.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(path)
            except OSError as e:
                tmp.unlink(missing_ok=True)
                raise errors.storage_failed("the custom voice", e) from e
        return self.get(voice_id)

    def delete_custom(self, voice_id: str) -> None:
        self.custom_record(voice_id)
        try:
            (self.custom_dir / f"{voice_id}.json").unlink()
        except OSError as e:
            raise errors.storage_failed("the change (delete voice)", e) from e

    # ----- listing -----
    def optional_voices(self) -> list[dict]:
        return self._hindi_voices() + self._parler_voices()

    def all(self) -> list[dict]:
        base = [
            self._decorate(v)
            for v in self._builtin + self._catalog_voices() + self.optional_voices() + self._reference_voices()
        ]
        index = {v["id"]: v for v in base}
        return base + [self._decorate(v) for v in self._custom_voices(index)]

    def get(self, voice_id: str) -> dict:
        for v in self.all():
            if v["id"] == voice_id:
                return v
        raise errors.unknown_voice(voice_id)

    def list(self, gender: str | None = None, language: str | None = None) -> list[dict]:
        vs = self.all()
        if gender:
            vs = [v for v in vs if v["gender"] == gender]
        if language:
            vs = [v for v in vs if language in v["languages"]]
        return vs

    def preview_path(self, voice_id: str) -> Path:
        return self.settings.previews_dir / f"{voice_id}.mp3"

    def _decorate(self, v: dict) -> dict:
        from ..models.manager import get_manager

        v = dict(v)
        if v.get("engine") == "piper" and v.get("kind") != "custom":
            v["installed"] = get_manager().piper_installed(v["model"])
        v.setdefault("installed", True)
        v["preview_available"] = self.preview_path(v["id"]).exists()
        lic = v.get("license") or {}
        v["non_commercial"] = lic.get("commercial") is False
        v["license_warning"] = (
            "NON-COMMERCIAL: these weights or their training data may not be used commercially."
            if lic.get("commercial") is False
            else "License not verified for commercial use – check before commercial use."
            if lic and lic.get("commercial") is None
            else ""
        )
        return v

    # ----- reference-conditioned voices (developer install with OmniVoice) -----
    def create_reference_voice(
        self,
        name: str,
        gender: str,
        languages: list[str],
        reference_wav: Path,
        reference_text: str,
        source_file: str,
        consent: dict,
        report: dict,
        similarity: float | None,
    ) -> dict:
        if gender not in ("male", "female"):
            raise ValueError("gender must be 'male' or 'female'")
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "voice"
        vid = f"ref-{slug}-{uuid.uuid4().hex[:6]}"
        d = self.user_dir / vid
        d.mkdir(parents=True, exist_ok=True)
        ref_dest = d / "reference.wav"
        ref_dest.write_bytes(Path(reference_wav).read_bytes())
        voice = {
            "id": vid,
            "name": name,
            "gender": gender,
            "engine": "omnivoice",
            "model": "omnivoice",
            "speaker": None,
            "seed": int(uuid.uuid4().int % 100000),
            "languages": languages,
            "reference_audio": str(ref_dest),
            "reference_text": reference_text,
            "source": f"Reference-conditioned on your recording '{source_file}' (not trained)",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "consent": consent,
            "preprocess_report": report,
            "reference_similarity": similarity,
            "license": {
                "code": "Apache-2.0 (OmniVoice)",
                "weights": "CC-BY-NC (OmniVoice)",
                "data": "your own recording",
                "class": "non-commercial",
                "commercial": False,
                "attribution": "k2-fsa OmniVoice",
            },
        }
        with self._lock:
            (d / "voice.json").write_text(json.dumps(voice, ensure_ascii=False, indent=2), encoding="utf-8")
        return self._decorate({**voice, "kind": "reference-conditioned"})

    def delete_user_voice(self, voice_id: str) -> None:
        if not voice_id.startswith("ref-") or "/" in voice_id or "\\" in voice_id or ".." in voice_id:
            raise ValueError("Only reference-conditioned voices can be deleted")
        d = self.user_dir / voice_id
        if not (d / "voice.json").exists():
            raise KeyError(f"Unknown voice '{voice_id}'")
        for f in d.iterdir():
            f.unlink()
        d.rmdir()
        p = self.preview_path(voice_id)
        if p.exists():
            p.unlink()


_library: VoiceLibrary | None = None


def get_library() -> VoiceLibrary:
    global _library
    if _library is None:
        _library = VoiceLibrary()
    return _library

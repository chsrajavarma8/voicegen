"""Build voicegen/models/piper_catalog.json from the official Piper voice repository (developer tool).

    python scripts/build_piper_catalog.py

Downloads, for one pinned revision of https://huggingface.co/rhasspy/piper-voices:
  * voices.json      (file list, sizes, MD5 checksums, speakers)
  * every MODEL_CARD (dataset license text)
  * every .onnx.json (phonemizer type, sample rate, default inference settings)
and writes a compact catalog the app uses to offer voices in the Flags section. The license class is derived
from the model card text conservatively: anything not clearly permissive is "verify" or "non-commercial".
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from voicegen.models.registry import PIPER_REV  # noqa: E402

BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{PIPER_REV}"
OUT = ROOT / "voicegen" / "models" / "piper_catalog.json"
# Phonemizers this build can run without extra downloads (espeak-ng is bundled with piper-tts).
SUPPORTED_PHONEMIZERS = {"espeak"}
# Manual corrections after reading the full model card (the license line alone is misleading).
OVERRIDES = {
    # 7 CMU speakers are freely usable, but 11 added speakers have no license statement.
    "en_US-arctic-medium": ("verify", None),
}


def fetch(url: str) -> bytes:
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "VoiceGen-catalog/1.0.0"})
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:  # noqa: BLE001 - retried
            last = e
    raise RuntimeError(f"{url}: {last}")


def classify(lic: str) -> tuple[str, bool | None]:
    """(class, commercial) from a model-card license line. Conservative by design."""
    s = lic.lower()
    if (
        not s
        or s in ("??", "unknown")
        or "see" in s
        or "none" in s
        or ".pdf" in s
        or "rail" in s
        or "lessac" in s
        or "license file" in s
    ):
        return "verify", None
    if (
        "nc" in re.findall(r"[a-z]+", s.replace("-", " "))
        or "non-commercial" in s
        or "noncommercial" in s
        or "by-nc" in s
        or "not licensed for commercial" in s
        or "non commercial" in s
    ):
        return "non-commercial", False
    if "all rights reserved" in s:
        return "non-commercial", False
    if "gpl" in s:
        return "copyleft", True
    if "sa" in re.findall(r"[a-z]+", s.replace("-", " ")) or "sharealike" in s.replace("-", "") or "by-sa" in s:
        return "share-alike", True
    if any(
        k in s
        for k in (
            "cc0",
            "public domain",
            "unlicense",
            "apache",
            "mit",
            "cc by",
            "cc-by",
            "by/4.0",
            "by/3.0",
            "attribution",
            "unrestricted",
        )
    ):
        return "permissive", True
    return "verify", None


def main() -> int:
    voices = json.loads(fetch(f"{BASE}/voices.json"))
    keys = sorted(voices)

    def details(key: str) -> tuple[str, str, dict]:
        files = voices[key]["files"]
        card_path = next((f for f in files if f.endswith("MODEL_CARD")), None)
        cfg_path = next(f for f in files if f.endswith(".onnx.json"))
        card = fetch(f"{BASE}/{urllib.parse.quote(card_path)}").decode("utf-8", "replace") if card_path else ""
        cfg = json.loads(fetch(f"{BASE}/{urllib.parse.quote(cfg_path)}"))
        return key, card, cfg

    with cf.ThreadPoolExecutor(12) as ex:
        info = {k: (card, cfg) for k, card, cfg in ex.map(details, keys)}

    out = []
    for key in keys:
        v = voices[key]
        card, cfg = info[key]
        lic = (re.search(r"\* License:\s*(.*)", card) or [None, ""])[1].strip()
        url = (re.search(r"\* URL:\s*(\S+)", card) or [None, ""])[1].strip()
        lic_class, commercial = OVERRIDES.get(key) or classify(lic)
        onnx = next(f for f in v["files"] if f.endswith(".onnx"))
        js = next(f for f in v["files"] if f.endswith(".onnx.json"))
        ptype = cfg.get("phoneme_type", "espeak")
        inf = cfg.get("inference", {})
        out.append(
            {
                "key": key,
                "name": v["name"],
                "quality": v["quality"],
                "language": {
                    "code": v["language"]["code"],
                    "family": v["language"]["family"],
                    "region": v["language"]["region"],
                    "name_native": v["language"]["name_native"],
                    "name_english": v["language"]["name_english"],
                    "country_english": v["language"]["country_english"],
                },
                "num_speakers": v["num_speakers"],
                "speakers": sorted(v.get("speaker_id_map") or {}, key=lambda s: v["speaker_id_map"][s]),
                "files": {
                    "onnx": {
                        "path": onnx,
                        "size": v["files"][onnx]["size_bytes"],
                        "md5": v["files"][onnx]["md5_digest"],
                    },
                    "json": {"path": js, "size": v["files"][js]["size_bytes"], "md5": v["files"][js]["md5_digest"]},
                },
                "phoneme_type": ptype,
                "supported": ptype in SUPPORTED_PHONEMIZERS,
                "espeak_voice": (cfg.get("espeak") or {}).get("voice", ""),
                "sample_rate": (cfg.get("audio") or {}).get("sample_rate", 22050),
                "noise_scale": inf.get("noise_scale", 0.667),
                "length_scale": inf.get("length_scale", 1.0),
                "noise_w": inf.get("noise_w", 0.8),
                "license": lic or "not stated",
                "license_class": lic_class,
                "commercial": commercial,
                "dataset_url": url,
            }
        )
    OUT.write_text(
        json.dumps(
            {"revision": PIPER_REV, "source": "https://huggingface.co/rhasspy/piper-voices", "voices": out},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"{len(out)} voices ({sum(v['supported'] for v in out)} supported) -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

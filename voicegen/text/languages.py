"""Language registry and script detection.

Telugu, English and Hindi have hand-written number/date rules. Every other language comes from the Piper
voice catalog; for those, numbers are read by espeak-ng's own rules for that language. Validation refuses
text in writing systems the chosen voice cannot read, instead of silently producing wrong audio.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

# Unicode blocks we recognise. Anything alphabetic outside these is "other".
SCRIPT_RANGES: dict[str, list[tuple[int, int]]] = {
    "telugu": [(0x0C00, 0x0C7F)],
    "latin": [(0x0041, 0x005A), (0x0061, 0x007A), (0x00C0, 0x024F), (0x1E00, 0x1EFF)],
    "devanagari": [(0x0900, 0x097F), (0xA8E0, 0xA8FF)],
    "tamil": [(0x0B80, 0x0BFF)],
    "kannada": [(0x0C80, 0x0CFF)],
    "malayalam": [(0x0D00, 0x0D7F)],
    "sinhala": [(0x0D80, 0x0DFF)],
    "bengali": [(0x0980, 0x09FF)],
    "gujarati": [(0x0A80, 0x0AFF)],
    "gurmukhi": [(0x0A00, 0x0A7F)],
    "oriya": [(0x0B00, 0x0B7F)],
    "arabic": [(0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],
    "hebrew": [(0x0590, 0x05FF)],
    "armenian": [(0x0530, 0x058F)],
    "georgian": [(0x10A0, 0x10FF)],
    "thai": [(0x0E00, 0x0E7F)],
    "cjk": [(0x4E00, 0x9FFF), (0x3040, 0x30FF), (0xAC00, 0xD7AF)],
    "cyrillic": [(0x0400, 0x052F)],
    "greek": [(0x0370, 0x03FF), (0x1F00, 0x1FFF)],
}

# Writing system of each language family in the Piper catalog.
FAMILY_SCRIPT = {
    "ar": "arabic",
    "fa": "arabic",
    "ur": "arabic",
    "bg": "cyrillic",
    "kk": "cyrillic",
    "ru": "cyrillic",
    "uk": "cyrillic",
    "sr": "cyrillic",
    "bn": "bengali",
    "el": "greek",
    "gu": "gujarati",
    "he": "hebrew",
    "hi": "devanagari",
    "mr": "devanagari",
    "ne": "devanagari",
    "hy": "armenian",
    "ja": "cjk",
    "zh": "cjk",
    "ko": "cjk",
    "ka": "georgian",
    "kn": "kannada",
    "ml": "malayalam",
    "si": "sinhala",
    "ta": "tamil",
    "te": "telugu",
    "th": "thai",
}
SCRIPT_NAMES = {"cjk": "Chinese/Japanese/Korean", "oriya": "Odia"}


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    native: str
    script: str
    # scripts accepted in this language's text (mixed English is common in Indian languages)
    allowed_scripts: tuple[str, ...] = field(default_factory=tuple)
    espeak: str = ""
    rules: str = "espeak"  # "te" | "en" | "hi": VoiceGen's own number rules; "espeak": espeak-ng's rules
    regions: tuple[str, ...] = ()


BUILTIN_LANGUAGES: dict[str, Language] = {
    "te": Language("te", "Telugu", "తెలుగు", "telugu", ("telugu", "latin"), "te", "te", ("IN",)),
    "en": Language("en", "English", "English", "latin", ("latin", "telugu", "devanagari"), "en", "en", ("US", "GB")),
    "hi": Language("hi", "Hindi", "हिन्दी", "devanagari", ("devanagari", "latin"), "hi", "hi", ("IN",)),
}
SCRIPT_TO_LANG = {"telugu": "te", "latin": "en", "devanagari": "hi"}


@lru_cache
def all_languages() -> dict[str, Language]:
    """Built-in languages plus every language family that has at least one runnable catalog voice."""
    from ..models import catalog

    langs = dict(BUILTIN_LANGUAGES)
    regions: dict[str, list[str]] = {}
    for v in catalog.voices():
        if not v["supported"]:
            continue
        fam = v["language"]["family"]
        regions.setdefault(fam, [])
        if v["language"]["region"] not in regions[fam]:
            regions[fam].append(v["language"]["region"])
        if fam in langs:
            continue
        script = FAMILY_SCRIPT.get(fam, "latin")
        allowed = (script, "latin") if script != "latin" else ("latin",)
        if fam == "sr":
            allowed = ("cyrillic", "latin")
        native = v["language"]["name_native"]
        langs[fam] = Language(fam, v["language"]["name_english"], native, script, allowed, v["espeak_voice"], "espeak")
    for fam, regs in regions.items():
        lang = langs[fam]
        merged = tuple(dict.fromkeys(list(lang.regions) + regs))
        langs[fam] = Language(
            lang.code, lang.name, lang.native, lang.script, lang.allowed_scripts, lang.espeak, lang.rules, merged
        )
    return langs


class _Languages(dict):
    """Dict-like view of all_languages() that is built lazily (the catalog is read on first use)."""

    def _d(self) -> dict[str, Language]:
        return all_languages()

    def __getitem__(self, k):
        return self._d()[k]

    def __contains__(self, k):
        return k in self._d()

    def __iter__(self):
        return iter(self._d())

    def __len__(self):
        return len(self._d())

    def get(self, k, default=None):
        return self._d().get(k, default)

    def keys(self):
        return self._d().keys()

    def values(self):
        return self._d().values()

    def items(self):
        return self._d().items()


LANGUAGES = _Languages()


def char_script(ch: str) -> str | None:
    cp = ord(ch)
    for name, ranges in SCRIPT_RANGES.items():
        for lo, hi in ranges:
            if lo <= cp <= hi:
                return name
    if ch.isalpha():
        return "other"
    return None


def detect_scripts(text: str) -> Counter:
    """Count letters per script (combining marks count toward their block)."""
    c: Counter = Counter()
    for ch in text:
        if ch.isspace() or ch.isdigit():
            continue
        cat = unicodedata.category(ch)
        if not (cat.startswith("L") or cat.startswith("M")):
            continue
        s = char_script(ch)
        if s:
            c[s] += 1
    return c


def dominant_language(text: str) -> str | None:
    c = detect_scripts(text)
    for script, _ in c.most_common():
        if script in SCRIPT_TO_LANG:
            return SCRIPT_TO_LANG[script]
    return None


def script_label(script: str) -> str:
    return SCRIPT_NAMES.get(script, script.title())


@dataclass
class Validation:
    errors: list[str]
    warnings: list[str]
    scripts: dict[str, int]

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_text(text: str, language: str, voice_languages: list[str]) -> Validation:
    errors: list[str] = []
    warnings: list[str] = []
    scripts = detect_scripts(text)
    if not text.strip():
        errors.append("Text is empty.")
        return Validation(errors, warnings, dict(scripts))
    langs = all_languages()
    if language not in langs:
        errors.append(f"Unsupported language '{language}'. Supported: {', '.join(sorted(langs))}.")
        return Validation(errors, warnings, dict(scripts))
    lang = langs[language]
    if language not in voice_languages:
        names = ", ".join(langs[x].name for x in voice_languages if x in langs)
        errors.append(f"This voice does not speak {lang.name}. It supports: {names}.")
    voice_scripts = {langs[x].script for x in voice_languages if x in langs}
    for script, count in scripts.items():
        if script in lang.allowed_scripts and (script == lang.script or script in voice_scripts or script == "latin"):
            if (
                script != lang.script
                and script in SCRIPT_TO_LANG
                and SCRIPT_TO_LANG[script] in voice_languages
                and script != "latin"
            ):
                warnings.append(
                    f"The text contains {langs[SCRIPT_TO_LANG[script]].name} script; it will be read "
                    f"as {langs[SCRIPT_TO_LANG[script]].name}."
                )
            continue
        owner = next((x for x in langs.values() if x.script == script), None)
        if script == "other" or owner is None:
            errors.append(
                f"The text contains {count} character(s) in an unsupported script ({script}). "
                "They cannot be spoken correctly, so generation was refused. Remove them or transliterate."
            )
        else:
            errors.append(
                f"The text contains {script_label(script)} ({script}) script, which this voice cannot speak "
                "(unsupported script for this voice)."
            )
    dom = dominant_language(text)
    if dom and dom != language and dom in voice_languages and not errors and lang.rules in ("te", "en", "hi"):
        warnings.append(
            f"Most of the text looks like {langs[dom].name}, but the language is set to {lang.name}. "
            f"Numbers and dates will be read in {lang.name}."
        )
    return Validation(errors, warnings, dict(scripts))

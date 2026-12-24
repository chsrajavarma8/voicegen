"""Map English-only IPA phonemes to the nearest phonemes in the Telugu inventory.

espeak-ng's Telugu voice phonemises Latin-script words with English rules,
emitting phonemes (ð, ɹ, ə, æ, ...) that Telugu Piper models never heard during
training, which makes English barely intelligible (mean ASR WER 0.57 measured
over the 10 built-in voices). Mapping them the way Telugu speakers naturally
pronounce English reduced the mean WER to 0.12 (see docs/VOICES.md).

Only phonemes *absent* from the Telugu inventory are mapped, so Telugu text is
never changed.
"""

from __future__ import annotations

TELUGU_INVENTORY = {
    " ", ",", ".", "!", "?", ";", ":", "a", "aɪ", "aʊ", "b", "c", "d", "e", "h", "i", "j", "k", "l", "m", "n",
    "o", "p", "r", "s", "t", "u", "ɕ", "ɖ", "ɟ", "ɡ", "ɭ", "ɳ", "ʂ", "ʈ", "ʋ", "ʰ", "ˈ", "ˌ", "ː",
}

ENGLISH_TO_TELUGU: dict[str, list[str]] = {
    "eɪ": ["e", "ː"], "f": ["p", "ʰ"], "v": ["ʋ"], "w": ["ʋ"], "z": ["ɟ"], "ð": ["d"], "θ": ["t", "ʰ"],
    "ŋ": ["n"], "ɐ": ["a"], "ɑ": ["a", "ː"], "ɒ": ["a", "ː"], "ɔ": ["o"], "ɔɪ": ["o", "j"], "ə": ["a"],
    "ɛ": ["e"], "ɜ": ["a"], "ɪ": ["i"], "ɹ": ["r"], "ʃ": ["ɕ"], "ʊ": ["u"], "ʌ": ["a"], "ʒ": ["ɟ"],
    "ʲ": [], "æ": ["e"], "oʊ": ["o", "ː"], "əʊ": ["o", "ː"], "ɚ": ["a", "r"], "ɝ": ["a", "r"],
    "x": ["k", "ʰ"], "ɾ": ["r"], "ɫ": ["l"], "ʔ": [], "ɬ": ["l"], "ç": ["h"], "y": ["i"], "ø": ["e"],
    "œ": ["e"], "ɯ": ["u"], "ʍ": ["ʋ"], "ɣ": ["ɡ"], "β": ["b"],
}


def adapt_for_telugu(phonemes: list[str]) -> list[str]:
    out: list[str] = []
    for p in phonemes:
        if p in TELUGU_INVENTORY:
            out.append(p)
        else:
            out.extend(ENGLISH_TO_TELUGU.get(p, [p]))
    return out

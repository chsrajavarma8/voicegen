"""Sentence splitting for long text."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Sentence end: . ! ? (Latin), । ॥ (Devanagari, sometimes used in Telugu text), followed by space/end;
# 。！？ (Chinese/Japanese full-width) need no space after them.
_SENT_END = re.compile(r"(?<=[.!?।॥])[\"')\]]*\s+|(?<=[。！？])(?![」』）\"')\]])\s*|(?<=[。！？][」』）])\s*")
_ABBREV = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|vs|etc|e\.g|i\.e|No|Sr|Jr)\.$", re.IGNORECASE)
_SOFT_BREAK = re.compile(r"(?<=[,;:])\s+|(?<=[，、；：])\s*")


@dataclass
class Sentence:
    text: str
    paragraph_end: bool = False  # True if a blank line / paragraph break follows


def _split_long(s: str, max_chars: int) -> list[str]:
    if len(s) <= max_chars:
        return [s]
    out: list[str] = []
    cur = ""
    for part in _SOFT_BREAK.split(s):
        if len(cur) + len(part) + 1 <= max_chars:
            cur = f"{cur} {part}".strip()
            continue
        if cur:
            out.append(cur)
        if len(part) <= max_chars:
            cur = part
            continue
        # hard split on word boundaries (every max_chars characters for text written without spaces)
        cur = ""
        for w in (word[i : i + max_chars] for word in part.split() for i in range(0, len(word), max_chars)):
            if len(cur) + len(w) + 1 > max_chars and cur:
                out.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
    if cur:
        out.append(cur)
    return out


def split_sentences(text: str, max_chars: int = 280) -> list[Sentence]:
    sentences: list[Sentence] = []
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    for pi, para in enumerate(paragraphs):
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        para_sents: list[str] = []
        for line in lines:
            pieces = _SENT_END.split(line)
            merged: list[str] = []
            for piece in pieces:
                piece = piece.strip()
                if not piece:
                    continue
                if merged and _ABBREV.search(merged[-1]):
                    merged[-1] = f"{merged[-1]} {piece}"
                else:
                    merged.append(piece)
            para_sents.extend(merged)
        chunks = [c for s in para_sents for c in _split_long(s, max_chars)]
        for ci, c in enumerate(chunks):
            sentences.append(Sentence(c, paragraph_end=(ci == len(chunks) - 1 and pi < len(paragraphs) - 1)))
    return sentences

"""OmniVoice engine (optional, NON-COMMERCIAL weights: CC-BY-NC).

Creates *reference-conditioned* speech: the model is conditioned on a short,
consented reference recording plus its transcript. Nothing is trained.
API per the official model card: OmniVoice.from_pretrained(...).generate(text, ref_audio, ref_text).
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from ..logging_setup import get_logger

log = get_logger("omnivoice")

SAMPLE_RATE = 24000


class OmniVoiceEngine:
    engine_id = "omnivoice"
    sample_rate = SAMPLE_RATE

    def __init__(self, local_dir: Path):
        import torch
        from omnivoice import OmniVoice

        self.torch = torch
        cuda = torch.cuda.is_available()
        self.model = OmniVoice.from_pretrained(
            str(local_dir),
            device_map="cuda:0" if cuda else "cpu",
            dtype=torch.float16 if cuda else torch.float32,
        )
        self._lock = threading.Lock()
        log.info("Loaded OmniVoice (%s)", "cuda" if cuda else "cpu")

    def synthesize(self, text: str, ref_audio: Path, ref_text: str, seed: int) -> np.ndarray:
        torch = self.torch
        with self._lock, torch.inference_mode():
            torch.manual_seed(int(seed))
            out = self.model.generate(text=text, ref_audio=str(ref_audio), ref_text=ref_text)
        return np.asarray(out[0], dtype=np.float32).squeeze()

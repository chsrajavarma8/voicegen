"""Indic Parler-TTS engine (optional; gated model, needs `python setup.py --with-parler`).

Voices are chosen by a natural-language description that names a speaker,
e.g. "Prakash speaks at a moderate pace with a clear, close-sounding voice."
A fixed seed makes generation reproducible (torch sampling).
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from ..logging_setup import get_logger

log = get_logger("parler")

# From the official model card (speaker table): Telugu speakers and recommended ones.
TELUGU_SPEAKERS = ["Prakash", "Lalitha", "Kiran"]
TELUGU_RECOMMENDED = ["Prakash", "Lalitha"]


class ParlerEngine:
    engine_id = "parler"

    def __init__(self, local_dir: Path):
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer

        self.torch = torch
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.model = ParlerTTSForConditionalGeneration.from_pretrained(str(local_dir)).to(self.device)
        self.model.eval()
        self.tokenizer = AutoTokenizer.from_pretrained(str(local_dir))
        self.description_tokenizer = AutoTokenizer.from_pretrained(self.model.config.text_encoder._name_or_path)
        self.sample_rate = int(self.model.config.sampling_rate)
        self._lock = threading.Lock()
        log.info("Loaded Indic Parler-TTS on %s", self.device)

    def synthesize(self, text: str, description: str, seed: int) -> np.ndarray:
        torch = self.torch
        with self._lock, torch.inference_mode():
            torch.manual_seed(int(seed))
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(int(seed))
            d = self.description_tokenizer(description, return_tensors="pt").to(self.device)
            p = self.tokenizer(text, return_tensors="pt").to(self.device)
            gen = self.model.generate(
                input_ids=d.input_ids, attention_mask=d.attention_mask,
                prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask,
            )
        return gen.cpu().numpy().squeeze().astype(np.float32)

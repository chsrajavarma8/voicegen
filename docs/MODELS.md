# Model selection

Checked on 2026-12-23 against the live Hugging Face model cards and API metadata, plus real tests on the
development machine (AMD Ryzen 7 8840U, 8 cores, 15 GB RAM, no NVIDIA GPU, Windows 11).

**Rule used:** a model is only listed as supporting Telugu if its model card says so *and/or* we ran it.
"Tested" below means we generated audio on the machine above; "card only" means we did not run it.

## Comparison

| Model | Telugu | English | Male / female speakers | Cloning | CPU speed | RAM / VRAM | Download | Code license | Weights license | Login |
|---|---|---|---|---|---|---|---|---|---|---|
| **Piper** te_IN voices ([piper-voices](https://huggingface.co/rhasspy/piper-voices), [code](https://github.com/OHF-Voice/piper1-gpl)) | **Yes – tested** (4 models) | Accented English through the same Telugu voices (espeak-ng switches to English phonemes for Latin script) – tested, see [ASR check](VOICES.md#english-with-telugu-voices) | te: 16 labelled male (14 confirmed by pitch), 26 female | No (fine-tuning only) | **Measured:** model alone RTF ≈ 0.03 (≈30× real time); full pipeline incl. MP3 ≈ 15× real time | **Measured:** ~165 MB RAM per model; ~0.9 GB peak with all 4 loaded; no GPU | 63–77 MB per model | GPL-3.0-or-later (`piper-tts` 1.9.2) | MIT (repo); training-data licenses per voice (below) | No |
| **Indic Parler-TTS** ([card](https://huggingface.co/ai4bharat/indic-parler-tts)) | Yes – card only (speakers Prakash, Lalitha, Kiran; recommended Prakash, Lalitha; Telugu NSS 89.8) | Yes – card (21 named speakers) | Telugu: 3 named speakers; 69 voices across all languages | No (text-described voices) | Not measured. 0.9 B-param autoregressive model; expect slower than real time on CPU | ~4–6 GB RAM (F32) | 3.75 GB | Apache-2.0 ([parler-tts](https://github.com/huggingface/parler-tts)) | Apache-2.0 | **Yes – gated** (auto-approved after you accept the terms while logged in) |
| **OmniVoice** ([card](https://huggingface.co/k2-fsa/OmniVoice), [code](https://github.com/k2-fsa/OmniVoice)) | Listed in card language tags (`te`, 600+ languages) – card only | Yes – card | Voice design by attributes; no fixed speaker list | **Yes**, zero-shot from a short reference + its transcript | Not measured on CPU (card: RTF 0.025 on GPU) | GPU recommended; ~3–4 GB in fp32 on CPU | 3.27 GB | Apache-2.0 | **CC-BY-NC – non-commercial** | No |
| **XTTS-v2** ([card](https://huggingface.co/coqui/XTTS-v2)) | **No** (17 languages, incl. Hindi, not Telugu) | Yes | Cloning only | Yes (6 s reference) | Not measured; slow on CPU | ~4 GB VRAM recommended | 2.09 GB | MPL-2.0 (coqui TTS) | **Coqui Public Model License – non-commercial** | No |
| **OpenVoice V2** ([card](https://huggingface.co/myshell-ai/OpenVoiceV2)) | **No** (EN, ES, FR, ZH, JA, KO native) | Yes | Tone-colour converter over MeloTTS base speakers | Yes (tone colour only) | Not measured | modest | 0.13 GB (+ MeloTTS) | MIT | MIT | No |
| **MeloTTS** ([card](https://huggingface.co/myshell-ai/MeloTTS-English)) | **No** | Yes (US, UK, Indian, Australian accents) | 1 per accent | No | Card: real-time on CPU | small | 0.21 GB (English) | MIT | MIT | No |
| MMS-TTS Telugu ([card](https://huggingface.co/facebook/mms-tts-tel)) – extra candidate | Yes – card (1 speaker) | No | 1 speaker | No | VITS, fast | small | 0.29 GB | – | **CC-BY-NC-4.0 – non-commercial** | No |

## Decision

1. **Default engine: Piper.** It is the only candidate that gives *many real Telugu speakers*, runs 15–30× faster than real time on a
   laptop CPU, needs no GPU, no login and only ~350 MB of downloads for all 10 voices. It is also the only model we
   could verify end to end here.
2. **Optional high-quality engine: Indic Parler-TTS.** Not installed by default because it is gated (needs a Hugging
   Face account) and is a 3.75 GB model that is slow on CPU. `python setup.py --with-parler` installs it if you log in.
   Without login the app works fully with Piper.
3. **Optional cloning engine: OmniVoice** (reference-conditioned voices from your own recordings). Labelled
   **non-commercial** everywhere in the app because its weights are CC-BY-NC. Installed only with
   `python setup.py --with-omnivoice`.
4. **Not used:** XTTS-v2 and OpenVoice V2 / MeloTTS – no Telugu support; XTTS-v2 is also non-commercial.
5. **Hindi:** Piper hi_IN voices (pratham, priyamvada, rohan) are optional downloads (Flags in the app, or
   `setup.py --with-hindi`). pratham and priyamvada are **CC BY-NC-SA 4.0 (non-commercial)** per their model cards;
   rohan is trained on IIT Madras data (EULA, commercial terms not verified).
6. **English (V1.0.0):** en_US-libritts_r-medium (904 speakers, LibriTTS-R, CC BY 4.0) and en_GB-cori-medium
   (Hi-Fi TTS, CC BY 4.0). Six libritts_r speakers were chosen as the built-in English voices. All 904 speakers were
   measured by median pitch; Whisper base.en word error rate was checked on the 14 lowest- and 14 highest-pitched
   speakers; then the most different-sounding speakers were picked by speaker-embedding distance
   (`scripts/select_english_voices.py`).
7. **Other languages (V1.0.0):** the complete Piper catalogue at the pinned revision (189 voices in 58 languages, all of
   them runnable) can be downloaded from the Flags section. 180 use espeak-ng phonemes. The other 9 use piper-tts's own
   text processors, which the desktop app includes (`voicegen/models/phonemizers.py`):

   | Processor | Voices | Needs |
   |---|---|---|
   | Hebrew (Nakdimon diacritizer + rules) | he_IL-saspeech | nothing extra (model inside piper-tts) |
   | Lithuanian (espeak-ng + stress dictionary) | lt_LT-ingute, lt_LT-reginute1 | nothing extra |
   | Letters (no phonemizer, lowercase) | uk_UA-ukrainian_tts | nothing extra |
   | Japanese (OpenJTalk + Sudachi) | ja_JP-hi_fi_captain, ja_JP-kokoro | pyopenjtalk-plus (dictionary included) |
   | Thai (TLTK) | th_TH-tsync2 | tltk, pandas, unicode-rbnf |
   | Chinese (g2pW pinyin) | zh_CN-chaowen, zh_CN-xiao_ya | transformers (tokenizer only), unicode-rbnf, sentence-stream; the g2pW model (113 MB download) is fetched with the first Chinese voice |

   Hebrew and Ukrainian processors do not read digits, so VoiceGen writes numbers out with num2words in those
   languages first. Chinese and Japanese text is split into sentences at 。！？ without spaces. Each of the six
   processors was checked by generating a test sentence (with a number) and transcribing it with Whisper small.
   `scripts/build_piper_catalog.py` builds `voicegen/models/piper_catalog.json` with MD5 checksums, sizes and a
   licence class read from each voice's MODEL_CARD:

   | Class | Voices | Meaning in the app |
   |---|---|---|
   | permissive | 106 | Data licence allows commercial use (attribution may be required) |
   | share-alike | 19 | Commercial use allowed; derivatives under the same licence |
   | copyleft | 2 | GPL-style data licence |
   | non-commercial | 20 | Marked **Non-commercial** everywhere in the app |
   | verify | 42 | Licence unclear or custom; the app says "check the licence" |

## What the Windows installer contains

Only voices whose training data is under a licence that clearly allows redistribution with attribution
(`bundle=True` in `voicegen/models/registry.py`):

| Voice model | Data licence | Size |
|---|---|---|
| te_IN-venkatesh-medium | CC BY 4.0 (IndicVoices-R) | 63.5 MB |
| te_IN-padmavathi-medium | CC BY 4.0 (IndicVoices-R) | 63.5 MB |
| te_IN-google-medium | CC BY-SA 4.0 (OpenSLR 66) | 76.8 MB |
| en_US-libritts_r-medium | CC BY 4.0 (LibriTTS-R) | 78.6 MB |
| en_GB-cori-medium | CC BY 4.0 (Hi-Fi TTS) | 63.2 MB |

**te_IN-maya-medium** (Telugu Female Voice 02) is **not** bundled: it is trained on the IIT Madras Indic TTS database,
whose EULA we could not verify for redistribution or commercial use. In the app it shows "not installed". It can be
downloaded in Flags (Telugu), where it is labelled "check the licence".

## Exact speed

VITS models do not respond linearly to `length_scale`: Piper computes `ceil(duration × length_scale)` frames per
phoneme, so short phonemes never get shorter than one frame and halving `length_scale` can shorten speech by only a
third. VoiceGen therefore cuts a small *duration model* out of each voice graph (text encoder and duration predictor,
no audio decoder; about 40 ms per sentence) that returns every phoneme's raw duration. For each sentence it solves for
the `length_scale` whose frame count over the spoken part (silent edge tokens excluded) matches the requested speed
and voice depth exactly, then synthesises once. If the target is below the model's floor (every phoneme at one frame),
the remainder is time-stretched. Measured result: English voices within 1 % from 0.5× to 2×, Telugu voices within
about 3 % (5 % at 2×; the rest is natural breaths that are trimmed). The older measured calibration curves
(`voicegen/models/calibration.json`) remain as a fallback for graphs without a recognisable duration predictor.

## Piper Telugu models in detail

| Model | Speakers | Training data | Data license | Commercial use |
|---|---|---|---|---|
| te_IN-venkatesh-medium | 1 (male, median F0 153 Hz measured) | [IndicVoices-R](https://huggingface.co/datasets/ai4bharat/indicvoices_r) | CC-BY-4.0 | Yes, with attribution |
| te_IN-padmavathi-medium | 1 (female, 215 Hz) | IndicVoices-R | CC-BY-4.0 | Yes, with attribution |
| te_IN-maya-medium | 1 (female, 241 Hz) | [IIT Madras Indic TTS](https://www.iitm.ac.in/donlab/indictts/database) | IIT Madras EULA (custom) | **Not verified** – the app labels it "verify license" |
| te_IN-google-medium | 39 (15 `tem_` male, 24 `tef_` female) | [OpenSLR 66](https://openslr.org/66/) | CC-BY-SA-4.0 | Yes, with attribution + share-alike |

Code license note: `piper-tts` (and its bundled espeak-ng) is GPL-3.0-or-later. Because VoiceGen imports it,
VoiceGen itself is released under **GPL-3.0-or-later**.

## Hugging Face login (only for Indic Parler-TTS)

1. Create a free account at <https://huggingface.co/join>.
2. Open <https://huggingface.co/ai4bharat/indic-parler-tts> and click **Agree and access repository** (auto-approved).
3. Create a *read* token at <https://huggingface.co/settings/tokens>.
4. Either run `.venv\Scripts\huggingface-cli login` and paste the token, or put `VOICEGEN_HF_TOKEN=hf_...` in `.env`.
5. Run `python setup.py --with-parler`.

The no-login option is the default: all 10 built-in voices use Piper models, which are public.

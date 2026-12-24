# Built-in voices

VoiceGen 1.0.0 has 17 built-in voices: 10 Telugu voices (below) and 7 English voices ([English voices](#english-voices)).
Users can add their own in Voice Studio; see the README.

## Telugu voices

All 10 are **different real speakers** from open-source pretrained Piper models. None is a pitch-shifted copy of
another. Measured on 2026-12-23 with `python -m voicegen.voices.analyze` (writes `data/voice_similarity.json`).

| Voice | Model | Speaker | Seed | Median F0 | Gender by pitch | Languages | English WER* | Data license |
|---|---|---|---|---|---|---|---|---|
| Male Voice 01 | te_IN-venkatesh-medium | – | 1001 | 151 Hz | male | te, en | 0.31 | CC-BY-4.0 |
| Male Voice 02 | te_IN-google-medium | tem_07220 | 1002 | 132 Hz | male | te, en | 0.00 | CC-BY-SA-4.0 |
| Male Voice 03 | te_IN-google-medium | tem_04771 | 1003 | 126 Hz | male | te, en | 0.16 | CC-BY-SA-4.0 |
| Male Voice 04 | te_IN-google-medium | tem_02812 | 1004 | 109 Hz | male | te, en | 0.16 | CC-BY-SA-4.0 |
| Male Voice 05 | te_IN-google-medium | tem_00974 | 1005 | 144 Hz | male | te, en | 0.00 | CC-BY-SA-4.0 |
| Female Voice 01 | te_IN-padmavathi-medium | – | 2001 | 218 Hz | female | te, en | 0.21 | CC-BY-4.0 |
| Female Voice 02 | te_IN-maya-medium | – | 2002 | 244 Hz | female | te, en | 0.10 | IIT Madras EULA (**verify**; not in the installer, download in Flags) |
| Female Voice 03 | te_IN-google-medium | tef_04261 | 2003 | 247 Hz | female | te, en | 0.23 | CC-BY-SA-4.0 |
| Female Voice 04 | te_IN-google-medium | tef_06566 | 2004 | 215 Hz | female | te, en | 0.05 | CC-BY-SA-4.0 |
| Female Voice 05 | te_IN-google-medium | tef_02828 | 2005 | 218 Hz | female | te, en | 0.08 | CC-BY-SA-4.0 |

\* Word error rate of Whisper base.en transcribing 4 English sentences spoken by the voice (lower is better; 0 =
every word recognised). Mean 0.128. Run `python -m voicegen.voices.intelligibility` to reproduce.

## How many real Telugu speakers exist

| | Labelled in the models | Confirmed by pitch | Used |
|---|---|---|---|
| Male | 16 (venkatesh + 15 `tem_` speakers of te_IN-google) | 14 – `tem_04272` (177 Hz) and `tem_09015` (203 Hz) render with female-range pitch, so they are excluded | 5 |
| Female | 26 (padmavathi, maya + 24 `tef_` speakers) | 26 | 5 |

So there are enough real Telugu speakers for both genders; no voice needed an "English only" label.

## Selection method

1. Synthesise the same ~12 s Telugu paragraph with all 42 candidates.
2. Compute a speaker embedding (WeSpeaker ResNet34-LM, VoxCeleb-trained, via sherpa-onnx) and median F0 (pYIN).
3. Per gender, keep the single-speaker models (venkatesh; padmavathi, maya) and add google-model speakers greedily so that
   the *maximum* cosine similarity to the already chosen voices is as small as possible.

## Similarity table (cosine similarity of speaker embeddings)

Reference point: the **same** voice reading two different paragraphs with different seeds scores **0.905–0.962**.
The most similar pair of **different** voices scores **0.47** (Male 02 vs Male 05).

| |M01|M02|M03|M04|M05|F01|F02|F03|F04|F05|
|---|---|---|---|---|---|---|---|---|---|---|
| **male-01** |**1.00**|0.09|0.29|0.37|0.28|0.15|0.25|0.19|0.32|0.20|
| **male-02** |0.09|**1.00**|0.21|0.28|0.47|0.08|0.21|0.11|0.10|0.04|
| **male-03** |0.29|0.21|**1.00**|0.43|0.27|0.15|0.28|0.27|0.26|0.18|
| **male-04** |0.37|0.28|0.43|**1.00**|0.29|0.17|0.27|0.16|0.28|0.27|
| **male-05** |0.28|0.47|0.27|0.29|**1.00**|0.11|0.27|0.18|0.25|0.22|
| **female-01** |0.15|0.08|0.15|0.17|0.11|**1.00**|0.30|0.23|0.17|0.44|
| **female-02** |0.25|0.21|0.28|0.27|0.27|0.30|**1.00**|0.32|0.36|0.33|
| **female-03** |0.19|0.11|0.27|0.16|0.18|0.23|0.32|**1.00**|0.29|0.32|
| **female-04** |0.32|0.10|0.26|0.28|0.25|0.17|0.36|0.29|**1.00**|0.38|
| **female-05** |0.20|0.04|0.18|0.27|0.22|0.44|0.33|0.32|0.38|**1.00**|

## Fixed seeds

Piper samples noise inside its ONNX graph with randomly seeded `RandomNormalLike` nodes. VoiceGen rewrites
those two nodes in memory at load time (weights and files untouched) into a seeded hash + Box-Muller generator, so
each voice's `seed` gives **bit-identical audio for identical input** (tested in `tests/test_tts.py`). Sentence *n* of a
text uses seed + n.

## English with Telugu voices

espeak-ng phonemises Latin-script words with English rules and emits phonemes (ð, ɹ, ə, æ, …) that the Telugu models never
heard, which made English barely intelligible (mean WER **0.57**). `voicegen/models/phoneme_map.py` maps only those
phonemes to their nearest Telugu equivalents (ð→d, θ→tʰ, f→pʰ, v/w→ʋ, z→ɟ, ə/ʌ→a, ɹ→r …), which is also how many Telugu
speakers pronounce English. Mean WER dropped to **0.12–0.13**. A variant that also made t/d retroflex scored worse
(0.20) and was rejected. English therefore has a clear Telugu accent; Male 01 and Female 03 are the least clear in
English.

## English voices

Six speakers of en_US-libritts_r-medium (LibriTTS-R, CC BY 4.0) and the single-speaker en_GB-cori-medium (Hi-Fi TTS,
CC BY 4.0). They were selected with `scripts/select_english_voices.py` (results in `data/english_voice_selection.json`):

1. The median pitch (YIN) of all 904 libritts_r speakers was measured, giving `voicegen/voices/speaker_pitch.json`.
2. The 14 lowest- and 14 highest-pitched speakers were each transcribed by Whisper base.en (word error rate, WER).
3. From the clearly intelligible ones, the 3 male and 3 female speakers furthest apart in speaker-embedding space were
   picked, so the voices sound like different people.

| Voice | Model | Speaker | Median F0 | WER |
|---|---|---|---|---|
| English Male 01 | en_US-libritts_r-medium | 8152 | 90.5 Hz | 0.00 |
| English Male 02 | en_US-libritts_r-medium | 7825 | 90.6 Hz | 0.03 |
| English Male 03 | en_US-libritts_r-medium | 3923 | 88.0 Hz | 0.03 |
| English Female 01 | en_US-libritts_r-medium | 3781 | 250 Hz | 0.00 |
| English Female 02 | en_US-libritts_r-medium | 100 | 260 Hz | 0.00 |
| English Female 03 | en_US-libritts_r-medium | 7962 | 247 Hz | 0.03 |
| English Female 04 (UK) | en_GB-cori-medium | – | – | not measured |

Voice Studio can blend any of the 904 libritts_r speakers (and the 39 te_IN-google speakers) into new voices. The
speaker list shows each speaker's measured pitch.

## Not verified

- Telugu intelligibility was **not** measured with an ASR model (no reliable open Telugu ASR in the toolchain);
  it is verified by phoneme output, pitch, speaker embeddings and the models' own training data.
- Hindi and Indic Parler-TTS voices are not built in; their gender is measured by pitch after installation.

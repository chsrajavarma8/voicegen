# input/

Optional. Leave empty if you only use the 10 built-in voices.

- `male/` and `female/`: your own recordings (WAV, MP3, FLAC, M4A, OGG). Never modified by the app.
- For a reference-conditioned voice: one clean 6–30 s clip of a single speaker, plus its exact transcript (typed in the app).
- For Piper fine-tuning: ≥ 50 clips (1–15 s each, ≥ 10 minutes in total) of one speaker, plus `metadata.csv` with one
  line per clip: `clip_001.wav|exact transcript of the clip`

Only record people who have given consent. See docs/VOICE_CONSENT.md. Recordings are git-ignored.

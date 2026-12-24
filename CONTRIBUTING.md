# Contributing

Thank you for helping. Telugu speakers who can judge pronunciation are especially welcome.

## Set up

```powershell
python setup.py --with-asr
.venv\Scripts\python -m pip install -r requirements-dev.txt
cd frontend; npm ci; cd ..
```

## Before you open a pull request

```powershell
.venv\Scripts\python -m pytest tests -q
cd frontend; npm run build; npx playwright test
```

All tests must pass. The full build and test procedure, including the desktop app and installer, is in
[docs/DEVELOPER.md](docs/DEVELOPER.md). If you change voice selection or the phoneme mapping, re-run
`python -m voicegen.voices.analyze` and `python -m voicegen.voices.intelligibility` and update docs/VOICES.md with
the new numbers.

## Rules

- **Never commit model weights, checkpoints or recordings.** `.gitignore` blocks the common file types; double-check.
- New models need a pinned revision and checksums in `voicegen/models/registry.py`, plus code **and** weights
  licenses in THIRD_PARTY_LICENSES and docs/MODELS.md. Mark non-commercial weights `commercial=False`.
- Do not claim a language works without a test that ran.
- No pitch-shifted copies presented as new voices. Every Voice Studio control must measurably change the audio and
  have a test in `tests/test_studio.py`.
- Keep the version at 1.0.0 in all places listed in docs/DEVELOPER.md unless a release is planned.
- Keep the core install free of PyTorch; heavy engines stay optional.
- User-facing errors should say what happened and what to do.
- By contributing you agree your code is licensed GPL-3.0-or-later.

## Adding a language

1. Add it to `voicegen/text/languages.py` (script ranges, allowed scripts).
2. Add number/date words in `voicegen/text/normalize.py` (num2words covers many languages).
3. Register a model in `registry.py` and voices in `voices/library.py`.
4. Add tests in `tests/test_text.py` and `tests/test_tts.py`.

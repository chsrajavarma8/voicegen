# API reference

Base URL: `http://127.0.0.1:8790` for a source install. The desktop app uses a random free port on 127.0.0.1.
The interactive OpenAPI docs are at `/docs` while the app runs. All bodies are JSON (UTF-8).

## Errors

Every error has the same shape. `detail` repeats the description for older clients.

```json
{"error": {"code": "MODEL_MISSING", "title": "…", "description": "…", "category": "model",
           "category_label": "Model", "reason": "…", "solution": "…", "technical": "…",
           "recoverable": true},
 "detail": "…"}
```

Categories: `input`, `voice`, `language`, `model`, `engine`, `audio`, `export`, `storage`, `network`,
`permission`, `dependency`, `config`, `backend`, `internal`. A failed job carries the same object in
`error_info`.

## Error log and diagnostic checks

Every error returned by `/api/*`, every failed job and every failed check is also stored in the central error log
(redacted: no secrets, tokens, home folder or user name).

| Request | Purpose |
|---|---|
| `GET /api/errors?category=&source=&q=&limit=200` | Entries, newest first: `id`, `created_at`, `last_seen`, `count` (repeats within 10 min), `source` (`engine`, `interface`, `desktop`, `diagnostics`), `code`, `category`, `title`, `description`, `reason`, `solution`, `technical`, `context`, `app_version`, `platform` |
| `GET /api/errors/summary` | `total`, `by_category`, `latest_at`, category and source labels |
| `POST /api/errors` | Record an error caught by a client: `{"title", "code"?, "description"?, "category"?, "reason"?, "solution"?, "technical"?, "context"?}` → `201` |
| `DELETE /api/errors/{id}` · `DELETE /api/errors` | Delete one entry · clear the log |
| `POST /api/diagnostics/run` | Run the checks `{"only": ["engine", …]}` (empty = all): returns `checks[]` with `id`, `name`, `category`, `status` (`ok`, `warn`, `fail`), `summary`, `details[]`, `solution`, `elapsed_ms` |

Check ids: `system`, `dependencies`, `permissions`, `configuration`, `models`, `resources`, `engine`.

## Generate speech

`POST /api/tts` → `202 {"job_id", "history_id", "warnings": [...]}`

| Field | Type | Default | Range / values |
|---|---|---|---|
| `text` | string | required | 1 – 20,000 chars (2,000 in web mode) |
| `voice_id` | string | required | from `GET /api/voices`, e.g. `female-01` |
| `language` | string | `te` | any code from `GET /api/languages`; the voice must support it |
| `speed` | float | 1.0 | 0.5 – 2.0 |
| `volume` | float | 1.0 | 0.0 – 2.0 |
| `pitch` | float | voice or 0 | −8 – +8 semitones |
| `timbre` | float | voice or 0 | −4 – +4 (voice depth; negative = deeper) |
| `bass_db`, `treble_db` | float | voice or 0 | −12 – +12 dB |
| `noise_scale`, `noise_w` | float\|null | model default | 0 – 1.5 (expressiveness, rhythm variation) |
| `comma_pause_ms` | int | voice or 0 | 0 – 1500 |
| `speaker_mix` | array\|null | null | up to 4 `{"speaker", "weight"}` for multi-speaker models |
| `lexicon` | array\|null | voice | up to 500 `{"word", "say"}` replacements |
| `number_mode` | string\|null | `words` | `words` or `digits` |
| `spell_acronyms` | bool\|null | false | read NASA as N A S A |
| `pause_ms` | int | 350 | 0 – 3000 (between sentences) |
| `paragraph_pause_ms` | int | 800 | 0 – 5000 |
| `quality` | string | `standard` | `standard` (22.05 kHz), `high` (44.1 kHz/24-bit), `small` (16 kHz) |
| `formats` | string[] | `["mp3","wav"]` | any of `wav`, `mp3`, `flac` |
| `normalize_loudness` | bool | true | −18 LUFS, then limiter |
| `seed` | int\|null | null | null = the voice's fixed seed |

Every setting is optional. Unset settings come from the custom voice (if `voice_id` is one) and then from the
defaults. Validation errors are returned **before** a job is created: `400` for empty or too-long text, an
unsupported language or script, or bad settings; `404` for an unknown voice; `409` for a voice whose model is not
installed; `422` for malformed JSON.

`GET /api/jobs/{job_id}` → `{"status": "queued|running|done|failed|cancelled", "progress": 0–1, "message", "result", "error"}`

`result` when done:
```json
{"history_id": "…", "files": {"mp3": "/api/files/tts_20261223-181933_male-01_66b66cd9.mp3", "wav": "…"},
 "duration_s": 8.63, "sample_rate": 22050, "sentences": 4, "warnings": [],
 "stats": {"peak": 0.84, "rms_db": -18.0, "clipped_samples": 0}, "elapsed_s": 0.59,
 "normalized_text": "నమస్కారం! … రెండు వందల యాభై రూపాయలు …"}
```

`POST /api/jobs/{job_id}/cancel`: cancels between sentences. Nothing is saved.

`GET /api/files/{name}` streams a file. Add `?download=true` to send `Content-Disposition: attachment`.

### Batch conversion (local mode only)

| Endpoint | Purpose |
|---|---|
| `POST /api/batch` (multipart `file`: a `.zip`) | Reads the zip → `201` `{batch_id, file_name, scripts[] {path, output, chars, problem}, ready, total_chars, ignored[], ignored_count, max_scripts}`. Error `BATCH_ZIP_INVALID` if the zip is damaged, has no `.txt`/`.md` scripts or exceeds the limits (200 scripts, 2 MB per script, 50 MB of text, 100 MB upload). |
| `POST /api/batch/{batch_id}/start` | Body: `voice_id`, `language`, optional `speed`, `pitch`, `volume`, `pause_ms`, `quality`, `formats` (default `["mp3"]`) → `202` `{job_id, scripts}`. Poll `GET /api/jobs/{job_id}`: `result.items[]` has each script's `status` (`queued`, `running`, `done`, `failed`, `skipped`, `cancelled`), `problem`, `duration_s`, `files`, `history_id`; when finished `result.zip` = `{name, url}` and `result.summary`. Error `BATCH_EXPIRED` if the upload is older than 24 hours or was already converted. |
| `GET /api/batch-files/{name}` | Downloads the result zip (`VoiceGen-batch-YYYYMMDD-HHMMSS.zip`, also kept in the output folder). |
| `DELETE /api/batch/{batch_id}` | Discards an uploaded zip that will not be converted. |

### Example (Python)

```python
import json, time, urllib.request
B = "http://127.0.0.1:8790"
def call(path, body=None):
    req = urllib.request.Request(B + path, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"}, method="POST" if body else "GET")
    return json.load(urllib.request.urlopen(req))
job = call("/api/tts", {"text": "నమస్కారం!", "voice_id": "male-02", "language": "te", "formats": ["mp3"]})
while (j := call(f"/api/jobs/{job['job_id']}"))["status"] not in ("done", "failed", "cancelled"):
    time.sleep(0.3)
urllib.request.urlretrieve(B + j["result"]["files"]["mp3"], "out.mp3")
```

PowerShell users: use `Invoke-RestMethod` with `-ContentType "application/json; charset=utf-8"` and a UTF-8 body, e.g.
`[Text.Encoding]::UTF8.GetBytes($json)`; otherwise Windows may send Telugu text as `?`.

## Voices

- `GET /api/voices?gender=male|female&language=te|en|hi`: voice list with model, speaker, seed, languages, license,
  `kind` (`builtin`, `optional`, `reference-conditioned`), `non_commercial`, `license_warning`, `engine_ready`
- `GET /api/voices/{id}` · `GET /api/voices/{id}/preview` (MP3, generated once and cached)
- `GET /api/voices/similarity`: speaker-embedding similarity table
- `POST /api/voices/reference`: create a reference-conditioned voice (local mode only):
  `{"recording_id", "name", "gender", "languages", "reference_text", "consent": {"is_my_voice_or_have_permission": true, "speaker_name": "…", "will_not_impersonate": true, "understands_non_commercial": true}}`
  → `201`; `400` if any consent field is false
- `DELETE /api/voices/{id}`: only reference-conditioned voices

## Custom voices (Voice Studio)

- `GET /api/custom-voices`: the user's voices (each includes a `custom` record with all settings)
- `POST /api/custom-voices` → `201`. Body: `{"name", "description", "gender", "base_voice_id", "language", "style",
  "speaker_mix", "params": {speed, pitch, timbre, volume, bass_db, treble_db, noise_scale, noise_w, pause_ms,
  paragraph_pause_ms, comma_pause_ms, seed}, "pronunciation": {"lexicon", "number_mode", "spell_acronyms"},
  "preview_text"}`
- `PUT /api/custom-voices/{id}` (same body) · `PATCH /api/custom-voices/{id}/name` `{"name"}` ·
  `POST /api/custom-voices/{id}/duplicate` · `DELETE /api/voices/{id}`
- `GET /api/base-voices`: voices a custom voice can start from, with each model's speakers and measured pitch
- `POST /api/studio/preview` `{"text", "language", "base_voice_id", "speaker_mix", "params", "pronunciation"}` → job;
  the result's `url` is a short-lived file under `/api/scratch/`. It is not added to history.

## Languages and voice downloads (Flags)

- `GET /api/languages`: every language with native name, regions/countries and voice counts
- `GET /api/catalog[?language=de]`: Piper voices with size, speakers, licence, `supported`, `installed`, `bundled`
- `POST /api/catalog/{key}/install` → `202 {"job_id"}` (download job with progress, cancellable) or
  `{"installed": true}`
- `DELETE /api/catalog/{key}` → `{"removed", "affected_custom_voices"}`. Bundled voices cannot be removed.

## Recordings and training (local mode only)

- `GET /api/recordings`: files in `input/male` and `input/female`, with processing reports
- `POST /api/recordings/upload` (multipart: `gender`, `file`) → saved into `input/<gender>/`
- `POST /api/recordings/process[?gender=]`: background job that checks and processes every file
- `GET /api/training/status?gender=`: `can_start`, `reasons`, hardware, dependencies, dataset checks, runs
- `POST /api/training/start` `{"gender", "voice_name", "epochs", "batch_size"}` → `202`, or `409` with the reasons

## System

`GET /api/health` · `GET /api/config` (includes `platform`: `windows`/`linux`) · `GET /api/system` (CPU, RAM, disk, GPU, CUDA, warnings) ·
`GET /api/models` (install status and licenses) · `GET|PUT|DELETE /api/settings` (`DELETE` resets) ·
`GET /api/diagnostics` (personal paths redacted) · `GET /api/logs?lines=200` (redacted) ·
`GET /api/history?limit=&offset=&q=` · `DELETE /api/history/{id}?delete_files=true` · `DELETE /api/history` (all)

## Web mode

The following return `403` in web mode: upload, process, create/delete voice, training start, settings PUT and history
DELETE. `POST /api/tts` and preview generation are rate-limited per IP (`429` with a `Retry-After` header).

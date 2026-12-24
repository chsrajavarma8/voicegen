# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please **do not** open a public issue. Use the repository host's private vulnerability reporting (on GitHub:
*Security → Report a vulnerability*). Include steps to reproduce and the impact. We aim to acknowledge reports within
7 days.

## Design notes

- By default the server listens on **127.0.0.1 only**. It has no authentication: do not expose local mode to a network.
  In local mode it also rejects requests whose `Host` header is not 127.0.0.1, localhost or [::1] (DNS-rebinding
  protection) and sends no CORS headers, so other websites cannot use it.
- Desktop app: the Electron window is sandboxed with context isolation and no Node.js access. A preload bridge
  exposes only opening web, mailto and tel links, opening VoiceGen's own folders, copying text, and the version.
  Links to other sites open in the default browser. The engine picks a random free port, listens on 127.0.0.1 and
  exits when the window process ends.
- Logs and diagnostics replace your user folder with `~` and never include typed text, audio or tokens.
- `--web` mode is for network exposure. It adds per-IP rate limits and text limits, and disables uploads, voice
  creation, training, settings changes and history deletion. Put it behind a reverse proxy with HTTPS and, if needed,
  authentication.
- File downloads are restricted to names matching `[A-Za-z0-9_.-]+\.(wav|mp3|flac)` inside `outputs/`, so paths
  cannot escape that folder.
- Uploads are size-limited (`VOICEGEN_MAX_UPLOAD_MB`), saved under `input/<gender>/` with a sanitised name, and never executed.
- Models are downloaded from pinned revisions and verified with SHA-256 or MD5 (Piper catalogue) before use.
- Training runs in a separate subprocess with fixed arguments; no user text reaches a shell.
- No telemetry and no calls to external services at run time.

## Misuse

Reports of impersonation or fraud using this software are also welcome through the same channel. See
docs/VOICE_CONSENT.md.

## Dependency audit (V1.0.0, 2026-12-24)

- `pip-audit -r requirements.txt`: one finding, CVE-2026-137940 in Pillow 13.0.0 (no fixed release yet). Pillow is
  installed only as a matplotlib dependency in development setups, is excluded from the packaged engine
  (`desktop/backend/voicegen-engine.spec`) and VoiceGen never uses `ImageMath`. Not exploitable in VoiceGen.
- `npm audit --omit=dev` (interface code shipped in the app): 0 vulnerabilities.
- `npm audit --omit=dev` in `desktop/` (desktop shell code shipped in the app): 0 vulnerabilities.
- `npm audit` in `desktop/` including build tools: advisories in `tar` (high) and `minimatch` (moderate) inside
  electron-builder 26.18.0, which has no compatible fixed release yet. They are build-time tools that only unpack
  Electron's own checksum-verified downloads, and they are not shipped in the packages.

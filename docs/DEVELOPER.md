# VoiceGen developer guide

Building, running, testing and releasing VoiceGen from source on **Windows** and **Ubuntu**. To install and use the
app, read [INSTALL.md](INSTALL.md) instead.

Commands are run from the repository root unless a `cd` says otherwise. Windows commands are for PowerShell; Ubuntu
commands for bash.

## 1. Required software

| Software | Version used for V1.0.0 | Needed for | Official download |
|---|---|---|---|
| Git | 2.40+ | cloning | <https://git-scm.com/downloads> (Ubuntu: `sudo apt install git`) |
| Python | **3.12** (3.10–3.12 work; newer is not supported by all wheels) | engine, tests, freezing | Windows: <https://www.python.org/downloads/windows/> (tick *Add to PATH* and *py launcher*). Ubuntu 24.04: `sudo apt install python3.12 python3.12-venv`; 22.04: <https://www.python.org/downloads/source/> or the deadsnakes PPA |
| Node.js | 20 LTS or newer, with npm | interface, desktop shell, tests | <https://nodejs.org/en/download> |
| Google Chrome | current | Windows browser tests (installed Chrome) | <https://www.google.com/chrome/> |
| Ubuntu build/test packages | — | DEB/AppImage build and tests | `sudo apt install build-essential xvfb libfuse2t64` (22.04: `libfuse2`) |
| Visual Studio Build Tools (C++) | 2022 | only `setup.py --with-training` on Windows | <https://visualstudio.microsoft.com/visual-cpp-build-tools/> |

Not needed: a GPU, Rust, Docker (optional server image only) or a code-signing certificate (see
[Code signing](#code-signing)).

```bash
git --version
python --version        # Windows: py -3.12 --version
node --version && npm --version
```

## 2. Get the code and install

```bash
git clone https://github.com/chsrajavarma8/voicegen.git
cd voicegen
python setup.py          # Windows: py -3.12 setup.py
```

`setup.py` creates `.venv`, installs `requirements.txt` (CPU only, no PyTorch) and downloads about 440 MB of voice
models (resumable, every file checked against a pinned SHA-256). Then install the development tools:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt        # Windows: .venv\Scripts\python -m pip install -r requirements-dev.txt
```

`setup.py` options: `--with-hindi`, `--with-parler`, `--with-omnivoice`, `--with-training`, `--with-asr`,
`--model <id>`, `--check` (verify checksums only), `--skip-frontend`, `--rebuild-frontend`.

## 3. Configure (optional)

Copy `.env.example` to `.env`. All settings are optional and use the `VOICEGEN_` prefix: `VOICEGEN_PORT`
(default 8790), `VOICEGEN_DATA_DIR`, `VOICEGEN_OUTPUT_DIR`, `VOICEGEN_MODELS_DIR`, `VOICEGEN_BUNDLED_MODELS_DIR`,
`VOICEGEN_WEB_MODE`, `VOICEGEN_INFERENCE_THREADS`, `VOICEGEN_LOG_LEVEL`. `.env` is git-ignored; never commit it.

## 4. Run

```bash
.venv/bin/python main.py                       # browser version at http://127.0.0.1:8790 (next free port if taken)
.venv/bin/python main.py --port 9000 --no-browser
```

Interface with hot reload (backend running on 8790):

```bash
cd frontend && npm ci
VOICEGEN_BACKEND=http://127.0.0.1:8790 npm run dev      # PowerShell: $env:VOICEGEN_BACKEND="http://127.0.0.1:8790"; npm run dev
```

Desktop shell, unpackaged (needs the frozen engine from step 6): `cd desktop && npm ci && npm start`.

## 5. Architecture

```
┌──────────── Electron shell (desktop/main.js) ────────────┐
│ single instance · splash · window state · error page     │
│ starts ──► voicegen-engine (PyInstaller, desktop/backend)│
│            FastAPI on 127.0.0.1:<free port>              │
│            ├─ /api/*  TTS jobs, voices, history, errors, │
│            │          diagnostics, settings, catalogue   │
│            └─ /       React interface (frontend/dist)    │
│ preload.js: window.voicegen bridge (folders, clipboard,  │
│             external links) — no Node in the renderer    │
└──────────────────────────────────────────────────────────┘
```

- **Engine** (`voicegen/`): Piper VITS voices on ONNX Runtime (CPU), text normalisation, audio processing, SQLite
  history and error log, JSON settings and custom voices in the data folder.
- **Shell** (`desktop/main.js`): picks a free port, starts the engine hidden with `VOICEGEN_DESKTOP=true` and the
  platform's folders, restarts it after a crash, stops it on exit. The engine also exits on its own when the shell
  process disappears (`--parent-pid`).
- **Folders:** Windows `%APPDATA%\VoiceGen` (data), `%LOCALAPPDATA%\VoiceGen` (caches), `Documents\VoiceGen`
  (audio). Ubuntu `~/.config/VoiceGen`, `~/.cache/VoiceGen`, `~/Documents/VoiceGen`.
- **Error log:** `voicegen/errorlog.py` records every API error, failed background job, failed check, interface error
  (`POST /api/errors`) and shell error (`logs/shell-errors.jsonl`, imported at engine start). Everything passes
  through `voicegen/privacy.py` (secrets, tokens, home folder, user name removed). Logs use the same redactor.
- **Diagnostics:** `voicegen/diagnostics.py` (system, components, permissions, configuration, models, resources,
  engine); the audio-device check runs in the window (`frontend/src/pages/Errors.tsx`).

## 6. Build the desktop app and packages

PyInstaller does not cross-compile: build the Windows installer on Windows and the Ubuntu packages on Ubuntu
(22.04 recommended, so the result also runs on 24.04).

**Windows installer:**

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.\scripts\build_release.ps1
```

Result: `desktop\release\VoiceGen-Setup-1.0.0.exe` and `SHA256SUMS.txt`; `desktop\release\win-unpacked` is the
unpacked app. Steps: build interface → speed calibration → stage bundled voices → PyInstaller → DLL check →
electron-builder (NSIS).

**Ubuntu DEB + AppImage:**

```bash
.venv/bin/python -m pip install pyinstaller==6.22.3
bash scripts/build_release.sh
```

Result: `desktop/release/voicegen_1.0.0_amd64.deb`, `VoiceGen-1.0.0-x86_64.AppImage`, `SHA256SUMS-linux.txt`.
Steps: build interface → stage bundled voices → PyInstaller → `ldd` check of every shared library → electron-builder
(deb, AppImage). The GitHub workflow *Ubuntu packages* (`.github/workflows/linux-packages.yml`, run manually or on a
`v*` tag) does the same on a clean Ubuntu 22.04 runner and then tests the packages on 22.04 and 24.04.

Packaging details (`build` section of `desktop/package.json`):

- **Windows:** per-user NSIS installer, no admin rights, folder choice, desktop + Start menu shortcuts, GPL licence
  page, uninstaller; user data kept on uninstall.
- **Ubuntu DEB:** installs to `/opt/VoiceGen`, `/usr/bin/voicegen`, a desktop entry (`voicegen.desktop`, category
  AudioVideo) and hicolor icons; on Ubuntu 24.04 the post-install script adds the AppArmor profile Electron's sandbox
  needs; `apt remove` removes all of it. Recommends `fonts-noto-core` for Indic scripts.
- **AppImage:** single portable file; needs FUSE 2.
- **Bundled voices:** only registry packages with `bundle=True` (`voicegen/models/registry.py`); set it only for
  models whose licence clearly allows redistribution, and update THIRD_PARTY_LICENSES.
- **Icon:** `scripts/make_icon.py` regenerates `desktop/build/icon.ico` and `icon.png` (512 px).

### Code signing

Unsigned Windows builds work but trigger SmartScreen. With an OV/EV certificate (or Azure Trusted Signing) in the
publisher's name:

```powershell
$env:CSC_LINK = "C:\path\to\certificate.pfx"; $env:CSC_KEY_PASSWORD = "<password>"   # never commit these
.\scripts\build_release.ps1                                 # prints "Code signing: ON"
Get-AuthenticodeSignature desktop\release\VoiceGen-Setup-1.0.0.exe | Format-List Status, SignerCertificate
```

V1.0.0 is unsigned: no certificate exists yet.

## 7. Quality checks and tests

| Check | Command |
|---|---|
| Python lint | `.venv/bin/python -m ruff check .` |
| Python formatting | `.venv/bin/python -m ruff format --check .` (apply: without `--check`) |
| Interface lint | `cd frontend && npm run lint` (Oxlint) |
| Interface formatting | `cd frontend && npm run format:check` (Prettier; apply: `npm run format`) |
| Type checking | `cd frontend && npm run typecheck` |
| Backend tests | `.venv/bin/python -m pytest -q` (~1 min) |
| Interface end-to-end tests | `cd frontend && npx playwright test` (Windows uses installed Chrome; elsewhere `npx playwright install chromium` and `VOICEGEN_E2E_BROWSER=chromium`) |
| Production build | `cd frontend && npm run build` |
| Python dependency audit | `.venv/bin/python -m pip_audit -r requirements.txt` |
| npm dependency audit | `cd frontend && npm audit --omit=dev`; `cd desktop && npm audit` |
| Desktop smoke test | `cd desktop && npm run smoke` (unpackaged) or `node test/smoke.mjs <path to VoiceGen.exe or /opt/VoiceGen/voicegen>` |

Ubuntu runs the desktop smoke test under a virtual display: `xvfb-run -a node test/smoke.mjs /opt/VoiceGen/voicegen`.

What the tests cover:

- **Backend (pytest):** text normalisation in several languages; every built-in voice and format; every Voice Studio
  control changes the audio measurably; custom-voice persistence; history; structured errors; error log (recording,
  de-duplication, cap, filters, shell-error import, API); redaction of secrets and personal paths; every diagnostic
  check, including damaged settings, damaged models and unwritable folders; catalogue downloads and network failures;
  extra text processors and exact speed.
- **Interface (Playwright):** navigation through all six sections without horizontal overflow at 1366 and 800 px;
  generation, cancel, validation errors; history; the full custom-voice lifecycle; Flags search; settings
  persistence and reset; Errors (checks, log details, copy with secrets removed, search, delete, clear); Help (per-OS
  setup, troubleshooting search); About links.
- **Desktop smoke test:** start-up time, title, bridge, exactly one engine process, Telugu generation, audio files and
  database in the data folders, clipboard, link blocking, no Node in the renderer, engine crash → restart prompt →
  recovery, Help/About, all 8 diagnostic checks without failures, engine stopped after closing. `--expect-persisted`
  checks that a custom voice and history survive a restart.

Lint exceptions (`frontend/.oxlintrc.json`): the custom select, switch, segmented control and dialog are deliberate
ARIA widgets (listbox with `aria-activedescendant`, `role="switch"` labelled by `<label for>`, Esc-closable dialog),
so the "prefer native element" a11y rules are off; the React-Compiler-style rules (`set-state-in-effect`,
`immutability`) are off because the app is not compiled with React Compiler and its effects load data.

**Windows installer test (fresh install, persistence, uninstall):**

```powershell
$setup = (Resolve-Path desktop\release\VoiceGen-Setup-1.0.0.exe).Path
$app = "$env:LOCALAPPDATA\Programs\VoiceGen"
Start-Process $setup -ArgumentList "/S"
while (-not (Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall | Get-ItemProperty | Where-Object DisplayName -eq "VoiceGen 1.0.0")) { Start-Sleep 2 }
$env:VG_SMOKE_DIR = "$env:TEMP\vg-persist"
node desktop\test\smoke.mjs "$app\VoiceGen.exe" --keep-data
node desktop\test\smoke.mjs "$app\VoiceGen.exe" --expect-persisted --no-crash
node desktop\test\smoke.mjs "$app\VoiceGen.exe" --clean-env --no-crash     # bare environment: no Python/Node on PATH
Remove-Item Env:VG_SMOKE_DIR
Start-Process "$app\Uninstall VoiceGen.exe" -ArgumentList "/S"
while (Test-Path "$app\VoiceGen.exe") { Start-Sleep 2 }
```

**Ubuntu package test:** see the `verify` job in `.github/workflows/linux-packages.yml` (apt install, desktop-file
validation, smoke tests, persistence, default folders, AppImage, `apt remove`).

**Continuous integration** (`.github/workflows/ci.yml`): ruff, pytest and the build on Ubuntu 24.04 and Windows;
Playwright on Ubuntu; Oxlint, Prettier and tsc; pip-audit and npm audit.

## 8. Verify a build

```powershell
Get-FileHash desktop\release\VoiceGen-Setup-1.0.0.exe -Algorithm SHA256
(Get-Item desktop\release\win-unpacked\VoiceGen.exe).VersionInfo | Format-List ProductName, ProductVersion
.venv\Scripts\python setup.py --check
```

```bash
sha256sum -c desktop/release/SHA256SUMS-linux.txt
dpkg-deb --info desktop/release/voicegen_1.0.0_amd64.deb
dpkg-deb --contents desktop/release/voicegen_1.0.0_amd64.deb | grep -E 'voicegen.desktop|voicegen-engine$'
.venv/bin/python -c "import voicegen; print(voicegen.__version__)"      # 1.0.0
```

## 9. Versioning and releases

The version is **1.0.0** in `voicegen/__init__.py`, `frontend/package.json`, `desktop/package.json`,
`desktop/backend/version_info.txt` and `CHANGELOG.md`; they must always match. Do not change it without a release
decision by the maintainer.

Publishing (maintainer only):

1. Run every check in section 7 and both package builds with their verification.
2. Tag the verified commit: `git tag -a v1.0.0 -m "VoiceGen V1.0.0"` and push the tag.
3. Create the GitHub release *VoiceGen V1.0.0* with `docs/RELEASE_NOTES_V1.0.0.md` and attach
   `VoiceGen-Setup-1.0.0.exe`, `voicegen_1.0.0_amd64.deb`, `VoiceGen-1.0.0-x86_64.AppImage` and a combined
   `SHA256SUMS.txt`. (GitHub allows assets up to 2 GB.)

## 10. Project layout

| Path | Contents |
|---|---|
| `voicegen/api/app.py` | FastAPI app: every endpoint, structured errors, settings, diagnostics, error log API |
| `voicegen/errorlog.py`, `privacy.py`, `diagnostics.py` | Central error log, redaction, diagnostic checks |
| `voicegen/inference/` | TTS pipeline and background jobs |
| `voicegen/models/` | Piper engine (speaker mixing, calibration), model registry, voice catalogue, downloader |
| `voicegen/text/` | Language validation, number/date normalisation, sentence splitting, samples |
| `voicegen/audio/` | Loudness, limiter, EQ, voice depth, file I/O |
| `voicegen/voices/` | Voice library (built-in, downloaded, custom) and measurements |
| `voicegen/errors.py` | Error catalogue (title, description, category, reason, solution, technical details) |
| `frontend/src/` | React interface: `pages/` (Home, VoiceStudio, Flags, Errors, Settings, Help), `components/` |
| `desktop/` | Electron shell, engine entry point and PyInstaller spec, packaging configuration, smoke tests |
| `scripts/` | Catalogue, calibration, staging, icon, DLL check and release build scripts |
| `tests/` | Backend tests; `frontend/e2e/` has the interface tests |
| `.github/workflows/` | CI and Ubuntu package build/verification |

The HTTP API is described in [API.md](API.md); model choices and licences in [MODELS.md](MODELS.md).

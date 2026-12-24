# Changelog

All notable changes to VoiceGen are documented here. Versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] – 2026-12-24

First release as **VoiceGen**, a desktop application for Windows and Ubuntu. The project was previously developed as
"OpenVoice Studio", a browser-based tool started with `python main.py`. Its functionality is preserved.

### Added
- **Batch conversion (zip of scripts):** on Home, upload a `.zip` of `.txt`/`.md` scripts; VoiceGen lists them with
  any problems, converts each with the chosen language, voice and settings, keeps going when one fails, and returns
  one `.zip` of audio named after the scripts (folders kept) with `VoiceGen-batch-report.csv`. Every script is also
  added to History. The zip is read in memory only, nothing in it is executed, and file counts, sizes, compression
  ratio (zip bombs) and output names (no `..` or absolute paths) are checked.
- **Ubuntu 22.04 / 24.04 packages:** a DEB package (installs to `/opt/VoiceGen` with a menu entry, icons, the
  `voicegen` command and the AppArmor profile Ubuntu 24.04 needs; `apt remove` uninstalls cleanly) and a portable
  AppImage. Data in `~/.config/VoiceGen`, caches in `~/.cache/VoiceGen`, audio in `~/Documents/VoiceGen`.
- **Errors section:** one central error log for the engine, the interface and the desktop app, with timestamp,
  category, explanation, possible cause, solution, diagnostic details (code, where, version, OS), repeat count,
  search, category and source filters, **Copy error details**, delete and clear. A badge in the menu shows new errors.
- **Diagnostic checks:** operating system, required components (ONNX Runtime, Piper, espeak-ng data, MP3 support,
  optional language processors), folder permissions, saved settings and custom voices, voice model files, memory and
  disk, audio playback devices, and a real test generation; failed checks are added to the error log.
- **Redaction everywhere:** logs, the error log, diagnostics and copied reports never contain passwords, tokens, API
  keys, credentials in URLs, the home folder or the user name (`voicegen/privacy.py`, also in the desktop shell).
- **Help section** with Setup (requirements, Windows and Ubuntu installation, first-time configuration, voice
  downloads, files, update/uninstall), searchable Troubleshooting, and About with an honest table of what each voice
  control does (model parameter vs. audio processing; no cloning or training).
- Interface errors (script errors, a crashed page, an unreachable engine) are recorded in the error log; a crashed
  page shows an error card instead of a blank window.
- Continuous integration: lint, formatting, type checks, tests and dependency audits on Ubuntu and Windows; Ubuntu
  packages built on 22.04 and verified by installing them on 22.04 and 24.04.
- `docs/INSTALL.md` for end users; ruff, Oxlint and Prettier configurations.
- **Windows desktop app and installer.**
  - Electron shell with a bundled, frozen speech engine; no Python, Node.js or browser needed.
  - Per-user NSIS installer (`VoiceGen-Setup-1.0.0.exe`) with desktop and Start menu shortcuts, a licence page
    and an uninstaller.
  - Single-instance app with splash screen, clean engine shutdown, a startup error page with copyable details, and
    restart after an engine crash.
- **New interface** (React, TypeScript, Tailwind CSS 4):
  - sections Home, Voice Studio, Flags, Settings and About;
  - light and dark theme, reduced-motion option, custom scrollbars;
  - keyboard-accessible dropdowns, dialogs and sliders;
  - a waveform player.
- **Home workspace:** text, language, voice, adjustments, generate with progress and cancel, playback, downloads,
  "show the text as it was read" and Ctrl + Enter. **History** sits on Home with search, playback, download, reuse,
  delete and delete all.
- **Voice Studio:**
  - create, preview, save, edit, rename, duplicate and delete named custom voices built on any installed voice;
  - speaker blending, a new voice mixed from the speaker identities of multi-speaker models;
  - pitch, voice depth, warmth and brightness EQ, exact speed, expressiveness, rhythm variation, repeatable
    takes and volume;
  - sentence, paragraph and comma pauses;
  - pronunciation: word replacements, digits mode, spelled-out abbreviations;
  - style presets that set the sliders.
- **Flags:** 58 languages and their countries with flags, searchable by name, native name or code.
  - All 189 Piper voices in 58 languages from a pinned catalogue, with MD5 verification, progress, cancel and removal,
    including the Japanese, Chinese, Thai, Hebrew, Lithuanian and letter-based Ukrainian voices.
  - Each voice's licence is shown, and non-commercial voices are marked.
- **English voices:** 6 speakers from en_US-libritts_r and the British en_GB-cori voice. They were selected by
  measured pitch and Whisper intelligibility.
- **Structured errors everywhere:** title, description, category, reason, solution, technical details and
  **Copy error details**.
- **System information** with personal paths redacted, a log viewer, and buttons to open folders.
- **Persistent settings:** default language, voice, adjustments and formats, theme, autoplay, deleting files with
  history.
- Language support for numbers as words in Telugu, English, Hindi, Hebrew and Ukrainian. Other languages use their
  text processor's own reading.
- Chinese and Japanese text is split into sentences at 。！？ (no space needed); long text without spaces is split safely.
- The splash screen explains a slow first start (Windows checking the new files).
- `scripts/check_dlls.py`: the release build fails if the engine needs a DLL that is neither shipped nor part of Windows.
- Code signing is ready: set `CSC_LINK` and `CSC_KEY_PASSWORD` and the build signs every executable.

### Changed
- Diagnostics moved from Settings to the Errors section; About became Help (Setup, Troubleshooting, About); `/about`
  links still work.
- About has a step-by-step **How to use VoiceGen** guide (install, open, make speech, custom voices, more
  languages), keyboard shortcuts, and **Where your files are** with buttons that open each folder.
- Dropdown search: no border around the search box, every typed word must match the start of a word ("male 03"
  finds Male Voice 03 and "male" no longer matches "Female"), and the search is cleared when a list closes.
- Removed from the desktop app: the "From recordings" tab (that engine is not included) and the developer-only
  voice-similarity table in Settings.
- Renamed from OpenVoice Studio to VoiceGen (package `voicegen`, environment prefix `VOICEGEN_`).
- Speed is exact: VoiceGen reads each phoneme's predicted duration from the voice and solves for the speed setting,
  so 0.5× and 2× give half and double the length (English within 1 %, Telugu within about 3 %).
- Voice depth no longer changes the length of the speech.
- Voice previews of custom voices refresh when the voice changes.
- Downloaded and custom voices are stored in the user data folder in the desktop app; bundled voices are read-only.

### Fixed
- Seeds for downloaded voices are stable across restarts (CRC32 instead of Python's per-process `hash()`).
- Hindi voice licences corrected: pratham and priyamvada are CC BY-NC-SA 4.0 (non-commercial); rohan is under the
  IIT Madras EULA.
- en_US-arctic is marked "verify licence" (it contains unlicensed speakers).
- Voice catalogue paths with non-ASCII characters download correctly.

### Licences
- VoiceGen remains GPL-3.0-or-later.
- The installer includes only voices trained on CC BY 4.0 or CC BY-SA 4.0 data. te_IN-maya, whose IIT Madras EULA
  terms are unverified, is a download instead.
- THIRD_PARTY_LICENSES lists every component in the installer.

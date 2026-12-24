# VoiceGen

**Offline text to speech for Windows and Ubuntu.** Type or paste text and VoiceGen reads it aloud in a natural
voice, entirely on your own computer. Telugu and English voices are included; Hindi and 55 more languages are free
downloads inside the app. Voice Studio lets you design, save and reuse your own voices.

Version **V1.0.0** · Windows 10/11 and Ubuntu 22.04/24.04 (64-bit) · Licence GPL-3.0-or-later ·
[Download](https://github.com/chsrajavarma8/voicegen/releases/tag/v1.0.0) ·
[Installation guide](docs/INSTALL.md) · [Developer guide](docs/DEVELOPER.md)

![Home: text, language and voice, adjustments and history](docs/screenshots/home.png)

## Contents

- [Features](#features)
- [Download and install](#download-and-install)
- [System requirements](#system-requirements)
- [Using VoiceGen](#using-voicegen)
- [Voice Studio: your own voices](#voice-studio-your-own-voices)
- [What the voice controls really do](#what-the-voice-controls-really-do)
- [Languages and Flags](#languages-and-flags)
- [Errors and diagnostics](#errors-and-diagnostics)
- [Where your files are](#where-your-files-are)
- [Privacy](#privacy)
- [Troubleshooting](#troubleshooting)
- [Building from source](#building-from-source)
- [Licences and third-party notices](#licences-and-third-party-notices)
- [Author](#author)

## Features

- **Private and offline.** Text and audio never leave your computer. No account, no cloud service, no telemetry.
  The internet is used only when you choose to download an extra voice.
- **17 voices included:** 10 Telugu and 7 English (six American, one British). 189 voices in 58 languages can be
  downloaded from the **Flags** section, each with its licence shown first.
- **Reads real text well:** numbers, dates, times, percentages and currency (₹, $, €, £) as words; abbreviations
  expanded; punctuation sets the pauses; long documents split into sentences.
- **Voice Studio:** create, preview, save, edit, rename, duplicate and delete your own voices built on any installed
  voice: pitch, speed, depth, warmth, brightness, expression, rhythm, pauses, pronunciation, speaker blending and
  speaking-style presets. Saved voices appear on Home and survive restarts.
- **Home workspace** with generation **history** on the same page: search, play, download, reuse and delete.
- **Batch conversion:** upload a `.zip` of text scripts and get every script spoken in one go, returned as a single
  `.zip` of audio files named after the scripts (folders kept), with a per-script report.
- **Export** to MP3, WAV and FLAC with loudness levelling and clipping protection.
- **Errors section:** every problem is recorded with time, category, explanation, likely cause, technical details and
  a solution; one click copies a report. **Diagnostic checks** test the engine, voice models, components, folder
  permissions, settings, memory/disk and audio devices.
- **Help section** in the app: setup for each operating system, voices, searchable troubleshooting, and an honest
  list of what each voice control does.
- Light and dark theme, keyboard navigation, reduced motion, responsive layout.

## Download and install

Download from the official release page only:
**<https://github.com/chsrajavarma8/voicegen/releases/tag/v1.0.0>**

| System | File | Install |
|---|---|---|
| Windows 10/11 (64-bit) | `VoiceGen-Setup-1.0.0.exe` | Run it → “Only for me” (no admin rights) → Finish. Desktop and Start menu shortcuts are created. |
| Ubuntu 22.04/24.04 (64-bit) | `voicegen_1.0.0_amd64.deb` | `sudo apt install ./voicegen_1.0.0_amd64.deb`, then open **VoiceGen** from the application menu. |
| Ubuntu (portable) | `VoiceGen-1.0.0-x86_64.AppImage` | `chmod +x VoiceGen-1.0.0-x86_64.AppImage` and run it (needs `libfuse2t64` on 24.04 / `libfuse2` on 22.04). |

Verify the download (optional) against `SHA256SUMS.txt` from the release:

```powershell
Get-FileHash .\VoiceGen-Setup-1.0.0.exe -Algorithm SHA256         # Windows PowerShell
```

```bash
sha256sum -c SHA256SUMS.txt --ignore-missing                       # Ubuntu
```

**Windows SmartScreen:** the installer is not code-signed yet, so Windows may say *“Windows protected your PC”*.
Choose **More info → Run anyway** after checking you downloaded it from the link above.

Step-by-step instructions, updating and uninstalling: **[docs/INSTALL.md](docs/INSTALL.md)**.
Nothing else needs to be installed: Python, Node.js, a browser or a terminal are not required to use the app.

## System requirements

| | Minimum |
|---|---|
| Operating system | Windows 10 or 11, 64-bit · Ubuntu 22.04 LTS or 24.04 LTS, 64-bit (x86-64) |
| Processor | Any 64-bit x86 CPU from the last ~10 years. Speech runs on the CPU; no graphics card is used |
| Memory | 4 GB RAM (8 GB recommended; about 1 GB is used while speaking) |
| Disk | About 1.6 GB for the app and included voices, plus 60–80 MB per downloaded voice |
| Internet | Only to download VoiceGen and optional extra voices |

Other Linux distributions and macOS are not supported releases. The source version may run there.

## Using VoiceGen

1. On **Home**, choose a **Language** and a **Voice** (including your own). **Hear voice** plays a sample.
2. Type or paste your text (up to 20,000 characters). A blank line between paragraphs gives a longer pause.
3. Optionally change speed, pitch, volume, sentence pause, quality and output formats.
4. Press **Generate speech** (**Ctrl + Enter**). A progress bar shows how far along it is; **Cancel** stops it.
5. Play the result on the waveform or download it. **Show the text as it was read** shows how numbers and
   abbreviations were spoken.
6. **History** below the workspace lists every result: search, play, download, reuse the text, delete one or all.

### Many scripts at once (zip)

![Batch conversion of a zip of scripts](docs/screenshots/batch.png)

1. Save each script as a `.txt` file (UTF-8; `.md` also works) and put them in a folder; sub-folders are fine.
2. Zip the folder: Windows: right-click → **Send to → Compressed (zipped) folder**; Ubuntu: right-click →
   **Compress… → .zip**.
3. On **Home**, switch to **Zip of scripts**, choose the language, voice, adjustments and output formats, then choose
   or drop the zip. VoiceGen lists every script and any problem (empty, not UTF-8, too long).
4. Press **Convert N scripts**. Each script is converted in turn with progress; **Cancel** stops after the current
   sentence. A script that fails is reported and the others continue.
5. **Download all** gives one zip: `chapter1.txt` → `chapter1.mp3`, same folders, plus `VoiceGen-batch-report.csv`.
   The zip is also saved in the output folder and every script is in History.

Limits: up to 200 scripts, 20,000 characters each, 50 MB of text, 100 MB zip. Only `.txt` and `.md` files are read;
anything else in the zip (programs, documents, images) is listed as ignored and never opened or run.

**Settings** holds the defaults for Home, appearance, folders and the installed models. Everything is saved on your
computer and kept after restarting and updating.

## Voice Studio: your own voices

![Voice Studio editor](docs/screenshots/studio.png)

1. Open **Voice Studio** → **New voice**, pick a base voice (built-in or downloaded) and a name.
2. Optionally pick a speaking style (Neutral, Calm, Lively, Narration, Announcer); it only moves the sliders.
3. Shape the voice and press **Preview** to hear unsaved settings.
4. Press **Create voice**. It is saved permanently and appears in the Home voice list (**Use on Home**).

Saved voices can be edited (**Save changes** or **Save as new**), renamed, duplicated and deleted. Leaving with
unsaved changes asks first.

**Voice design, not voice cloning.** VoiceGen does not copy a real person's voice from recordings and does not train
models. A custom voice is a saved set of settings applied to an existing voice model. A pitch or speed change is
never presented as a new person. See [docs/VOICE_CONSENT.md](docs/VOICE_CONSENT.md).

## What the voice controls really do

| Control | Range | How it works | Kind |
|---|---|---|---|
| Speed | 0.5×–2× | Model input (length scale), solved per sentence from the voice's own phoneme durations: English within 1 %, Telugu within about 3 % | Model |
| Expression | per voice | Model input (noise scale): how much intonation varies | Model |
| Rhythm variation | per voice | Model input (noise width): how much syllable lengths vary | Model |
| Variation (take) | seed | A different, repeatable take of the same voice | Model |
| Speaker blend | up to 4 speakers | Mixes speaker embeddings of multi-speaker models (English US, Telugu 06–10) | Model |
| Pitch | −8 to +8 semitones | Phase-vocoder pitch shift after synthesis | Audio processing |
| Voice depth | ± semitones | Synthesises longer/shorter, then resamples: pitch and resonances move together | Audio processing |
| Warmth / brightness | ±12 dB | Bass shelf at 250 Hz, treble shelf at 3.5 kHz | Audio processing |
| Volume | 0–200 % | Gain after loudness levelling, then a limiter | Audio processing |
| Pauses | ms | Silence between sentences, paragraphs and extra at commas | Text/audio |
| Pronunciation | — | Word replacements, numbers as words or digits, spelled-out abbreviations | Text |

Large pitch or depth changes sound less natural, because they are applied to the audio rather than learned by
the model. Nothing runs on a GPU; a graphics card does not change quality or speed.

## Languages and Flags

![Flags section](docs/screenshots/flags.png)

**Flags** lists every supported language and country with its flag. Search by English name (“German”), native name
(“Deutsch”) or code (“de”, “de-DE”). Open a language to see its voices with size, speakers and **licence**, and
**Download** or **Remove** them. Downloads are checked against published checksums and then work offline. Voices for
**non-commercial use only** are marked before download and whenever they are used.

## Errors and diagnostics

![Errors: diagnostic checks and the error log](docs/screenshots/errors.png)

The **Errors** section is the single place for problems:

- **Error log:** every error of the engine, the interface and the desktop app with timestamp, category, what
  happened, possible cause, suggested solution and diagnostic details (code, where it happened, version, OS).
  Search and filter by category or source, delete entries or clear the log. **Copy error details** produces a
  ready-to-paste report.
- **Diagnostic checks:** operating system, required components, folder permissions, saved settings, voice model
  files, memory and disk, audio playback devices, and a real test generation.
- **System information** and the recent log, with **Copy system information**.

Reports and logs never contain the text you typed, passwords, tokens, API keys or your user name: they are removed
before anything is written (see `voicegen/privacy.py`).

## Where your files are

| What | Windows | Ubuntu |
|---|---|---|
| Generated audio | `Documents\VoiceGen` | `~/Documents/VoiceGen` |
| Custom voices, history, settings, downloaded voices, error log | `%APPDATA%\VoiceGen` | `~/.config/VoiceGen` |
| Logs | `%APPDATA%\VoiceGen\logs` | `~/.config/VoiceGen/logs` |
| Window caches | `%LOCALAPPDATA%\VoiceGen` | `~/.cache/VoiceGen` |
| Program | `%LOCALAPPDATA%\Programs\VoiceGen` | `/opt/VoiceGen` (DEB) or the AppImage file |

Uninstalling removes the program, shortcuts and menu entries and **keeps** your data; delete the folders above to
remove it as well.

## Privacy

- The speech engine listens on `127.0.0.1` only and refuses requests whose `Host` is not this computer.
- No analytics, no crash upload, no account. Network access happens only for voice downloads you start and links
  you open.
- Logs and the error log are redacted (secrets, tokens, home folder, user name) and never include your text.

## Troubleshooting

Start with **Errors → Run checks**; each failed check says what to do. The in-app **Help → Troubleshooting** page and
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) cover the common problems:

| Problem | What to do |
|---|---|
| “Windows protected your PC” | **More info → Run anyway** (unsigned installer). |
| “The speech engine did not start” | Wait, press **Try again**, allow VoiceGen in antivirus/firewall (127.0.0.1 only). |
| AppImage does not start (Ubuntu) | Install `libfuse2t64` (24.04) or `libfuse2` (22.04) and `chmod +x` it, or use the DEB. |
| No sound | Run the checks (Audio playback lists devices), check the system output device and volume. |
| “This text cannot be read by the selected voice” | Choose the language that matches the text’s script. |
| A voice download fails | Check the connection and disk space; press Download again (partial files resume). |
| Audio cannot be saved | Allow VoiceGen in Windows *Controlled folder access*; on Ubuntu check ownership of `~/Documents/VoiceGen`. |

Report problems on [GitHub Issues](https://github.com/chsrajavarma8/voicegen/issues) with **Copy error details**.

## Building from source

Developers: **[docs/DEVELOPER.md](docs/DEVELOPER.md)** has the full setup for Windows and Ubuntu, official download
links for every tool, build commands for the installer and packages, verification commands and the test suites.
Short version:

```bash
git clone https://github.com/chsrajavarma8/voicegen.git && cd voicegen
python setup.py                                  # .venv + Python packages + ~440 MB of verified voice models
python main.py                                   # browser version at http://127.0.0.1:8790
.\scripts\build_release.ps1                      # Windows installer   (Windows PowerShell)
bash scripts/build_release.sh                    # DEB + AppImage      (Ubuntu)
```

Architecture: an Electron shell starts a bundled, PyInstaller-frozen Python engine (FastAPI + Piper on ONNX
Runtime) on a free `127.0.0.1` port and shows the React interface it serves. See [docs/DEVELOPER.md](docs/DEVELOPER.md)
and [docs/API.md](docs/API.md).

## Licences and third-party notices

VoiceGen is licensed **GPL-3.0-or-later** ([LICENSE](LICENSE)) because it includes piper-tts and espeak-ng
(GPL-3.0-or-later). Every bundled library, voice, icon set and tool was checked for redistribution terms; the full
list with licences is in [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES) and the model audit in
[docs/MODELS.md](docs/MODELS.md). The packages include only voices whose training data is CC BY 4.0 or CC BY-SA 4.0.
Voices with unverified or non-commercial terms are optional downloads, labelled in the app. No fonts are bundled.

**Using generated audio commercially** depends on the voice: the included voices allow it with attribution (credit
text in THIRD_PARTY_LICENSES §6); some downloadable voices are non-commercial only.

## Author

**Chekuri Satyanarayana Raja Varma** — developer and maintainer.
Website: <https://rajavarma.site> · Repository: <https://github.com/chsrajavarma8/voicegen> ·
Email: chsrajavarma@gmail.com · Phone: +91 7993416574

Contributing: [CONTRIBUTING.md](CONTRIBUTING.md) · Security: [SECURITY.md](SECURITY.md) ·
Changes: [CHANGELOG.md](CHANGELOG.md) · Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

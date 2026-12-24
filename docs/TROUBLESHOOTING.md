# Troubleshooting

**Start with the Errors section.** Open **Errors → Run checks**. VoiceGen tests the operating system, required
components, folder permissions, saved settings, voice model files, memory and disk, audio playback devices and a real
speech generation; every failed check says what to do. The **error log** below it lists every problem with its time,
category, possible cause, solution and technical details. **Copy error details** (one error) and **Copy results**
(the checks) produce text you can paste into a [GitHub issue](https://github.com/chsrajavarma8/voicegen/issues).
Neither contains your text, passwords, tokens or personal folder names.

The same answers are in the app under **Help → Troubleshooting** (searchable).

| Error code | Meaning | Solution |
|---|---|---|
| `ENGINE_MISSING` | The engine program is not in the installation | Reinstall; restore it if antivirus quarantined it |
| `ENGINE_TIMEOUT` / `ENGINE_EXITED` | The engine did not start | See *The speech engine did not start* below |
| `ENGINE_CRASHED` | The engine stopped while running | Press **Restart engine**; run the checks if it repeats |
| `BACKEND_UNREACHABLE` | The window cannot reach the engine | Wait and retry; restart VoiceGen |
| `BATCH_ZIP_INVALID` | The zip is damaged, has no `.txt` scripts, or is over the limits | Zip the folder again; at most 200 scripts and 50 MB of text |
| `BATCH_EXPIRED` | The uploaded zip was already converted or is older than 24 hours | Choose the zip file again |
| `TEXT_UNSUPPORTED` | The text's script does not match the voice | Choose the matching language |
| `VOICE_NOT_FOUND` | The voice was deleted or its model removed | Pick another voice or download it again in Flags |
| `MODEL_MISSING` / `MODEL_LOAD_FAILED` | A voice model is missing or damaged | Remove and re-download in Flags; reinstall for included voices |
| `NETWORK_FAILED` / `CHECKSUM_FAILED` | A voice download failed | Check the connection and disk space, download again |
| `STORAGE_PERMISSION` / `EXPORT_PERMISSION` | A folder cannot be written | See *Audio cannot be saved* below |
| `CHECK_*_FAILED` | A diagnostic check failed | Open the check in Errors; it shows the solution |
| `UI_ERROR` | The interface hit a programming error | Reload the window (Ctrl + R) and report it |

## Ubuntu

**The AppImage does not start.** Install FUSE 2 (`sudo apt install libfuse2t64` on 24.04, `libfuse2` on 22.04) and make
the file executable (`chmod +x VoiceGen-1.0.0-x86_64.AppImage`). Starting it from a terminal prints the reason if it
still fails. The DEB package avoids FUSE entirely.

**“The SUID sandbox helper binary was found, but is not configured correctly.”** Ubuntu 24.04 restricts unprivileged
user namespaces, which the Electron sandbox uses. The DEB package installs an AppArmor profile that allows it, so
use the DEB. For the AppImage, start it with `./VoiceGen-1.0.0-x86_64.AppImage --no-sandbox` (the window then runs
without Chromium's process sandbox; VoiceGen only loads its own local interface).

**The app is not in the menu after installing the DEB.** Log out and in again, or run `voicegen` in a terminal.

**Telugu or Hindi text shows boxes.** Install the Noto fonts: `sudo apt install fonts-noto-core` (the DEB recommends
it, so apt usually installs it automatically).

**No sound.** Check **Settings → Sound** for the output device, and run the checks in Errors (Audio playback lists
the devices the window sees). The files in `~/Documents/VoiceGen` play in any media player.

**Audio cannot be saved.** Make sure you own the folders: `ls -ld ~/.config/VoiceGen ~/Documents/VoiceGen`. Fix with
`sudo chown -R "$USER": ~/.config/VoiceGen ~/Documents/VoiceGen`.

**Where are my files?** Audio: `~/Documents/VoiceGen`. Voices, history, settings, error log: `~/.config/VoiceGen`.
Logs: `~/.config/VoiceGen/logs`. Caches: `~/.cache/VoiceGen`.

**Start completely fresh.** `sudo apt remove voicegen`, `rm -rf ~/.config/VoiceGen ~/.cache/VoiceGen`, then install
again.

## Windows

**"Windows protected your PC" when running the installer.** The installer is not code-signed, so Microsoft Defender
SmartScreen asks first. Click **More info → Run anyway**. Only download VoiceGen from the official
[Releases page](https://github.com/chsrajavarma8/voicegen/releases), and compare its SHA-256 with the release notes.

**The first start after installing is slow.** Windows Defender checks the new program files the first time they
run, which can take up to a minute (19 s on the test PC). The splash screen says so after a few seconds. Later
starts take about 2 seconds.

**The first Japanese, Thai or Chinese sentence takes longer.** Their text processors load a dictionary the first
time (Thai about 20 s, Chinese about 8 s, Japanese about 3 s); after that they are fast. The first Chinese voice you
download also fetches the 113 MB g2pW pronunciation model, shared by all Chinese voices.

**"The speech engine did not start" or "stopped while starting".** Press **Try again**. Then work through these:

- Allow VoiceGen in your antivirus or firewall. The engine (`voicegen-engine.exe`) talks to the window over
  127.0.0.1 only and never accepts connections from other computers.
- If the antivirus quarantined `voicegen-engine.exe`, restore it or reinstall.
- `%APPDATA%\VoiceGen` must be writable.

**The engine stopped while I was working.** VoiceGen offers **Restart engine**. Your voices, history and settings
are saved.

**Where are my files?**

- Audio: `Documents\VoiceGen`.
- Voices, history, settings and downloaded voices: `%APPDATA%\VoiceGen`.
- Logs: `%APPDATA%\VoiceGen\logs` (`studio.log` for the engine, `shell.log` for the window).

**Settings → Folders** opens each one.

**Audio cannot be saved.** Windows Security → Virus & threat protection → Ransomware protection → *Controlled
folder access* may block programs from writing to Documents. Choose **Allow an app through Controlled folder access**
and add VoiceGen. The *Folder permissions* check in Errors shows which folder fails.

**Start completely fresh.** Uninstall, delete `%APPDATA%\VoiceGen` (and `Documents\VoiceGen` if you do not need the
audio), then install again.

**A voice download fails.** Check the internet connection and press **Download** again; partial files resume. A
"checksum" error means the file arrived damaged (often a proxy or antivirus). Try another network.

**"Built-in voices cannot be removed".** Voices included in the installer are part of the program. Uninstall
VoiceGen to remove them.

## Source installation

**`python setup.py` says Python is not in the tested range.** Install Python 3.12 from python.org (tick "Add to PATH"
and the `py` launcher). Setup automatically uses `py -3.12` when your default Python is newer. If `.venv` was already
created with the wrong version, delete the `.venv` folder and run setup again.

**A download stopped or the network dropped.** Run `python setup.py` again. Downloads resume from the `.part` file, and
every file is checked against a pinned SHA-256 (or git blob id). `python setup.py --check` verifies everything without
downloading.

**"Checksum mismatch".** The partial file is deleted automatically. Re-run setup. If it keeps failing, a proxy or
antivirus program may be changing the download; try another network.

**"Port 8790 is in use".** `main.py` automatically picks the next free port and prints it. To choose one yourself:
`python main.py --port 9000`, or set `VOICEGEN_PORT` in `.env`.

**The browser does not open.** Open the printed URL yourself (default <http://127.0.0.1:8790>).

**"Frontend not built".** The repository includes `frontend/dist`. If you deleted it, install Node.js 20+ and run
`python setup.py --rebuild-frontend`.

**Telugu text shows as boxes.** Install a Telugu font. Windows includes *Nirmala UI* and *Gautami*. On Linux,
install `fonts-noto` (Noto Sans Telugu).

**Telugu text becomes `????` when calling the API from a script.** The request was not sent as UTF-8. In PowerShell,
send `[Text.Encoding]::UTF8.GetBytes($json)` with `-ContentType "application/json; charset=utf-8"`. In Git Bash, prefer
a Python or PowerShell client.

**"The text contains … script which this voice cannot speak".** This is deliberate: the app refuses to produce wrong
audio. Remove the characters, transliterate them, or pick a voice and language that support them (Hindi:
`python setup.py --with-hindi`).

**English sounds accented.** The Telugu voices speak English with a Telugu accent, which is natural for them. For
native English, choose an "English Male/Female" voice. They are American, and Female 04 is British.

**Generation is slow.** The built-in voices run about 15× faster than real time end to end on a modern laptop CPU (measured on a Ryzen 7 8840U). Very old CPUs or less
than 4 GB of RAM can be 5–10× slower. Close other heavy programs. `VOICEGEN_INFERENCE_THREADS` limits CPU threads.

**Training: "Start training" is not shown.** Voice Studio → From recordings lists the exact reasons: no NVIDIA GPU (≥ 6 GB VRAM), training components
not installed (`python setup.py --with-training`), or the dataset is too small (needs ≥ 50 clips and ≥ 10 minutes, with
`metadata.csv`).

**Building monotonic_align fails on Windows.** Install "Build Tools for Visual Studio" with the *Desktop development
with C++* workload, then run `python setup.py --with-training` again.

**Indic Parler-TTS: 401 or 403 while downloading.** Accept the terms on the model page while logged in, create a read
token and put `VOICEGEN_HF_TOKEN=hf_…` in `.env`. Details in docs/MODELS.md.

**Logs.** Source install: `data/logs/studio.log` (rotating). Training logs: `data/training/<run>/train.log`.

**Reset everything.** Stop the app, then delete `data/` (history, settings, voices made from recordings) and/or
`outputs/`. Models in `models/` and your files in `input/` are kept.

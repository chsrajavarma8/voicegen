# VoiceGen V1.0.0

First release of **VoiceGen**, offline text to speech for **Windows** and **Ubuntu**. Everything runs on your
computer: no account, no cloud service, no telemetry.

## Downloads

| System | File | Install |
|---|---|---|
| Windows 10/11, 64-bit | `VoiceGen-Setup-1.0.0.exe` (713,857,311 bytes) | Run it, choose “Only for me” (no admin rights). Unsigned: SmartScreen → **More info → Run anyway**. |
| Ubuntu 22.04/24.04, 64-bit | `voicegen_1.0.0_amd64.deb` (747,097,676 bytes) | `sudo apt install ./voicegen_1.0.0_amd64.deb` |
| Ubuntu (portable) | `VoiceGen-1.0.0-x86_64.AppImage` (858,159,507 bytes) | `sudo apt install libfuse2t64` (24.04) or `libfuse2` (22.04), `chmod +x`, run |

SHA-256 of every file is in `SHA256SUMS.txt`. Windows installer:
`5FA77A186907A34D1AEC02C3EC913F4FD3D67108969EA588A4A09158D3ADCB19`.
DEB: `02ec29986920df3f2ce95322108196f2fae17a0260bf640be49e05b0eea5798a`.
AppImage: `d3f594bf47c75e1f93c293aafbd8c1601c6b3c27c1efadf9baa0a56a659ec350`.
Verify with `Get-FileHash .\VoiceGen-Setup-1.0.0.exe -Algorithm SHA256` (Windows) or
`sha256sum -c SHA256SUMS.txt --ignore-missing` (Ubuntu). Full instructions: [INSTALL.md](INSTALL.md).

No other software is needed: Python, Node.js, a browser or a terminal are not required to use the app.

## Highlights

- **17 included voices** (10 Telugu, 7 English) and **189 downloadable voices in 58 languages** in the **Flags**
  section, each with its licence shown before download.
- **Home:** text, language, voice, speed, pitch, volume and pauses; progress and cancel; waveform playback; MP3, WAV
  and FLAC. **History** on the same page: search, play, download, reuse, delete.
- **Batch conversion:** upload a `.zip` of `.txt` scripts and download one `.zip` with an audio file for each script
  (same names and folders) and a report; nothing inside the zip is ever executed.
- **Voice Studio:** create, preview, save, edit, rename, duplicate and delete your own voices — speaker blending,
  pitch, voice depth, warmth and brightness, exact speed, expression, rhythm, takes, pauses, pronunciation. Saved
  voices appear on Home and persist across restarts.
- **Errors:** a central error log (time, category, explanation, cause, solution, diagnostic details, copyable
  report) and diagnostic checks for the engine, voice models, components, folder permissions, settings, memory and
  disk, and audio devices. Logs and reports never contain your text, passwords, tokens or user name.
- **Help:** setup for Windows and Ubuntu, first-time configuration, voice downloads, searchable troubleshooting, and
  an honest table of what each voice control does.
- Light and dark theme, keyboard navigation, reduced motion.

## What was verified for this release

- **Windows 11 (x64):** installer built and tested on this release's sources: silent install over a previous
  version, desktop + Start menu shortcuts, version metadata, start-up (about 2 s), speech generation, batch conversion of a zip of scripts, custom voice
  and history surviving a restart, all 8 diagnostic checks passing, engine crash → restart prompt → recovery and the
  crash recorded in Errors, start in a bare environment without Python/Node on PATH, clean silent uninstall with user
  data kept. 124 backend tests and 11 interface tests pass.
- **Ubuntu 22.04 and 24.04 (x64):** the DEB and AppImage attached here were built on Ubuntu 22.04 and tested on
  clean Ubuntu 22.04 and 24.04 GitHub Actions machines (with Ubuntu 24.04's AppArmor user-namespace restriction
  switched on), in workflow run 51601410165: checksums, `apt install`, desktop entry validation, start-up (about
  1.5 s), speech generation, batch conversion of a zip of scripts, 7 of 8 diagnostic checks passing (the audio-device check warns because the test machines
  have no sound card), engine crash recovery, custom voice and history surviving a restart, default folders,
  AppImage start with the sandbox, and `apt remove` keeping user data. Backend tests also pass on Ubuntu 24.04 in CI.
  These are virtual machines without a screen or speakers; no physical Ubuntu desktop was tested.

## Good to know

- Speech runs on the CPU; no graphics card is used.
- Voice Studio designs voices from the included models. It does **not** clone a real person's voice or train models.
- Some downloadable voices are **non-commercial only**; they are marked in the app.
- Data: Windows `%APPDATA%\VoiceGen`, Ubuntu `~/.config/VoiceGen`; audio in `Documents/VoiceGen`. Uninstalling keeps
  them.

## Known limitations

- The Windows installer is not code-signed (SmartScreen prompt). The build is ready for a certificate.
- Windows 10 was not tested (no Windows 10 machine was available); Windows 11 was.
- The AppImage started with its sandbox in testing. If it does not start on your system, run it with `--no-sandbox`;
  the DEB package installs the AppArmor profile and is recommended.
- The first start after installing can take up to a minute while the system scans the new files. In one of four
  Windows runs of the crash-recovery test, the first generation after the engine restart on a freshly installed copy
  timed out; the other three runs passed and it could not be reproduced.
- The first Thai, Chinese or Japanese sentence takes a few seconds longer while its dictionary loads; the first
  Chinese voice also downloads the 113 MB g2pW model.
- Voices from recordings and Piper fine-tuning exist only in developer installations and were not tested for this
  release.
- Telugu Female Voice 02 (maya) is not included because its data licence is unverified; it can be downloaded in Flags.

Full list of changes: [CHANGELOG.md](../CHANGELOG.md). Licences: [THIRD_PARTY_LICENSES](../THIRD_PARTY_LICENSES).

Author: Chekuri Satyanarayana Raja Varma · <https://rajavarma.site> · <https://github.com/chsrajavarma8/voicegen>

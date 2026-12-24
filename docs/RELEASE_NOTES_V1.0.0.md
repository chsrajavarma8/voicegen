# VoiceGen V1.0.0

First release of **VoiceGen**, offline text to speech for Windows. Everything runs on your computer: no account, no
cloud service, no telemetry.

## Download

| File | Size | SHA-256 |
|---|---|---|
| `VoiceGen-Setup-1.0.0.exe` | 713,806,313 bytes (681 MiB) | `EF77B220ADAFBDE12D0434C75E9EEF6F467ED7AC4C82005A8CA3F9F396C69284` |

Windows 10 or 11, 64-bit. No administrator rights needed ("Only for me" install). The installer is not code-signed,
so Windows SmartScreen may say "Windows protected your PC". Click **More info → Run anyway**. Check the SHA-256
with `Get-FileHash .\VoiceGen-Setup-1.0.0.exe -Algorithm SHA256`.

## Highlights

- **17 built-in voices:** 10 Telugu and 7 English (American and British). Hindi and 55 more languages (all 189 Piper
  voices, including Japanese, Chinese, Thai and Hebrew) are free downloads in the **Flags** section, with each voice's licence shown before download.
- **Home:** text, language, voice, speed, pitch, volume and pauses; generate with progress and cancel; waveform
  playback; MP3, WAV and FLAC downloads.
- **History** on Home: search, play, download, reuse and delete.
- **Voice Studio:** design and save your own named voices. Controls:
  - speaker blending;
  - pitch, voice depth, warmth and brightness;
  - exact speed (English within 1 %, Telugu within about 3 %), expressiveness, rhythm, repeatable takes;
  - sentence, paragraph and comma pauses;
  - custom pronunciations.

  Preview before saving; edit, rename, duplicate and delete later.
- **Numbers, dates, times, percentages and currency** are read as words in Telugu, English and Hindi; Hebrew and Ukrainian numbers too.
- **Clear errors:** every error says what happened, why, and what to do, with **Copy error details**.
  **Settings → Diagnostics** collects safe system information for bug reports.
- Light and dark theme, keyboard navigation, reduced motion.

## Good to know

- Speech runs on the CPU; no graphics card is needed.
- Voice Studio designs voices from the included models. It does **not** clone a real person's voice.
- Some downloadable voices are licensed for **non-commercial use only**. They are marked in the app.
- Your data stays in `%APPDATA%\VoiceGen` and your audio in `Documents\VoiceGen`. Uninstalling keeps them.

## Known limitations

- The installer is unsigned (SmartScreen prompt on first run). The build is ready for a code-signing certificate.
- The first start after installing can take up to a minute while Windows checks the new files.
- The first Thai, Chinese or Japanese sentence takes a few seconds longer while its dictionary loads; the first
  Chinese voice also downloads the 113 MB g2pW pronunciation model.
- Tested on Windows 11 only (including a bare environment without Python or Node.js); Windows 10 is expected to work.
- Voices from recordings (OmniVoice) and Piper fine-tuning exist only in developer installations. They were not tested
  for this release.
- Telugu Female Voice 02 (maya) is not included because its data licence is unverified. It can be downloaded in Flags.

Full list of changes: [CHANGELOG.md](../CHANGELOG.md). Licences: [THIRD_PARTY_LICENSES](../THIRD_PARTY_LICENSES).

Developer: Chekuri Satyanarayana Raja Varma · <https://rajavarma.site> · <https://github.com/chsrajavarma8/voicegen>

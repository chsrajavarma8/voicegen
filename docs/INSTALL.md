# Installing VoiceGen

This guide is for people who want to **use** VoiceGen. You do not need Python, Node.js, a terminal or any other
software: everything VoiceGen needs is inside the installer. (Developers building from source: see
[DEVELOPER.md](DEVELOPER.md).)

**Official download:** <https://github.com/chsrajavarma8/voicegen/releases/tag/v1.0.0>.
Do not download VoiceGen from anywhere else.

| Your system | Download |
|---|---|
| Windows 10 or 11, 64-bit | `VoiceGen-Setup-1.0.0.exe` |
| Ubuntu 22.04 LTS or 24.04 LTS, 64-bit | `voicegen_1.0.0_amd64.deb` (recommended) or `VoiceGen-1.0.0-x86_64.AppImage` |
| Checksums for all files | `SHA256SUMS.txt` |

Requirements: 64-bit x86 processor, 4 GB RAM (8 GB recommended), about 1.6 GB of free disk space. No graphics card
and no internet connection are needed after installing (except to download extra voices).

---

## Windows

### Install

1. Download **`VoiceGen-Setup-1.0.0.exe`** from the release page (Assets).
2. *Optional — check the download.* Open PowerShell in your Downloads folder and run
   `Get-FileHash .\VoiceGen-Setup-1.0.0.exe -Algorithm SHA256`. The result must equal the line for this file in
   `SHA256SUMS.txt`.
3. Double-click the installer. If Windows shows **“Windows protected your PC”**, click **More info → Run anyway**.
   This appears because the installer is not code-signed with a paid certificate, not because a problem was found.
4. Choose **Only for me** (no administrator rights needed), keep or change the folder, accept the licence and click
   **Install**.
5. VoiceGen starts when the installer finishes. A **desktop shortcut** and a **Start menu** entry are created.

The very first start can take up to a minute while Windows Defender scans the new files; later starts take a few
seconds.

### Update

Download the newer installer and run it. Your voices, history, settings and audio are kept.

### Uninstall

**Settings → Apps → Installed apps → VoiceGen → ⋯ → Uninstall** (Windows 10: Settings → Apps → VoiceGen →
Uninstall). This removes the program, the desktop shortcut and the Start menu entry.

Your own data is kept on purpose. To remove everything, also delete:

- `%APPDATA%\VoiceGen` — custom voices, downloaded voices, history, settings, error log, logs
- `%LOCALAPPDATA%\VoiceGen` — window caches
- `Documents\VoiceGen` — your generated audio

---

## Ubuntu

### Install the DEB package (recommended)

1. Download **`voicegen_1.0.0_amd64.deb`** and **`SHA256SUMS.txt`** from the release page.
2. *Optional — check the download:*

   ```bash
   cd ~/Downloads
   sha256sum -c SHA256SUMS.txt --ignore-missing
   ```

3. Install it. apt also installs the few standard system libraries VoiceGen's window needs:

   ```bash
   sudo apt install ./voicegen_1.0.0_amd64.deb
   ```

   Or double-click the file and choose **Install** in the App Center.
4. Open **VoiceGen** from the application menu (press the Super key and type *VoiceGen*), or run `voicegen`.

The package installs the program to `/opt/VoiceGen`, a menu entry with icon, the `voicegen` command and — on Ubuntu
24.04 — the AppArmor profile that the Electron sandbox needs.

### Or use the AppImage (portable)

1. Download **`VoiceGen-1.0.0-x86_64.AppImage`**.
2. Install FUSE 2, which AppImages need:

   ```bash
   sudo apt install libfuse2t64     # Ubuntu 24.04
   sudo apt install libfuse2        # Ubuntu 22.04
   ```

3. Make it executable and start it:

   ```bash
   chmod +x VoiceGen-1.0.0-x86_64.AppImage
   ./VoiceGen-1.0.0-x86_64.AppImage
   ```

   (Or right-click → Properties → *Executable as Program*, then double-click.)

If the AppImage stops with *“The SUID sandbox helper binary was found, but is not configured correctly”*, Ubuntu's
user-namespace restriction is blocking the Electron sandbox. Use the DEB package instead (recommended), or start the
AppImage with `--no-sandbox`. The AppImage does not add a menu entry by itself.

### Update

DEB: `sudo apt install ./voicegen_<new-version>_amd64.deb`. AppImage: replace the file. Your data is kept.

### Uninstall

DEB: `sudo apt remove voicegen` — removes the program, menu entry, `voicegen` command and AppArmor profile.
AppImage: delete the file.

Your own data is kept on purpose. To remove everything, also delete:

```bash
rm -rf ~/.config/VoiceGen ~/.cache/VoiceGen      # voices, history, settings, error log, logs, caches
rm -rf ~/Documents/VoiceGen                      # your generated audio
```

---

## First-time setup (both systems)

1. **Settings:** choose your default language and voice, speed, pitch, volume, pauses and output formats (MP3, WAV,
   FLAC), and the theme.
2. **Errors → Run checks:** confirms the engine, voices, components, folders, settings and audio devices work.
3. **Flags:** download voices for more languages (60–80 MB each; check each voice's licence first).
4. **Home:** type text and press **Generate speech** (**Ctrl + Enter**).

The in-app **Help** section repeats these steps and has a searchable troubleshooting page. If something does not
work, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

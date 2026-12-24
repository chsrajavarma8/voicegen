# Build the VoiceGen Windows installer from a source checkout.
# Usage (from the repository root, in PowerShell):  .\scripts\build_release.ps1
# Prerequisites: python setup.py (venv + models), Node.js 20+, pip install -r requirements-dev.txt
# Native tools write progress to stderr, so failures are detected by exit code, not by PowerShell errors.
# Code signing: set CSC_LINK (path to a .pfx code-signing certificate) and CSC_KEY_PASSWORD before running;
# electron-builder then signs VoiceGen.exe, voicegen-engine.exe, the uninstaller and the installer.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Error "No .venv found. Run: python setup.py"; exit 1 }

function Step([string]$title, [scriptblock]$cmd) {
    Write-Host $title -ForegroundColor Cyan
    & $cmd 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $title (exit code $LASTEXITCODE)" -ForegroundColor Red; exit 1 }
}

if ($env:CSC_LINK) { Write-Host "Code signing: ON (certificate from CSC_LINK)" -ForegroundColor Green }
else { Write-Host "Code signing: OFF (set CSC_LINK and CSC_KEY_PASSWORD to sign)" -ForegroundColor Yellow }

Step "1/7 Building the interface" { Push-Location frontend; npm ci --no-audit --no-fund; if ($LASTEXITCODE -eq 0) { npm run build }; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
Step "2/7 Measuring speed calibration for the installed voices" { & $py scripts\build_calibration.py }
Step "3/7 Staging the voices that ship in the installer" { & $py scripts\stage_models.py desktop\staging\models }
Step "4/7 Freezing the speech engine (PyInstaller)" { & $py -m PyInstaller desktop\backend\voicegen-engine.spec --noconfirm --log-level WARN --distpath desktop\dist-engine --workpath desktop\build-engine }
Step "5/7 Checking the engine: complete interface, data files, and every DLL shipped or part of Windows" { & $py scripts\check_bundle.py desktop\dist-engine\voicegen-engine; if ($LASTEXITCODE -eq 0) { & $py scripts\check_dlls.py desktop\dist-engine\voicegen-engine } }
Step "6/7 Building the installer (electron-builder)" { Push-Location desktop; npm ci --no-audit --no-fund; if ($LASTEXITCODE -eq 0) { npm run dist }; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }

Write-Host "7/7 Checksums" -ForegroundColor Cyan
$setup = Get-Item desktop\release\VoiceGen-Setup-*.exe
$hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash
"$hash  $($setup.Name)" | Out-File -Encoding ascii (Join-Path $setup.DirectoryName "SHA256SUMS.txt")
Write-Host "Installer: $($setup.FullName)  ($([math]::Round($setup.Length / 1MB)) MB)"
Write-Host "SHA-256:   $hash"
exit 0

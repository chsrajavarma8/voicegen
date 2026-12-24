#!/usr/bin/env bash
# Build the VoiceGen Ubuntu packages (DEB and AppImage) from a source checkout, on Ubuntu 22.04 or 24.04 (x86-64).
# Build on the oldest Ubuntu you support (22.04): the frozen engine then also runs on newer releases.
#
# Usage (from the repository root):  bash scripts/build_release.sh
# Prerequisites: python3 setup.py (creates .venv and downloads the voices), Node.js 20+,
#                .venv/bin/pip install -r requirements-dev.txt
# Output: desktop/release/voicegen_1.0.0_amd64.deb, VoiceGen-1.0.0-x86_64.AppImage, SHA256SUMS-linux.txt
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
[ -x "$PY" ] || { echo "No .venv found. Run: python3 setup.py" >&2; exit 1; }
step() { printf '\n\033[36m%s\033[0m\n' "$1"; }

step "1/6 Building the interface"
(cd frontend && npm ci --no-audit --no-fund && npm run build)

step "2/6 Staging the voices that ship in the packages"
# voicegen/models/calibration.json (committed) holds the speed calibration measured for these voices.
"$PY" scripts/stage_models.py desktop/staging/models

step "3/6 Freezing the speech engine (PyInstaller)"
"$PY" -m PyInstaller desktop/backend/voicegen-engine.spec --noconfirm --log-level WARN \
  --distpath desktop/dist-engine --workpath desktop/build-engine

step "4/6 Checking the engine: complete interface, data files and every shared library"
"$PY" scripts/check_bundle.py desktop/dist-engine/voicegen-engine
# resolve bundled libraries the way the frozen engine does at run time (its own folders first)
ENGINE_DIR=desktop/dist-engine/voicegen-engine
LIBDIRS=$(find "$ENGINE_DIR" -name '*.so*' -printf '%h\n' | sort -u | tr '\n' ':')
missing=$(find "$ENGINE_DIR" -type f \( -name '*.so*' -o -name 'voicegen-engine' \) -print0 \
  | LD_LIBRARY_PATH="$LIBDIRS" xargs -0 -n1 ldd 2>/dev/null | grep 'not found' \
  | grep -v 'libtbb\.so' | sort -u || true)
# libtbb.so.12 is optional: numba loads its TBB threading layer only when TBB is installed, as on Windows (tbb12.dll).
if [ -n "$missing" ]; then echo "Missing libraries:"; echo "$missing"; exit 1; fi
echo "All shared libraries resolve."
desktop/dist-engine/voicegen-engine/voicegen-engine --help >/dev/null

step "5/6 Building the DEB and AppImage (electron-builder)"
(cd desktop && npm ci --no-audit --no-fund && npm run dist:linux)

step "6/6 Checksums"
cd desktop/release
sha256sum voicegen_*_amd64.deb VoiceGen-*-x86_64.AppImage | tee SHA256SUMS-linux.txt
ls -lh voicegen_*_amd64.deb VoiceGen-*-x86_64.AppImage

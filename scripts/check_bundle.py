"""Check a frozen engine folder before packaging: the interface it serves is complete and the data files exist.

Usage:  python scripts/check_bundle.py desktop/dist-engine/voicegen-engine
Fails (exit 1) if index.html references a file that is not in the bundle (for example when the interface was rebuilt
while PyInstaller was copying it), or if a required data file is missing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED = [
    "voicegen/models/piper_catalog.json",
    "voicegen/models/calibration.json",
    "voicegen/voices/builtin_voices.json",
    "frontend/dist/index.html",
]


def check(engine_dir: Path) -> list[str]:
    internal = engine_dir / "_internal"
    root = internal if internal.is_dir() else engine_dir
    problems = [f"missing: {rel}" for rel in REQUIRED if not (root / rel).is_file()]
    index = root / "frontend" / "dist" / "index.html"
    if index.is_file():
        refs = re.findall(r'(?:src|href)="/?([^"#?]+\.(?:js|css|svg|png|ico))"', index.read_text(encoding="utf-8"))
        problems += [f"index.html references a missing file: {r}" for r in refs if not (index.parent / r).is_file()]
        if not refs:
            problems.append("index.html references no script or stylesheet")
    return problems


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "desktop/dist-engine/voicegen-engine")
    found = check(target)
    for p in found:
        print("ERROR:", p)
    print("Bundle OK" if not found else f"{len(found)} problem(s) in {target}")
    sys.exit(1 if found else 0)

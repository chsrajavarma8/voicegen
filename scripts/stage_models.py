"""Copy the models that ship inside the Windows installer into a staging folder.

Only packages marked bundle=True in voicegen/models/registry.py are staged (their licences allow
redistribution; see THIRD_PARTY_LICENSES). Usage:  python scripts/stage_models.py <dest> [--link]
--link makes hard links instead of copies (fast, for tests on the same drive).
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voicegen.models.registry import PACKAGES  # noqa: E402


def stage(dest: Path, link: bool = False) -> list[str]:
    staged = []
    for pkg in PACKAGES.values():
        if not pkg.bundle:
            continue
        for f in pkg.files:
            src = ROOT / "models" / f.rel_path
            if not src.exists() or src.stat().st_size != f.size:
                raise SystemExit(f"Missing or incomplete model file: {src}. Run: python setup.py")
            out = dest / f.rel_path
            out.parent.mkdir(parents=True, exist_ok=True)
            if out.exists() and out.stat().st_size == f.size:
                staged.append(f.rel_path)
                continue
            out.unlink(missing_ok=True)
            if link:
                try:
                    os.link(src, out)
                except OSError:
                    shutil.copy2(src, out)
            else:
                shutil.copy2(src, out)
            staged.append(f.rel_path)
    return staged


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dest = Path(args[0]) if args else ROOT / "desktop" / "staging" / "models"
    files = stage(dest, link="--link" in sys.argv)
    print(f"Staged {len(files)} files in {dest}")
    for f in files:
        print(" ", f)

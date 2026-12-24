"""Batch conversion: read text scripts from a .zip file and package the generated audio as one .zip file.

The upload is never extracted to disk and nothing inside it is executed: only text files (.txt, .md) are read, in
memory, with limits on the number of files, their sizes and the compression ratio (zip bombs), and every output name
is rebuilt from safe characters (no absolute paths, no "..", no drive letters).
"""

from __future__ import annotations

import csv
import io
import re
import time
import unicodedata
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

from . import errors

TEXT_SUFFIXES = {".txt", ".md"}
MAX_SCRIPTS = 200
MAX_ENTRIES = 2000
MAX_SCRIPT_BYTES = 2 * 1024 * 1024  # one script, uncompressed
MAX_TOTAL_BYTES = 50 * 1024 * 1024  # all scripts together, uncompressed
MAX_RATIO = 200  # uncompressed / compressed for one entry
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


@dataclass
class Script:
    path: str  # path inside the zip, as shown to the user
    output: str  # safe relative output path without extension, e.g. "chapters/chapter-01"
    chars: int = 0
    text: str = field(default="", repr=False)
    problem: str | None = None  # why this script cannot be converted

    def public(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


@dataclass
class Inspection:
    scripts: list[Script]
    ignored: list[str]  # entries that are not text scripts

    @property
    def ready(self) -> list[Script]:
        return [s for s in self.scripts if not s.problem]


def bad_zip(description: str, solution: str, technical: str = "") -> errors.AppError:
    return errors.AppError(
        "BATCH_ZIP_INVALID",
        "This zip file cannot be used",
        description,
        category="input",
        reason="",
        solution=solution,
        technical=technical,
    )


def _natural_key(s: str) -> list:
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", s)]


def safe_part(name: str) -> str:
    """One path component made safe on Windows and Linux; keeps letters of any script (Telugu, Hindi, ...)."""
    name = unicodedata.normalize("NFC", name)
    name = _UNSAFE.sub("_", name).strip(" .")
    if not name or set(name) <= {"_"}:
        name = "script"
    if name.split(".")[0].casefold() in _RESERVED:
        name = "_" + name
    return name[:100]


def _decode(raw: bytes) -> str | None:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _skip(info: zipfile.ZipInfo) -> bool:
    parts = PurePosixPath(info.filename.replace("\\", "/")).parts
    return (
        info.is_dir()
        or not parts
        or any((p.startswith(".") and p not in (".", "..")) or p == "__MACOSX" for p in parts)
    )


def inspect(zip_path: Path, max_chars: int) -> Inspection:
    """List the scripts in a zip file and read their text. Raises BATCH_ZIP_INVALID if the zip itself is unusable."""
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise bad_zip(
            "The file is not a valid .zip archive, or it is damaged.",
            "Create the zip again (Windows: right-click the folder → Send to → Compressed (zipped) folder; "
            "Ubuntu: right-click → Compress… → .zip) and upload it again.",
            str(e),
        ) from e
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise bad_zip(
                f"The zip contains {len(infos)} entries; the limit is {MAX_ENTRIES}.",
                f"Put at most {MAX_SCRIPTS} text scripts in the zip.",
            )
        scripts: list[Script] = []
        ignored: list[str] = []
        used: set[str] = set()
        total = 0
        for info in sorted(infos, key=lambda i: _natural_key(i.filename)):
            if _skip(info):
                continue
            path = info.filename.replace("\\", "/")
            pure = PurePosixPath(path)
            if pure.suffix.lower() not in TEXT_SUFFIXES:
                ignored.append(path)
                continue
            parts = [safe_part(p) for p in pure.parts[:-1] if p not in ("", "/", ".", "..") and not p.endswith(":")]
            stem = safe_part(pure.stem)
            out = "/".join([*parts, stem])
            n = 2
            while out.casefold() in used:
                out = "/".join([*parts, f"{stem} ({n})"])
                n += 1
            used.add(out.casefold())
            sc = Script(path=path, output=out)
            scripts.append(sc)
            if len(scripts) > MAX_SCRIPTS:
                raise bad_zip(
                    f"The zip contains more than {MAX_SCRIPTS} text scripts.",
                    f"Split the scripts into zip files of at most {MAX_SCRIPTS} each.",
                )
            if info.flag_bits & 0x1:
                sc.problem = "This file is password-protected. Zip the scripts without a password."
                continue
            if info.file_size > MAX_SCRIPT_BYTES or (
                info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 1 << 20
            ):
                sc.problem = f"The file is too large (limit {MAX_SCRIPT_BYTES // (1024 * 1024)} MB of text)."
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                raise bad_zip(
                    f"The scripts add up to more than {MAX_TOTAL_BYTES // (1024 * 1024)} MB of text.",
                    "Split the scripts into several smaller zip files.",
                )
            try:
                with zf.open(info) as f:
                    raw = f.read(MAX_SCRIPT_BYTES + 1)  # never trust the declared size
            except (zipfile.BadZipFile, NotImplementedError, OSError, RuntimeError) as e:
                sc.problem = f"The file could not be read from the zip ({type(e).__name__})."
                continue
            if len(raw) > MAX_SCRIPT_BYTES:
                sc.problem = f"The file is too large (limit {MAX_SCRIPT_BYTES // (1024 * 1024)} MB of text)."
                continue
            text = _decode(raw)
            if text is None:
                sc.problem = "The file is not UTF-8 text. Open it in a text editor and save it with UTF-8 encoding."
                continue
            text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
            sc.text, sc.chars = text, len(text)
            if not text:
                sc.problem = "The file is empty."
            elif len(text) > max_chars:
                sc.problem = (
                    f"The text has {len(text):,} characters; the limit per script is {max_chars:,}. "
                    "Split it into several files."
                )
    if not scripts:
        raise bad_zip(
            "The zip contains no text scripts (.txt or .md files).",
            "Save each script as a .txt file (UTF-8), put the files in a folder, zip the folder and upload it.",
        )
    return Inspection(scripts=scripts, ignored=ignored)


def output_zip_name(now: float | None = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return f"VoiceGen-batch-{stamp}.zip"


def build_output_zip(dest: Path, items: list[dict]) -> int:
    """Write the generated audio files under their script names plus a report. Returns the number of audio files."""
    count = 0
    report = io.StringIO()
    w = csv.writer(report)
    w.writerow(["script", "status", "audio files", "duration (s)", "problem"])
    tmp = dest.with_suffix(".part")
    # audio is already compressed (MP3/FLAC) or compresses poorly (WAV): store it, compress only the report
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as zf:
        for it in items:
            names = []
            for fmt, path in (it.get("paths") or {}).items():
                arc = f"{it['output']}.{fmt}"
                zf.write(path, arc)
                names.append(arc)
                count += 1
            w.writerow([it["path"], it["status"], " ".join(names), it.get("duration_s") or "", it.get("problem") or ""])
        zf.writestr("VoiceGen-batch-report.csv", "\ufeff" + report.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(dest)
    return count

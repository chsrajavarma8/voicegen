"""Resumable, checksum-verified downloads (standard library only, so setup.py can use it
before any package is installed)."""

from __future__ import annotations

import hashlib
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

CHUNK = 1 << 20
USER_AGENT = "VoiceGen/1.0.0"


class ChecksumError(RuntimeError):
    pass


class DownloadCancelled(RuntimeError):
    pass


def file_digest(path: Path, algo: str) -> str:
    if algo == "gitsha1":
        h = hashlib.sha1()
        h.update(f"blob {path.stat().st_size}\0".encode())
    elif algo == "sha256":
        h = hashlib.sha256()
    elif algo == "md5":
        h = hashlib.md5(usedforsecurity=False)
    else:
        raise ValueError(f"unknown checksum algorithm {algo}")
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def is_valid(path: Path, size: int, checksum: str, algo: str = "sha256") -> bool:
    return path.exists() and path.stat().st_size == size and file_digest(path, algo) == checksum


def download(url: str, dest: Path, size: int, checksum: str, algo: str = "sha256",
             progress: Callable[[int, int], None] | None = None, retries: int = 5,
             token: str | None = None, cancel=None) -> Path:
    """Download url -> dest, resuming from dest.part, verifying size and checksum."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if is_valid(dest, size, checksum, algo):
        if progress:
            progress(size, size)
        return dest
    part = dest.with_name(dest.name + ".part")
    attempt = 0
    while True:
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        if have == size:
            break
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        if have:
            req.add_header("Range", f"bytes={have}-")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                if have and resp.status != 206:
                    have = 0  # server ignored Range: restart
                    mode = "wb"
                else:
                    mode = "ab" if have else "wb"
                with open(part, mode) as f:
                    done = have
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise DownloadCancelled("Download cancelled")
                        block = resp.read(CHUNK)
                        if not block:
                            break
                        f.write(block)
                        done += len(block)
                        if progress:
                            progress(done, size)
            attempt = 0
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            attempt += 1
            if attempt > retries:
                raise RuntimeError(f"Download failed after {retries} retries: {url}: {e}") from e
            time.sleep(min(30, 2**attempt))
            continue
        if part.stat().st_size >= size:
            break
    if part.stat().st_size != size:
        raise ChecksumError(f"Size mismatch for {dest.name}: got {part.stat().st_size}, expected {size}")
    got = file_digest(part, algo)
    if got != checksum:
        part.unlink()
        raise ChecksumError(f"Checksum mismatch for {dest.name}: got {got}, expected {checksum}. "
                            "The partial file was deleted; run setup again.")
    os.replace(part, dest)
    return dest

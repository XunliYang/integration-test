"""File helpers of the harness that the standard library does not have."""

from __future__ import annotations

import hashlib
import shutil
import time
from pathlib import Path


def remove_tree(path: Path, attempts: int = 10) -> None:
    """Delete a directory tree, retrying while another process (an exiting service, a virus scanner) still holds a file."""
    for attempt in range(attempts):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.3)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def digest(*parts: str) -> str:
    """Short stable key for a set of strings (revisions, file contents)."""
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:12]

"""Path conventions of the harness CLI.

An input name is absolute, or relative to the case directory, or to ``static/``, or to the working directory - tried
in that order, so a file the case wrote always wins over a fixture of the same name. ``sdk:<relative>`` names a file of
the prompt resources of the installed SDK. An output name that is not absolute is written under the case directory.
"""
from __future__ import annotations

from pathlib import Path

from a2at.config import CASE_MOUNT, STACK_MODE, STATIC_DIR

SDK_SCHEME = "sdk:"


def default_case_dir() -> Path:
    return Path(CASE_MOUNT) if STACK_MODE != "process" else Path.cwd()


def locate(value: str, case_dir: Path) -> Path:
    """Resolve an input name: absolute, or relative to the case directory, to ``static/`` or to the working directory - in that order."""
    path = Path(value)
    if path.is_absolute():
        return path
    if value.startswith(SDK_SCHEME):
        return sdk_resources(value[len(SDK_SCHEME):])
    for root in (Path(case_dir), STATIC_DIR, Path.cwd()):
        if (root / value).exists():
            return root / value
    return path


def output(value: str, case_dir: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else Path(case_dir) / path


def is_directory(value: str, path: Path) -> bool:
    return value.endswith(("/", "\\")) or path.is_dir()


def read_text(path: Path) -> str:
    """Text of a file without its trailing newline (the text fixtures hold one sentence per file)."""
    return path.read_text(encoding="utf-8").rstrip("\n")


def sdk_resources(relative: str = "") -> Path:
    import a2a_t

    return Path(a2a_t.__file__).resolve().parent / "prompt_resources" / relative


def dump(path: Path, document) -> None:
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

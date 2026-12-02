"""The ``e2e/.env`` contract of the harness (standard library only, like the test host)."""
from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def load_env(env_file: Path | None = None) -> dict[str, str]:
    """Copy the variables of ``e2e/.env`` into the environment of this process, without overriding what is already set.

    Call it before importing ``a2at.config``, which reads the environment once at import.
    """
    values = parse_env_file(Path(env_file) if env_file else ENV_FILE)
    for key, value in values.items():
        os.environ.setdefault(key, value)
    return values

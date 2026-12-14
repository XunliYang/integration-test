from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class SitConfigError(RuntimeError):
    """The e2e environment is not configured (URLs/tokens missing)."""


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[:-1]
    return value


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _setting(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _parse_env_file(path: Path) -> dict:
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = _unquote(value.strip())
    return values


def load_env(env_file: Path | None = None) -> dict:
    """Load e2e/.env values into the process env (never overriding real env)."""
    if env_file is None:
        env_file = Path(__file__).resolve().parents[2] / ".env"
    values = _parse_env_file(Path(env_file))
    for key, value in values.items():
        os.environ.setdefault(key, value)
    return values


@dataclass(frozen=True)
class SitConfig:
    center_url: str
    access_password: str
    registry_url: str
    registry_token: str
    registry_verify_tls: bool
    mock_llm_url: str
    llm_mode: str
    agents_verify_tls: bool
    mockagent_gateway_url: str
    evidence_dir: Path


def sit_config() -> SitConfig:
    """Typed accessors for the SIT package's variables (e2e/.env.template, SIT section)."""
    load_env()
    center_url = _setting("ORCHESTRATION_CENTER_URL")
    if not center_url:
        raise SitConfigError("ORCHESTRATION_CENTER_URL is not set")
    registry_url = _setting("REGISTRY_CENTER_URL")
    if not registry_url:
        raise SitConfigError("REGISTRY_CENTER_URL is not set")
    llm_mode = _setting("SIT_LLM_MODE", "mock").lower()
    if llm_mode not in ("mock", "real"):
        raise SitConfigError(f"SIT_LLM_MODE must be mock or real, got {llm_mode!r}")
    evidence = _setting("EVIDENCE_DIR", "evidence")
    evidence_dir = Path(evidence)
    if not evidence_dir.is_absolute():
        evidence_dir = Path(__file__).resolve().parents[2] / evidence
    return SitConfig(
        center_url=center_url.rstrip("/"),
        access_password=_setting("ORCH_ACCESS_PASSWORD"),
        registry_url=registry_url.rstrip("/"),
        registry_token=_setting("REGISTRY_ACCESS_TOKEN"),
        registry_verify_tls=_flag("REGISTRY_VERIFY_TLS", "false"),
        mock_llm_url=_setting("MOCK_LLM_URL").rstrip("/"),
        llm_mode=llm_mode,
        agents_verify_tls=_flag("AGENTS_VERIFY_TLS", "false"),
        mockagent_gateway_url=_setting("MOCKAGENT_GATEWAY_URL").rstrip("/"),
        evidence_dir=evidence_dir / "system-integration",
    )

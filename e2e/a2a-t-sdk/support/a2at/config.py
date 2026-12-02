"""Paths, ports and environment contract of the a2a-t-sdk test harness.

This module stays importable on a host that has nothing but pytest: it must not import the SDKs.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
SUPPORT_DIR = PACKAGE_ROOT / "support"
STATIC_DIR = PACKAGE_ROOT / "static"
COMPOSE_FILE = SUPPORT_DIR / "compose" / "docker-compose.yml"
EVIDENCE_DIR = Path(os.getenv("EVIDENCE_DIR", "evidence")).resolve() / "a2a-t-sdk"

STACKS = ("python", "java")
#: ``process`` (the default): the harness runs the stub LLM, the agents and the CLI as local processes of a virtual
#: environment it builds itself (see ``a2at.bootstrap``); ``compose``: the same pieces as services of the Compose project.
STACK_MODE = os.getenv("A2AT_STACK_MODE", "process")
COMPOSE_PROJECT = "a2at-sdk"
CASE_MOUNT = "/case"
SAMPLE_MOUNT = "/sample"
AGENT_EVIDENCE_MOUNT = "/evidence"
START_TIMEOUT = float(os.getenv("A2AT_START_TIMEOUT", "180"))
COMMAND_TIMEOUT = float(os.getenv("A2AT_COMMAND_TIMEOUT", "600"))

SDK_REVISIONS = {"python": os.getenv("A2AT_SDK_PYTHON_REF", "f768f5d"), "java": os.getenv("A2AT_SDK_JAVA_REF", "6f28698")}
MOCK_LLM_PORT = int(os.getenv("A2AT_MOCK_LLM_PORT", "18099"))
AGENT_PORT_BASE = int(os.getenv("A2AT_AGENT_PORT_BASE", "18080"))
AGENT_PORTS = {"python": AGENT_PORT_BASE, "java": AGENT_PORT_BASE + 1}
PLACEHOLDER_KEY = "sk-a2at-stub-placeholder"
LLM_API_KEY = os.getenv("A2AT_LLM_API_KEY") or PLACEHOLDER_KEY

EXT = "https://projects.tmforum.org/a2aproject/telecommunication/extensions"
EXTENSION_URIS = {"Task-T": f"{EXT}/Task-T/v1", "Notification-T": f"{EXT}/Notification-T/v1",
                 "Authorization-T": f"{EXT}/Authorization-T/v1", "Negotiation-T": f"{EXT}/Negotiation-T/v1"}
TEMPLATE_URI_KEY = "templateUri"
NEGOTIATION_CONTEXT_KEY = "negotiationContext"
EXTENSIONS_HEADER = "A2A-Extensions"

NEGOTIATION_TEMPLATES = {
    ("information", "propose"): "Negotiation-T/information-negotiation/propose/v1",
    ("information", "accept-reject"): "Negotiation-T/information-negotiation/accept-reject/v1",
    ("target", "propose"): "Negotiation-T/target-negotiation/propose/v1",
    ("target", "accept-reject"): "Negotiation-T/target-negotiation/accept-reject/v1",
    ("feasibility", "propose"): "Negotiation-T/feasibility-negotiation/propose/v1",
    ("feasibility", "accept-reject"): "Negotiation-T/feasibility-negotiation/accept-reject/v1",
    ("common", "abort"): "Negotiation-T/common/abort/v1",
}
PERFORMATIVE_TEMPLATE_PHASE = {"PROPOSE": "propose", "ACCEPT": "accept-reject", "REJECT": "accept-reject", "ABORT": "abort"}

FAMILY_METHODS = {"Task-T": "validate_task_prompt_and_data_filling",
                  "Notification-T": "validate_notification_prompt_and_data_filling",
                  "Authorization-T": "validate_auth_prompt_and_data_filling"}
DEFAULT_TEMPLATES = {"Task-T": "Task-T/network-layer/ran-energy-saving/v1",
                     "Notification-T": "Notification-T/network-layer/subscribe-incident/v1",
                     "Authorization-T": "Authorization-T/authorization-policy-management/v1"}
#: Key of the scenario script that names the template a family falls back to when the message declares none.
FAMILY_TEMPLATES = {"Task-T": "task_template_uri", "Notification-T": "template_uri", "Authorization-T": "reply_template_uri"}
FLOW_FAMILY = {"negotiation": "Task-T", "authorization": "Task-T", "notification": "Notification-T"}

DEFAULT_MAX_ROUNDS = 5


def is_process() -> bool:
    return STACK_MODE == "process"


def agent_port(stack: str) -> int:
    return AGENT_PORTS[stack]


def agent_url(stack: str, view: str = "harness") -> str:
    """Base URL of the reference agent: ``harness`` is the view of the CLI and the facades (inside the Compose network), ``host`` the view of the test runner."""
    host = "127.0.0.1" if view == "host" or is_process() else f"a2at-agent-{stack}"
    return f"http://{host}:{AGENT_PORTS[stack]}"


def agent_card_url(stack: str, view: str = "harness") -> str:
    return f"{agent_url(stack, view)}/.well-known/agent-card.json"


def stub_url(tls: bool = False, view: str = "harness") -> str:
    """Base URL of the stub LLM in the same two views as ``agent_url``."""
    host = "127.0.0.1" if view == "host" or is_process() else f"mock-llm{'-tls' if tls else ''}"
    return f"{'https' if tls else 'http'}://{host}:{MOCK_LLM_PORT}"


def sdk_env_text(language: str = "en-US", source_type: str | None = None, local_root: str | None = None,
                 base_url: str | None = None, **overrides) -> str:
    values = {
        "A2AT_LLM_PROVIDER": "openai",
        "A2AT_LLM_MODEL": "stub",
        "A2AT_LLM_API_KEY": LLM_API_KEY,
        "A2AT_LLM_BASE_URL": f"{base_url or stub_url()}/v1",
        "A2AT_LANGUAGE": language,
    }
    if source_type:
        values["A2AT_PROMPT_SOURCE_TYPE"] = source_type
    if local_root:
        values["A2AT_PROMPT_RESOURCE_LOCAL_ROOT_DIR"] = local_root
    values.update(overrides)
    return "".join(f"{key}={value}\n" for key, value in values.items() if value is not None)


def fixture_path(relative: str) -> Path:
    return STATIC_DIR / relative


def load_json(relative: str):
    return json.loads(fixture_path(relative).read_text(encoding="utf-8"))

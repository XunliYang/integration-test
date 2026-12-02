"""The repository samples of the Python SDK that FIT sample-001 and sample-002 run.

Both samples read one ``.env`` from their ``a2a-t-sample`` directory and fall back to their own scripted mock LLM when
``A2AT_LLM_API_KEY`` is blank (README of a2a-t-sdk-python); the harness keeps them away from the stub LLM.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

FAULT_MANAGEMENT = "fault-management"
RAN_ENERGY_SAVING = "ran-energy-saving"
#: role -> (Compose service, Python module run in process mode)
FAULT_MANAGEMENT_SERVICES = {"registry": ("sample-py-registry", "agentcard_example.registry_main"),
                             "server": ("sample-py-server", "server_example.server_main"),
                             "client": ("sample-py-client", "client_example.client_main")}
RAN_ENERGY_SAVING_SERVICE = "sample-py-ran-energy-saving"
CARD_PATH = "/rest/v1/registry-center/agent-cards/Huawei/SPN%20Domain%20Agent"
#: The demo client reports each event as a JSON line; over the webhook channel the propose message is the reply to the first send.
EVENT_LINE = re.compile(r"^\[client\] (a2a-event|webhook-event|webhook-rpc-reply): (\{.*\})\s*$")


def sample_ports() -> dict[str, int]:
    return {"registry": int(os.getenv("A2AT_SAMPLE_REGISTRY_PORT", "5001")), "server": int(os.getenv("A2AT_SAMPLE_PORT", "8000")),
            "webhook": int(os.getenv("A2AT_SAMPLE_WEBHOOK_PORT", "9000"))}


def sample_env_text(registry_host: str = "127.0.0.1", server_host: str = "127.0.0.1", language: str = "en-US") -> str:
    """``a2a-t-sample/.env`` of a sample run: the env.example values with the sample ports and a blank API key."""
    ports = sample_ports()
    return "".join(f"{key}={value}\n" for key, value in {
        "REGISTRY_CENTER_HOST": registry_host, "REGISTRY_CENTER_PORT": ports["registry"],
        "A2AT_SAMPLE_HOST": server_host, "A2AT_SAMPLE_PORT": ports["server"], "A2AT_SAMPLE_DEBUG": "false",
        "A2AT_LANGUAGE": language, "A2AT_PROMPT_SOURCE_TYPE": "packaged",
        "A2AT_LLM_PROVIDER": "openai", "A2AT_LLM_MODEL": "stub", "A2AT_LLM_API_KEY": "", "A2AT_LLM_BASE_URL": "http://127.0.0.1:9/v1",
        "A2AT_SAMPLE_WEBHOOK_PORT": ports["webhook"], "A2AT_SAMPLE_WEBHOOK_TOKEN": "demo-webhook-token", "A2AT_SAMPLE_WEBHOOK_IDLE_TIMEOUT": "30",
    }.items())


def event_sequence(log: str) -> list[str]:
    """The task events the demo client reported, in order: ``message``, ``submitted``, ``working`` ... or ``artifact``."""
    sequence = []
    for line in log.splitlines():
        match = EVENT_LINE.match(line)
        if not match:
            continue
        import json

        event = json.loads(match.group(2))
        if "message" in event:
            sequence.append("message")
        elif match.group(1) == "webhook-rpc-reply":
            continue  # the task returned by the second send is reported again by the push that follows
        elif "artifactUpdate" in event:
            sequence.append("artifact")
        else:
            state = (event.get("task") or event.get("statusUpdate") or {}).get("status", {}).get("state", "")
            sequence.append(state.replace("TASK_STATE_", "").lower())
    return sequence


def artifact_names(log: str) -> list[str]:
    import json

    names = []
    for line in log.splitlines():
        match = EVENT_LINE.match(line)
        if match and "artifactUpdate" in (event := json.loads(match.group(2))):
            names.append(event["artifactUpdate"]["artifact"].get("name", ""))
    return names


def copy_sample_tree(source: Path, target: Path, env_text: str) -> Path:
    """Copy ``a2a-t-sample`` of the SDK checkout to the case directory and give the copy its own ``.env``."""
    import shutil

    if not source.is_dir():
        raise FileNotFoundError(f"{source} is not the a2a-t-sample directory of an a2a-t-sdk-python checkout")
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "test", ".pytest_cache", ".venv", ".env", "*.pyc", ".git"))
    (target / ".env").write_text(env_text, encoding="utf-8", newline="\n")
    return target

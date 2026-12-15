"""Shared steps of the LLM reconfiguration cases (FIT helm-values-002/003, offline-k8s-003/004, llm-config-003).

Every case deploys against the LLM stub with KEY_BEFORE / MODEL_BEFORE, moves to KEY_AFTER / MODEL_AFTER through the
installer's own procedure and reads the key and model back from the stub's request log. The keys are fixed test values,
not secrets.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from utils.llm_stub import LlmStub, stub_host
from utils.shell import EVIDENCE_DIR, curl_request, kubectl

KEY_BEFORE = "sk-e2e-llm-before-7f3a"
KEY_AFTER = "sk-e2e-llm-after-9c21"
MODEL_BEFORE = "e2e-stub-chat-before"
MODEL_AFTER = "e2e-stub-chat-after"
#: Both centres hold the chat model; the Pods named by these fragments must run the new configuration.
LLM_PODS = ("registry-center", "orchestration-center")
SEMANTIC_QUERY = "/rest/v1/registry-center/agent-cards/semantic-query"
TASK = {"task": "Find an agent that diagnoses radio access network faults"}
LLM_ROOTS = ("registry", "orchestration")


def require_stub_host() -> None:
    """The cluster lines reach the stub over OPENAN_INSTALL_LLM_STUB_HOST; without it those cases skip."""
    import pytest

    if not stub_host():
        pytest.skip("OPENAN_INSTALL_LLM_STUB_HOST is not set (the address the Pods use to reach this host)")


def scratch_dir(name: str) -> Path:
    path = EVIDENCE_DIR / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def start_stub(cleanup, accept: list[str], request=None) -> LlmStub:
    """Start the LLM stub.

    The stub process is stopped when the case ends, whether it passed or failed: the cleanup plan runs only
    for a failed case, so the stop is also registered as a finalizer of the case when ``request`` is given.
    """
    stub = LlmStub()
    stub.start()
    cleanup.add("stop LLM stub", stub.stop)
    if request is not None:
        request.addfinalizer(stub.stop)
    stub.accept(*accept, clear=True)
    return stub


def semantic_query(base: str, token: str | None = None) -> tuple[str, str]:
    """Ask registry-center for a semantic query; the request makes the service call its chat model.

    registry-center answers 401 to a request without its static Bearer token,
    so the token of the binary installation is sent when the caller gives none.
    """
    headers = ["Content-Type: application/json"]
    if not token:
        from utils.binary_install import registry_token

        token = registry_token()
    if token:
        headers.append(f"Authorization: Bearer {token}")
    body, status = curl_request("POST", f"{base.rstrip('/')}{SEMANTIC_QUERY}", data=json.dumps(TASK), headers=headers, timeout=120)
    # curl_request returns the body first; the cases read the status first.
    return status, body


def pod_uids(fragments=LLM_PODS) -> dict[str, str]:
    """UID of the Pod whose name contains each fragment."""
    result = kubectl(["-n", "openan", "get", "pods", "-o", "jsonpath={range .items[*]}{.metadata.name} {.metadata.uid}{\"\\n\"}{end}"], timeout=120)
    assert result.exit_code == 0, result.output
    uids = {}
    for line in result.stdout.splitlines():
        name, _, uid = line.partition(" ")
        for fragment in fragments:
            if fragment in name:
                uids[fragment] = uid.strip()
    return uids


def wait_pods_replaced(before: dict[str, str], fragments=LLM_PODS, timeout: int = 600) -> dict[str, str]:
    """Wait until every named Pod is a new Pod (new UID) - the Deployment rolled - and return the new UIDs."""
    from utils.shell import wait_until

    def replaced() -> dict[str, str] | None:
        current = pod_uids(fragments)
        if len(current) == len(fragments) and all(current[key] != before.get(key) for key in fragments):
            return current
        return None

    after = wait_until(replaced, timeout=timeout)
    assert after, f"the Pods {list(fragments)} were not replaced after the LLM change (UIDs before {before}, now {pod_uids(fragments)})"
    return after


def secret_value(name: str, key: str) -> str:
    """Decoded value of one data entry of a Secret in the openan namespace."""
    from utils.offline_install import secret_data

    return base64.b64decode(secret_data(name)[key]).decode()


def set_values_llm(source: Path, target: Path, *, model: str | None = None, url: str | None = None,
                   api_key: str | None = None) -> Path:
    """Copy a Helm values file of the online chart, changing the chat model settings of both centres."""
    values = json.loads(source.read_text(encoding="utf-8"))
    changed = []
    for root in LLM_ROOTS:
        chat = values.get(root, {}).get("llm", {}).get("chat")
        assert isinstance(chat, dict), f"{source}: no {root}.llm.chat section"
        for field, value in (("model", model), ("url", url), ("apiKey", api_key)):
            if value is not None:
                chat[field] = value
                changed.append(f"{root}.llm.chat.{field}")
    assert changed, "nothing to change"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    return target

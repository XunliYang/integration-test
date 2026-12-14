"""Shared flows of the SIT scenarios: execute a PSOP, invoke the Host Agent directly, read records."""
from __future__ import annotations

import copy
import json
from typing import Iterable

from utils.a2a import A2AResult, build_request, send_message
from utils.center import CenterClient
from utils.sse import TERMINAL_TYPES, first_of_type, of_type, types

HOST_AGENT = "Host Agent"
TRANSPORT_ERROR_PREFIXES = ("a2a.", "workflow.", "remote.")
FINAL_STATES = {
    "complete": "TASK_STATE_COMPLETED",
    "error": "TASK_STATE_FAILED",
}


# ---- Orchestration-driven execution --------------------------------------------


def execute(center: CenterClient, psop_id: str, **params) -> list[dict]:
    return center.execute_psop(psop_id, **params)


def assert_center_prefix(frames: list[dict], *, target_agent: str = HOST_AGENT) -> None:
    assert len(frames) >= 4, f"stream too short: {types(frames)}"
    assert types(frames)[:3] == ["start", "psop_update", "start"], f"unexpected prefix: {types(frames)[:5]}"
    assert frames[0]["data"].get("phase") == "loading", frames[0]
    assert frames[1]["data"].get("psop", {}).get("id") or frames[1]["data"].get("psop"), "psop_update carries no psop"
    dispatching = frames[2]["data"]
    assert dispatching.get("phase") == "dispatching", dispatching
    assert dispatching.get("target_agent") == target_agent, dispatching


def assert_terminal(frames: list[dict], terminal: str) -> None:
    """The stream ends with ``terminal``; a runner ``close`` may follow ``complete``.

    The Host-side SDK runner may or may not relay its final ``close`` event, so
    ``complete`` alone is a valid end of stream. The workflow engine also emits
    informational events such as ``workflow_complete`` before the terminal.
    """
    seen = types(frames)
    terminals = [t for t in seen if t in TERMINAL_TYPES]
    assert terminals, f"no terminal frame in {seen}"
    errors = [f.get("data") for f in frames if f.get("type") == "error"]
    assert set(terminals) == {terminal}, \
        f"expected only {terminal!r} terminal(s), got {terminals}; errors={errors}"
    if terminal == "complete":
        assert seen[-1] in ("complete", "close"), \
            f"complete must be the last frame or followed by close: {seen[-5:]}"
        assert "error" not in seen, f"error frame in a successful run: {[f for f in frames if f.get('type') == 'error']}"
    else:
        assert "complete" not in seen, "complete frame in a failed run"


def task_requests(frames: list[dict]) -> list[dict]:
    return [f["data"] for f in of_type(frames, "task_request")]


def requested_agents(frames: list[dict]) -> list[str]:
    return [d.get("agent") for d in task_requests(frames)]


def requested_workers(frames: list[dict], *, exclude: tuple[str, ...] = (HOST_AGENT,)) -> list[str]:
    """Agent requests in order, without Host-local work such as SelfLoop steps."""
    return [agent for agent in requested_agents(frames) if agent not in exclude]


def task_responses(frames: list[dict], step: str | None = None) -> list[dict]:
    found = []
    for frame in of_type(frames, "task_response"):
        data = frame["data"]
        if step is None or data.get("step") == step:
            found.append(data)
    return found


def agent_responses(frames: list[dict]) -> list[dict]:
    return [f["data"] for f in of_type(frames, "agent_response")]


def negotiation_frames(frames: list[dict], agent: str) -> list[dict]:
    found = []
    for frame in of_type(frames, "negotiation_request", "negotiation_resolved", "negotiation_failed"):
        if frame["data"].get("agent") == agent:
            found.append(frame)
    return found


def step_frames(frames: list[dict], kind: str, step: str) -> list[dict]:
    return [f for f in of_type(frames, kind) if f.get("data", {}).get("step") == step]


def route_decisions(frames: list[dict]) -> dict[str, bool]:
    return {f["data"]["next"]: bool(f["data"].get("allowed")) for f in of_type(frames, "route_decision")}


def complete_outputs(frames: list[dict]) -> dict:
    return first_of_type(frames, "complete")["data"].get("step_outputs") or {}


def assert_transport_error(data: dict) -> None:
    code = str(data.get("error_code") or "")
    assert code.startswith(TRANSPORT_ERROR_PREFIXES), f"expected a transport-family error_code, got {data!r:.300}"


def record_of(center: CenterClient, psop_id: str) -> dict:
    """The one execution record of a test-owned PSOP, with its full detail."""
    summary = center.wait_record_for_psop(psop_id)
    return center.record_detail(summary)


def assert_record(detail: dict, status: str, *, steps: Iterable[str] | None = None) -> None:
    assert detail.get("status") == status, f"record status {detail.get('status')!r}, error={detail.get('error')!r}"
    if status == "success":
        assert detail.get("error") in (None, ""), detail.get("error")
    if steps is not None:
        history = detail.get("execution_history") or []
        by_step = {entry.get("step"): entry for entry in history}
        assert [entry.get("step") for entry in history] == list(steps), [e.get("step") for e in history]
        for step in steps:
            assert by_step[step].get("status") == "success", by_step[step]
            for task in by_step[step].get("tasks") or []:
                assert task.get("status") == "success", task


def artifact_payloads(obj) -> list[dict]:
    """Every ``artifacts`` list found anywhere inside an engine event payload."""
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "artifacts" and isinstance(value, list):
                found.extend(a for a in value if isinstance(a, dict))
            else:
                found.extend(artifact_payloads(value))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(artifact_payloads(item))
    return found


def artifact_texts(artifact: dict) -> str:
    return "".join(str(part.get("text", "")) for part in artifact.get("parts") or [] if isinstance(part, dict))


def task_t_metadata(artifact: dict) -> str:
    metadata = artifact.get("metadata") or {}
    return str(metadata.get("https://projects.tmforum.org/a2aproject/telecommunication/extensions/Task-T/v1", ""))


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


# ---- Direct invocation ------------------------------------------------------------


def invoke_host(host_card: dict, *, verify_tls: bool, metadata: dict | None = None, text: str = "") -> A2AResult:
    request = build_request(text=text, metadata=metadata)
    return send_message(host_card, request, verify_tls=verify_tls)


def sdk_events_of(result: A2AResult) -> list[dict]:
    return result.sdk_events()


def assert_sdk_terminal(events: list[dict], terminal: str) -> None:
    seen = [str(e.get("type")) for e in events]
    assert seen, "no SDK events received from the Host Agent"
    terminals = [t for t in seen if t in TERMINAL_TYPES]
    assert terminals == [terminal], f"expected a single {terminal!r} terminal, got {terminals}; events={seen}"


def error_event(events: list[dict]) -> dict:
    errors = [e for e in events if e.get("type") == "error"]
    assert errors, f"no error event in {[e.get('type') for e in events]}"
    return errors[-1]


# ---- cards ------------------------------------------------------------------------


def renamed_card(card: dict, name: str, url: str) -> dict:
    clone = copy.deepcopy(card)
    clone["name"] = name
    clone["supportedInterfaces"] = [{"protocolBinding": "HTTP+JSON", "protocolVersion": "1.0.0", "url": url}]
    return clone

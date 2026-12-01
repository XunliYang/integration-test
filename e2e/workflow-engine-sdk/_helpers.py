"""Shared helpers for the workflow-engine-sdk e2e FIT suite.

Source CSV: docs/plans/26-winter/testcases-workflow-engine-sdk.csv
Kept out of pytest collection (underscore prefix). Pure SDK test doubles and
card/PSOP builders shared by all four test modules.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from a2a.types import Part
from a2a_t.core import MetadataContent

from workflow_engine import (
    A2ATExtension,
    A2atMessages,
    ControlPoint,
    EventCallback,
    MessageContent,
    RouteDecision,
    TaskResult,
)
from workflow_engine.core.models import ReceivedMessage, SendMessageResult

TASK_T_URI = A2ATExtension.TASK_T.uri
TEMPLATE_URI = "Task-T/network-layer/private-line-complaint/v1"

WORKDIR = Path(__file__).resolve().parents[3]
SEED_CARDS_PATH = WORKDIR / "openan-demo/mockagent/registry_seed/agentcard.json"
ENV_LOCAL_PATH = WORKDIR / "integration-test/e2e/.env.local"


def load_seed_cards() -> list[dict]:
    """The 26 AgentCards aggregated by mockagent (provider.organization=OpenAN-Stub)."""
    return json.loads(SEED_CARDS_PATH.read_text(encoding="utf-8"))


def env(name: str, default: str = "") -> str:
    import os

    return (os.environ.get(name) or default)


def task_t_content(instruction: str, template_uri: str = TEMPLATE_URI) -> MessageContent:
    """Deterministic Task-T payload (no LLM), mirroring mockagent's workflow_mode."""
    generated = MetadataContent(template_uri, instruction, TASK_T_URI)
    return A2atMessages.from_generated(generated, [Part(text=instruction)])


def make_card_dict(
    name: str,
    urls: list[str],
    *,
    extensions: list[str] | None = None,
    required_extensions: list[str] | None = None,
    org: str = "OpenAN-Stub",
    skills: list[dict] | None = None,
) -> dict:
    """A synthetic AgentCard dict accepted by A2ATransport/registry."""
    required = set(required_extensions or ())
    ext_list = [
        {"uri": uri, "description": uri.rsplit("/", 1)[-1], "required": uri in required}
        for uri in (extensions or [])
    ]
    return {
        "name": name,
        "description": f"FIT fixture agent {name}",
        "version": "1.0.0",
        "defaultInputModes": ["application/json", "text/plain"],
        "defaultOutputModes": ["application/json", "text/plain"],
        "provider": {"organization": org, "url": "https://github.com/project-openan"},
        "skills": skills or [{"id": "skill-a", "name": "skill-a", "description": "skill-a"}],
        "capabilities": {"streaming": True, "pushNotifications": False, "extensions": ext_list},
        "supportedInterfaces": [
            {"protocolBinding": "HTTP+JSON", "protocolVersion": "1.0.0", "url": u}
            for u in urls
        ],
    }


class EventCollector(EventCallback):
    """Records every emitted event (type, data) in arrival order."""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def on_event(self, event_type: str, data: dict[str, Any]) -> None:
        self.events.append({"type": event_type, "data": data})

    def types(self) -> list[str]:
        return [e["type"] for e in self.events]

    def clear(self) -> None:
        self.events.clear()


class RecordingControlPoint(ControlPoint):
    """Records callbacks and returns deterministic content/decisions."""

    def __init__(
        self,
        task_content_builder=None,
        self_task_result=None,
        route_decision=None,
    ) -> None:
        self.order: list[str] = []
        self.task_requests: list = []
        self.self_task_requests: list = []
        self.route_requests: list = []
        self.on_task_calls = 0
        self._task_content_builder = task_content_builder or (
            lambda req: MessageContent.text(req.instruction)
        )
        self._self_task_result = self_task_result
        self._route_decision = route_decision

    async def on_task(self, request):
        self.on_task_calls += 1
        self.order.append(request.step_name)
        self.task_requests.append(request)
        return self._task_content_builder(request)

    async def on_self_task(self, request):
        self.order.append(request.step_name)
        self.self_task_requests.append(request)
        if callable(self._self_task_result):
            return self._self_task_result(request)
        if self._self_task_result is not None:
            return self._self_task_result
        return TaskResult.succeeded(("local",))

    async def on_route(self, request):
        self.route_requests.append(request)
        if callable(self._route_decision):
            return self._route_decision(request)
        if self._route_decision is not None:
            return self._route_decision
        return RouteDecision.allow()


class StubOkClient:
    """Minimal StubWorkflowEngineClient subclass that records sends and can fail/block."""

    def __init__(self) -> None:
        self.sent: list[tuple] = []
        self._active_execution_id = None
        self._control_point = None
        self._event_callback = None

    @property
    def callback_timeout_seconds(self) -> int:
        return 60

    async def send_message(self, agent_name: str, content: MessageContent) -> SendMessageResult:
        self.sent.append((agent_name, content))
        received = ReceivedMessage(message=MessageContent.text(f"OK from {agent_name}"))
        return SendMessageResult(text=f"OK from {agent_name}", received_messages=(received,))

    async def dispatch(self, request, content, callbacks=None) -> SendMessageResult:
        return await self.send_message(request.agent_name, content)

    def begin_execution(self, execution_id, control_point, event_callback):
        if self._active_execution_id is not None:
            raise RuntimeError("WorkflowEngineClient is already bound to an execution")
        self._active_execution_id = execution_id
        self._control_point = control_point
        self._event_callback = event_callback

    def end_execution(self, execution_id):
        if self._active_execution_id == execution_id:
            self._active_execution_id = None
            self._control_point = None
            self._event_callback = None

    @property
    def agent_names(self) -> list[str]:
        return []

    def get_card(self, agent_name):
        return None

    async def close(self):
        pass


def ok_result(agent_name: str) -> SendMessageResult:
    received = ReceivedMessage(message=MessageContent.text(f"OK from {agent_name}"))
    return SendMessageResult(text=f"OK from {agent_name}", received_messages=(received,))

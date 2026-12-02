"""Reference agent: forwards between the A2A REST binding and the a2a-t-sdk server facade.

Every behaviour comes from the JSON scenario script; every facade call is logged to the evidence log.
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path

from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.types import Artifact, Message, Role, Task, TaskState, TaskStatus, TaskStatusUpdateEvent, TaskArtifactUpdateEvent
from google.protobuf.json_format import MessageToDict

from a2at.config import (DEFAULT_MAX_ROUNDS, DEFAULT_TEMPLATES, EXTENSION_URIS, FAMILY_METHODS, FAMILY_TEMPLATES,
                         NEGOTIATION_CONTEXT_KEY, NEGOTIATION_TEMPLATES, PERFORMATIVE_TEMPLATE_PHASE, STATIC_DIR,
                         TEMPLATE_URI_KEY)
from a2at.evidence import EvidenceLog
from a2at.sdkfacade import Sdk, abort_data, context_from, ending_data, envelope, load_json, propose_data

PROPOSE_TEXT = "Additional information is required before the task can start"


def template_schemas() -> dict:
    schemas = load_json("negotiation/schemas.json")
    for family in ("task", "notification", "authz"):
        directory = STATIC_DIR / family
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            fixture = load_json(f"{family}/{path.name}")
            if isinstance(fixture, dict) and fixture.get("template_uri") and fixture.get("schema"):
                schemas.setdefault(fixture["template_uri"], fixture["schema"])
    return schemas


def negotiation_template(kind: str, performative: str) -> str:
    if performative == "ABORT":
        return NEGOTIATION_TEMPLATES[("common", "abort")]
    return NEGOTIATION_TEMPLATES[(kind, PERFORMATIVE_TEMPLATE_PHASE[performative])]


def agent_card_payload(stack: str, host: str, port: int) -> dict:
    return {
        "name": f"a2at-reference-agent-{stack}",
        "description": "Reference agent of the a2a-t-sdk E2E harness: forwards between A2A REST and the SDK facades.",
        "version": "1.0.0",
        "supportedInterfaces": [{"protocolBinding": "HTTP+JSON", "protocolVersion": "1.0.0", "url": f"http://{host}:{port}"}],
        "capabilities": {"streaming": True, "pushNotifications": False},
        "defaultInputModes": ["text"],
        "defaultOutputModes": ["text"],
        "skills": [{"id": "a2at-reference", "name": "A2A-T reference agent",
                    "description": "Validates and generates A2A-T prompts exactly as its scenario script says.",
                    "tags": ["a2a-t", "reference"]}],
    }


def negotiation_round(negotiation_context: dict) -> int:
    return int(negotiation_context.get("round", 1))


class ReferenceAgent:
    def __init__(self, sdk: Sdk, scenario: dict, evidence: EvidenceLog, stack: str = "python"):
        self.sdk = sdk
        self.scenario = scenario
        self.log = evidence
        self.stack = stack
        self.schemas = template_schemas()
        self.states: dict[str, dict] = {}
        self.approvals: dict[str, asyncio.Event] = {}
        self.pending: dict[str, dict] = {}

    def load_scenario(self, scenario: dict) -> None:
        self.scenario = scenario
        self.states.clear()
        self.pending.clear()

    # ---- emission helpers ---------------------------------------------------------
    @staticmethod
    def make_message(context_id: str, text: str | None = None, metadata: dict | None = None) -> Message:
        message = Message(context_id=context_id, role=Role.ROLE_AGENT)
        message.message_id = str(uuid.uuid4())
        if text:
            message.parts.add(text=text)
        for key, value in (metadata or {}).items():
            message.metadata[key] = value
        return message

    async def emit_task(self, request_context: RequestContext, event_queue: EventQueue, task_id: str, context_id: str,
                       state: TaskState, text: str) -> None:
        status = TaskStatus(state=state, message=self.make_message(context_id, text))
        task = Task(id=task_id, context_id=context_id, status=status)
        current = Task()
        current.CopyFrom(task)
        request_context.current_task = current
        await event_queue.enqueue_event(task)

    async def emit_status(self, request_context: RequestContext, event_queue: EventQueue, task_id: str, context_id: str,
                          state: TaskState, text: str) -> None:
        status = TaskStatus(state=state, message=self.make_message(context_id, text))
        if request_context.current_task is None:
            request_context.current_task = Task(id=task_id, context_id=context_id)
        request_context.current_task.status.CopyFrom(status)
        await event_queue.enqueue_event(TaskStatusUpdateEvent(task_id=task_id, context_id=context_id, status=status))

    async def emit_artifact(self, request_context: RequestContext, event_queue: EventQueue, task_id: str, context_id: str,
                           name: str, text: str, metadata: dict | None = None) -> None:
        artifact = Artifact(artifact_id=str(uuid.uuid4()), name=name)
        artifact.parts.add(text=text)
        for key, value in (metadata or {}).items():
            artifact.metadata[key] = value
        if request_context.current_task is None:
            request_context.current_task = Task(id=task_id, context_id=context_id)
        request_context.current_task.artifacts.append(artifact)
        await event_queue.enqueue_event(TaskArtifactUpdateEvent(task_id=task_id, context_id=context_id, artifact=artifact, append=False, last_chunk=True))

    async def reply(self, event_queue: EventQueue, context_id: str, text: str, metadata: dict | None = None) -> None:
        await event_queue.enqueue_event(self.make_message(context_id, text, metadata))

    async def run_task(self, context: RequestContext, event_queue: EventQueue, task_id: str, context_id: str, *,
                       artifacts: list[dict] | None = None, final_state: str = "completed", opening: str = "task accepted",
                       rejected_reason: str | None = None, working: str = "task in progress") -> None:
        if context.current_task is None:
            await self.emit_task(context, event_queue, task_id, context_id, TaskState.TASK_STATE_SUBMITTED, opening)
        if rejected_reason:
            return await self.emit_status(context, event_queue, task_id, context_id, TaskState.TASK_STATE_REJECTED, rejected_reason)
        if final_state != "submitted":
            await self.emit_status(context, event_queue, task_id, context_id, TaskState.TASK_STATE_WORKING, working)
        for artifact in artifacts or []:
            await self.emit_artifact(context, event_queue, task_id, context_id, self.scenario.get("artifact_name", "ref.result"),
                                     artifact.get("text") or "reference artifact", artifact.get("metadata"))
        if final_state == "completed":
            await self.emit_status(context, event_queue, task_id, context_id, TaskState.TASK_STATE_COMPLETED, "task completed")

    # ---- validation and generation helpers ----------------------------------------
    def template_for(self, family: str, metadata: dict) -> str:
        declared = metadata.get(TEMPLATE_URI_KEY)
        if isinstance(declared, str) and declared.startswith(f"{family}/"):
            return declared
        return self.scenario.get(FAMILY_TEMPLATES[family]) or DEFAULT_TEMPLATES[family]

    def validate_prompt(self, family: str, prompt: str, template_uri: str, message_id: str):
        return self.sdk.call(FAMILY_METHODS[family], prompt, self.schemas.get(template_uri) or {"type": "object"}, template_uri,
                           template_uri=template_uri, message_id=message_id)

    def validate_negotiation(self, prompt: str, negotiation_context: dict, message_id: str) -> None:
        context = context_from(negotiation_context)
        kind = self.scenario.get("type", "information")
        template_uri = negotiation_template(kind, context.performative.value)
        self.sdk.validate_negotiation(context.performative.value, prompt, context, self.schemas.get(template_uri) or {"type": "object"},
                                     template_uri, message_id)

    def context_for(self, negotiation_id: str, round_number: int, performative: str) -> dict:
        return {"id": negotiation_id, "round": round_number, "maxRounds": self.scenario.get("max_rounds", DEFAULT_MAX_ROUNDS), "performative": performative}

    def negotiation_prompt(self, performative: str, kind: str, content_fixture: dict, negotiation_context: dict, message_id: str | None = None):
        template_uri = content_fixture["template_uri"]
        context = context_from(negotiation_context)
        if performative == "PROPOSE":
            data = propose_data(kind, content_fixture["content"], context)
        elif performative == "ABORT":
            data = abort_data(content_fixture["content"], context)
        else:
            data = ending_data(kind, content_fixture["content"], context)
        prompt = self.sdk.generate_negotiation(performative, data, template_uri, message_id)
        return envelope(prompt)

    def authorization_prompt(self, change_name: str, decision_word: str, template_uri: str, message_id: str | None = None) -> str:
        data = {"authorization_policy_operation_type": "query authorization policy",
                "network_operation_authorization_policy_list": f"{change_name}: {decision_word}"}
        result = self.sdk.call("generate_auth_prompt_from_data_with_schema", data, self.schemas.get(template_uri) or {"type": "object"},
                              template_uri, template_uri=template_uri, message_id=message_id)
        return result.prompt_text

    def notification_prompt(self, notify: dict, message_id: str | None = None) -> dict:
        """One notification: the Notification-T prompt goes into the artifact metadata, the payload of the fixture into its text."""
        fixture = load_json(notify["content"])
        result = self.sdk.call("generate_notification_prompt_from_data_with_schema", fixture["data"], fixture["schema"], fixture["template_uri"],
                               template_uri=fixture["template_uri"], message_id=message_id)
        payload = fixture.get("payload")
        return {"metadata": {EXTENSION_URIS["Notification-T"]: result.prompt_text, TEMPLATE_URI_KEY: fixture["template_uri"]},
                "text": json.dumps(payload, ensure_ascii=False) if payload else None}

    # ---- entry point --------------------------------------------------------------
    async def handle(self, context: RequestContext, event_queue: EventQueue) -> None:
        message = context.message
        metadata = MessageToDict(message.metadata) if message.metadata is not None else {}
        context_id = context.context_id or str(uuid.uuid4())
        task_id = context.task_id or str(uuid.uuid4())
        message_id = message.message_id
        families = [family for family, uri in EXTENSION_URIS.items() if uri in metadata]
        flow = self.scenario.get("flow", "none")
        if not families:
            return await self.run_task(context, event_queue, task_id, context_id, rejected_reason="prompt validation failed: no A2A-T prompt in the message")
        try:
            if flow == "negotiation" or "Negotiation-T" in families:
                return await self.handle_negotiation(context, event_queue, context_id, task_id, message_id, metadata, families)
            if "Authorization-T" in families and flow == "authorization":
                return await self.handle_authorization(context, event_queue, context_id, task_id, message_id, metadata, families)
            if "Notification-T" in families and flow == "notification":
                return await self.handle_notification(context, event_queue, context_id, task_id, message_id, metadata)
            if "Task-T" in families:
                self.validate_prompt("Task-T", metadata[EXTENSION_URIS["Task-T"]], self.template_for("Task-T", metadata), message_id)
                return await self.run_task(context, event_queue, task_id, context_id, artifacts=[{"metadata": {"result": "ok"}}],
                                          final_state=self.scenario.get("task_final_state", "completed"))
        except Exception as error:
            code = getattr(error, "code_str", None) or type(error).__name__
            return await self.run_task(context, event_queue, task_id, context_id, rejected_reason=f"prompt validation failed: {code}")
        return await self.run_task(context, event_queue, task_id, context_id, rejected_reason="prompt validation failed: unsupported prompt combination")

    async def handle_negotiation(self, context, event_queue, context_id, task_id, message_id, metadata, families) -> None:
        kind = self.scenario.get("type", "information")
        negotiation_context = metadata.get(NEGOTIATION_CONTEXT_KEY) or {}
        performative = str(negotiation_context.get("performative", "PROPOSE")).upper()
        if "Task-T" in families:
            try:
                self.validate_prompt("Task-T", metadata[EXTENSION_URIS["Task-T"]], self.template_for("Task-T", metadata), message_id)
            except Exception as error:
                return await self.run_task(context, event_queue, task_id, context_id, rejected_reason=f"prompt validation failed: {getattr(error, 'code_str', None) or type(error).__name__}")
        if EXTENSION_URIS["Negotiation-T"] not in metadata:
            return await self.open_negotiation(event_queue, context_id, context, task_id)
        try:
            self.validate_negotiation(metadata[EXTENSION_URIS["Negotiation-T"]], negotiation_context, message_id)
        except Exception:
            return await self.reply(event_queue, context_id, "negotiation-invalid")
        if performative == "REJECT":
            return await self.reply(event_queue, context_id, "negotiation-rejected")
        if performative == "ABORT":
            return await self.reply(event_queue, context_id, "negotiation-aborted")
        if performative == "PROPOSE":
            return await self.answer_client_propose(event_queue, context_id, negotiation_context, message_id)
        return await self.accept(context, event_queue, context_id, task_id, negotiation_context, kind, message_id)

    async def open_negotiation(self, event_queue, context_id, context, task_id) -> None:
        propose = self.scenario.get("propose")
        if not propose:
            return await self.run_task(context, event_queue, task_id, context_id, artifacts=[{"metadata": {"result": "ok"}}],
                                      final_state=self.scenario.get("task_final_state", "completed"))
        negotiation_id = context_id
        self.states[context_id] = {"id": negotiation_id, "round": 1}
        prompt = self.negotiation_prompt("PROPOSE", self.scenario.get("type", "information"), load_json(propose["content"]), self.context_for(negotiation_id, 1, "PROPOSE"))
        await self.reply(event_queue, context_id, PROPOSE_TEXT, prompt)

    async def answer_client_propose(self, event_queue, context_id, negotiation_context, message_id) -> None:
        kind = self.scenario.get("type", "information")
        negotiation_id = negotiation_context["id"]
        if self.scenario.get("on_client_propose") == "accept":
            accept = self.negotiation_prompt("ACCEPT", kind, load_json(self.scenario["accept_content"]),
                                            self.context_for(negotiation_id, negotiation_round(negotiation_context), "ACCEPT"), message_id)
            return await self.reply(event_queue, context_id, "proposal accepted, send the task", accept)
        following = [entry for entry in self.scenario.get("server_rounds", []) if entry["round"] > negotiation_round(negotiation_context)]
        if not following:
            return await self.reply(event_queue, context_id, "negotiation-invalid")
        self.states[context_id] = {"id": negotiation_id, "round": following[0]["round"]}
        prompt = self.negotiation_prompt("PROPOSE", kind, load_json(following[0]["content"]), self.context_for(negotiation_id, following[0]["round"], "PROPOSE"), message_id)
        await self.reply(event_queue, context_id, PROPOSE_TEXT, prompt)

    async def accept(self, context, event_queue, context_id, task_id, negotiation_context, kind, message_id) -> None:
        if self.scenario.get("on_accept") == "abort":
            abort = load_json(self.scenario["abort"])
            prompt = self.negotiation_prompt("ABORT", kind, abort, self.context_for(negotiation_context["id"], negotiation_round(negotiation_context), "ABORT"), message_id)
            return await self.reply(event_queue, context_id, "negotiation-aborted", prompt)
        return await self.run_task(context, event_queue, task_id, context_id, artifacts=[{"metadata": {"result": "ok"}}], final_state="completed")

    async def handle_authorization(self, context, event_queue, context_id, task_id, message_id, metadata, families) -> None:
        try:
            if "Task-T" in families:
                self.validate_prompt("Task-T", metadata[EXTENSION_URIS["Task-T"]], self.template_for("Task-T", metadata), message_id)
            template_uri = self.template_for("Authorization-T", metadata)
            self.validate_prompt("Authorization-T", metadata[EXTENSION_URIS["Authorization-T"]], template_uri, message_id)
        except Exception as error:
            return await self.run_task(context, event_queue, task_id, context_id, rejected_reason=f"prompt validation failed: {getattr(error, 'code_str', None) or type(error).__name__}")
        prompt = metadata[EXTENSION_URIS["Authorization-T"]]
        risk = re.search(r"risk level:\s*(\w+)", prompt)
        change = re.search(r"## Network Operation Authorization Policy List\s*\n(.+?)(?:;\s*risk level|\n|$)", prompt, re.S)
        change_name = change.group(1).strip() if change else "the requested change"
        decision = self.scenario.get("decision_table", {}).get(risk.group(1).lower() if risk else "", "deny")
        self.log.record("authorization_decision", success=True, result={"change": change_name, "risk": risk.group(1) if risk else None, "decision": decision})
        if decision == "approve":
            return await self.reply(event_queue, context_id, "authorization approved",
                                   {EXTENSION_URIS["Authorization-T"]: self.authorization_prompt(change_name, "approved", template_uri, message_id), TEMPLATE_URI_KEY: template_uri})
        if decision == "deny":
            await self.emit_task(context, event_queue, task_id, context_id, TaskState.TASK_STATE_SUBMITTED, "authorization requested")
            await self.reply(event_queue, context_id, "authorization-denied",
                            {EXTENSION_URIS["Authorization-T"]: self.authorization_prompt(change_name, "denied", template_uri, message_id), TEMPLATE_URI_KEY: template_uri})
            return await self.emit_status(context, event_queue, task_id, context_id, TaskState.TASK_STATE_REJECTED, "authorization denied")
        await self.emit_task(context, event_queue, task_id, context_id, TaskState.TASK_STATE_SUBMITTED, "authorization requested")
        await self.reply(event_queue, context_id, "pending manual approval",
                        {EXTENSION_URIS["Authorization-T"]: self.authorization_prompt(change_name, "pending manual approval", template_uri, message_id), TEMPLATE_URI_KEY: template_uri})
        await self.emit_status(context, event_queue, task_id, context_id, TaskState.TASK_STATE_INPUT_REQUIRED, "waiting for manual approval")
        approval = asyncio.Event()
        self.approvals[context_id] = approval
        self.pending[context_id] = {"change": change_name}
        await approval.wait()
        self.log.record("manual_approval", success=True, result={"change": change_name, "decision": "approve"})
        await self.reply(event_queue, context_id, "authorization approved",
                        {EXTENSION_URIS["Authorization-T"]: self.authorization_prompt(change_name, "approved", template_uri, message_id), TEMPLATE_URI_KEY: template_uri})

    def approve(self, context_id: str | None = None) -> dict | None:
        key = context_id or next(reversed(self.pending), None)
        if key not in self.pending:
            return None
        decision = self.pending.pop(key)
        self.approvals.pop(key).set()
        return decision

    async def handle_notification(self, context, event_queue, context_id, task_id, message_id, metadata) -> None:
        try:
            self.validate_prompt("Notification-T", metadata[EXTENSION_URIS["Notification-T"]], self.template_for("Notification-T", metadata), message_id)
        except Exception as error:
            return await self.run_task(context, event_queue, task_id, context_id, rejected_reason=f"prompt validation failed: {getattr(error, 'code_str', None) or type(error).__name__}")
        state = self.states.setdefault(context_id, {"messages": 0})
        state["messages"] += 1
        phases = self.scenario.get("phases") or [{"messages": 1, "artifacts": self.scenario.get("count", 1), "final_state": self.scenario.get("final_state", "working"),
                                                  "notify": self.scenario.get("notify")}]
        phase = next((entry for entry in phases if entry["messages"] == state["messages"]), phases[-1])
        artifacts = [self.notification_prompt(phase["notify"], message_id) for _ in range(int(phase.get("artifacts", 0)))]
        await self.run_task(context, event_queue, task_id, context_id, artifacts=artifacts, final_state=phase.get("final_state", "working"),
                           opening="subscription accepted", working="notifications in progress")


def scenario_path(name: str) -> Path:
    return STATIC_DIR / "scenario" / f"{name}.json"

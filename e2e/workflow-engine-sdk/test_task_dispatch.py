"""workflow-engine-sdk task dispatch FIT cases (task-dispatch-001..006, 008).

Source CSV: docs/plans/26-winter/testcases-workflow-engine-sdk.csv
Runs against the mockagent gateway (127.0.0.1:9300) and, for -004, the real
registry-center. Task-T payloads are built deterministically (no LLM).
"""

from __future__ import annotations

import asyncio
import os

import httpx
import pytest

from workflow_engine import (
    A2ATExtension,
    EventType,
    MessageContent,
    RegistryClient,
    TaskResult,
    Workflow,
    WorkflowEngineClient,
    WorkflowExecutor,
)
from workflow_engine.client.a2a_transport import A2ATransport

from _helpers import (
    EventCollector,
    RecordingControlPoint,
    TASK_T_URI,
    load_seed_cards,
    make_card_dict,
    task_t_content,
)

RAN_AGENT = "mockagent_an-l4-ran-agent"
ASSURANCE_AGENT = "mockagent_an-l4-service-assurance-agent"


class _TaskTCPoint(RecordingControlPoint):
    def __init__(self):
        super().__init__(task_content_builder=lambda req: task_t_content(req.instruction))


class _BizTaskCP(RecordingControlPoint):
    """Returns a Task-T payload keyed by (agent_name, skill)."""

    def __init__(self):
        super().__init__()
        self.builders = {}

    async def on_task(self, request):
        await super().on_task(request)
        prompt = f"{request.skill}: {request.instruction}"
        from a2a_t.core import MetadataContent
        from workflow_engine import A2atMessages
        from a2a.types import Part
        generated = MetadataContent(
            "Task-T/network-layer/private-line-complaint/v1", prompt, TASK_T_URI,
        )
        return A2atMessages.from_generated(generated, [Part(text=request.instruction)])


def _one_step_psop(agent, skill="Analysis and Evaluation", desc="Analyze ran cell load") -> dict:
    return {"id": "dispatch", "name": "dispatch one",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": desc, "agent": agent, "skill": skill}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-001")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_dispatch_task_t_request_to_agentcard_agent(seed_cards):
    """FIT-workflow-engine-sdk-task-dispatch-001: dispatch a Task-T request to an AgentCard agent"""
    transport = A2ATransport(agent_cards=seed_cards, send_timeout_seconds=120)
    client = WorkflowEngineClient(transport)
    try:
        # see result 1 -- resolved card map
        seed_names = {c["name"] for c in seed_cards}
        assert set(transport.agent_names) == seed_names
        card = transport.get_card(RAN_AGENT)
        assert card is not None
        assert len(card.supported_interfaces) > 0

        cp = _TaskTCPoint()
        collector = EventCollector()
        executor = WorkflowExecutor(
            workflow=Workflow.from_dict(_one_step_psop(RAN_AGENT)),
            control_point=cp, engine_client=client, event_callback=collector,
        )

        result = await executor.run()

        # see result 2 -- dispatched to the named agent+skill
        assert result.success is True
        entry = result.history[0]
        assert entry["agent"] == RAN_AGENT
        assert entry["status"] == "success"
        assert len(entry["outputs"]) > 0
        assert cp.task_requests[0].skill == "Analysis and Evaluation"

        # see result 3 -- Task-T content + extension activation
        agent_req = [e["data"] for e in collector.events if e["type"] == EventType.AGENT_REQUEST]
        assert len(agent_req) == 1
        data = agent_req[0]
        assert data["agent"] == RAN_AGENT
        assert TASK_T_URI in data["content"].extensions
        assert TASK_T_URI in data["content"].metadata
        assert data["content"].metadata[TASK_T_URI].strip()

        # see result 4 -- projected remote result
        assert entry["error"] == "" and entry["error_code"] == ""
        assert any(entry["outputs"]) or len(entry["outputs"]) > 0
    finally:
        await client.close()


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-002")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_route_each_subtask_to_psop_agent_and_skill(seed_cards):
    """FIT-workflow-engine-sdk-task-dispatch-002: route each subtask to the PSOP agent and skill"""
    desc = "compare diagnostic output"
    psop = {"id": "dispatch-002", "name": "route",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [
                     {"description": desc, "agent": RAN_AGENT, "skill": "Analysis and Evaluation"},
                     {"description": desc, "agent": ASSURANCE_AGENT,
                      "skill": "Service Assurance Root Cause Analysis"},
                 ],
                 "next": [{"step": "aggregate", "condition": ""}]},
                {"name": "aggregate", "step_type": "SelfLoop",
                 "subtasks": [{"description": "aggregate", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}

    transport = A2ATransport(agent_cards=seed_cards, send_timeout_seconds=120)
    client = WorkflowEngineClient(transport)
    try:
        cp = _BizTaskCP()
        collector = EventCollector()
        executor = WorkflowExecutor(
            workflow=Workflow.from_dict(psop), control_point=cp,
            engine_client=client, event_callback=collector,
        )
        result = await executor.run()

        # see result 1 -- exactly two on_task calls for step "diagnose"
        assert result.success is True
        diag_reqs = [r for r in cp.task_requests if r.step_name == "diagnose"]
        assert len(diag_reqs) == 2

        # see result 2 -- routing fields delivered to on_task
        pairs = {(r.agent_name, r.skill) for r in diag_reqs}
        assert pairs == {
            (RAN_AGENT, "Analysis and Evaluation"),
            (ASSURANCE_AGENT, "Service Assurance Root Cause Analysis"),
        }
        for r in diag_reqs:
            assert r.instruction == desc
            assert r.input.text == desc

        # see result 3 -- two distinct endpoints
        agent_req = [e["data"] for e in collector.events if e["type"] == EventType.AGENT_REQUEST]
        assert len(agent_req) == 2
        assert {a["agent"] for a in agent_req} == {RAN_AGENT, ASSURANCE_AGENT}
        url_ran = transport.get_card(RAN_AGENT).supported_interfaces[0].url
        url_ass = transport.get_card(ASSURANCE_AGENT).supported_interfaces[0].url
        assert url_ran != url_ass

        # see result 4 -- aggregated output keys do not collide
        assert set(executor.step_outputs["diagnose"].keys()) == {
            f"{desc} [{RAN_AGENT}#0]", f"{desc} [{ASSURANCE_AGENT}#1]"}
    finally:
        await client.close()


class _RendezvousTransport(A2ATransport):
    def __init__(self, *args, barrier_timeout=5.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.arrivals: list[str] = []
        self.releases: list[str] = []
        self.both_arrived = asyncio.Event()
        self.barrier_timeout = barrier_timeout
        self.timed_out = False

    async def consume_stream(self, client, send_req, on_intermediate=None, agent_name=""):
        self.arrivals.append(agent_name)
        if len(self.arrivals) >= 2:
            self.both_arrived.set()
        try:
            await asyncio.wait_for(self.both_arrived.wait(), timeout=self.barrier_timeout)
        except asyncio.TimeoutError:
            self.timed_out = True
        self.releases.append(agent_name)
        return await super().consume_stream(client, send_req, on_intermediate, agent_name)


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-003")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_dispatch_same_step_subtasks_concurrently(seed_cards):
    """FIT-workflow-engine-sdk-task-dispatch-003: dispatch same-step subtasks concurrently"""
    psop = {"id": "dispatch-003", "name": "concurrent",
            "steps": [
                {"name": "gather",
                 "subtasks": [
                     {"description": "a-side", "agent": RAN_AGENT, "skill": "Analysis and Evaluation"},
                     {"description": "b-side", "agent": ASSURANCE_AGENT,
                      "skill": "Service Assurance Root Cause Analysis"},
                 ],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}

    transport = _RendezvousTransport(agent_cards=seed_cards, send_timeout_seconds=10)
    client = WorkflowEngineClient(transport)
    try:
        # see result 1 -- barrier open
        assert len(transport.arrivals) == 0 and not transport.both_arrived.is_set()

        executor = WorkflowExecutor(
            workflow=Workflow.from_dict(psop), control_point=_TaskTCPoint(),
            engine_client=client,
        )
        result = await executor.run()

        # see result 2 -- success
        assert result.success is True
        assert result.error is None

        # see result 3 -- both requests observed before either reply (serial would trip the barrier)
        assert len(transport.arrivals) == 2
        assert len(transport.releases) == 2
        assert not transport.timed_out

        # see result 4 -- both results landed in the same step
        assert len(result.history) == 2
        assert {h["agent"] for h in result.history} == {RAN_AGENT, ASSURANCE_AGENT}
        assert len(executor.step_outputs["gather"]) == 2
    finally:
        await client.close()


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("registry-center,mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-004")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_load_agentcards_from_registry_then_dispatch():
    """FIT-workflow-engine-sdk-task-dispatch-004: load AgentCards from registry-center then dispatch"""
    base_url = os.environ.get("REGISTRY_BASE_URL", "http://127.0.0.1:15000").rstrip("/")
    access_token = os.environ.get("REGISTRY_ACCESS_TOKEN", "")
    vendor_token = os.environ.get("REGISTRY_VENDOR_TOKEN", "") or access_token
    assert access_token, "REGISTRY_ACCESS_TOKEN must be set"

    rc = RegistryClient(url=base_url, access_token=access_token)

    # see result 1 -- fetch cards as protobuf, no parse error
    cards = await rc.fetch_agent_cards()
    assert len(cards) >= 21
    for c in cards:
        assert c.name
        assert c.capabilities
        assert list(c.supported_interfaces)

    # pre-count for the unchanged assertion
    before = len(cards)

    # see result 2 -- unique fetch and ambiguous-name rejection
    card = await rc.fetch_agent_card(RAN_AGENT, "OpenAN-Stub")
    assert card is not None
    assert card.name == RAN_AGENT
    assert card.provider.organization == "OpenAN-Stub"

    # create a temporary duplicate name under another org to exercise the ambiguous path
    dup = make_card_dict(RAN_AGENT, ["http://127.0.0.1:9300/agents/an-l4-ran-agent"], org="FIT-dup-test")
    try:
        async with httpx.AsyncClient(timeout=30) as http:
            reg = await http.post(
                f"{base_url}/rest/v1/registry-center/agent-cards",
                headers={"Authorization": f"Bearer {vendor_token}"},
                json={"agentCards": [dup]},
            )
            assert reg.status_code in (200, 201), reg.text
        try:
            await rc.fetch_agent_card(RAN_AGENT)  # no org -> ambiguous
            raised = False
        except ValueError as exc:
            raised = "Multiple AgentCards matched" in str(exc)
        assert raised, "ambiguous name should raise ValueError"
    finally:
        async with httpx.AsyncClient(timeout=30) as http:
            r = await http.delete(
                f"{base_url}/rest/v1/registry-center/agent-cards/FIT-dup-test/{RAN_AGENT}",
                headers={"Authorization": f"Bearer {vendor_token}"},
            )
            r.raise_for_status()

    # see result 3 -- build transport from fetched cards and dispatch
    transport = A2ATransport(agent_cards=cards, send_timeout_seconds=120)
    client = WorkflowEngineClient(transport)
    try:
        executor = WorkflowExecutor(
            workflow=Workflow.from_dict(_one_step_psop(RAN_AGENT)),
            control_point=_TaskTCPoint(), engine_client=client,
        )
        result = await executor.run()
        assert result.success is True
        assert result.history[0]["agent"] == RAN_AGENT
        assert result.history[0]["status"] == "success"

        # see result 4 -- dispatched URL from the card's HTTP+JSON interface
        urls = {i.url for i in card.supported_interfaces if i.protocol_binding == "HTTP+JSON"}
        assert len(urls) >= 1
    finally:
        await client.close()

    # see result 5 -- transport closed, registry count unchanged
    after = len(await rc.fetch_agent_cards())
    assert after == before


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-005")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_fail_dispatch_when_target_agentcard_absent(seed_cards):
    """FIT-workflow-engine-sdk-task-dispatch-005: fail dispatch when the target AgentCard is absent"""
    psop = {"id": "dispatch-005", "name": "absent",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "ping", "agent": "mockagent_not_registered", "skill": "s"}],
                 "next": [{"step": "report", "condition": ""}]},
                {"name": "report", "step_type": "SelfLoop",
                 "subtasks": [{"description": "report", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}

    transport = A2ATransport(agent_cards=seed_cards, send_timeout_seconds=60)
    client = WorkflowEngineClient(transport)
    try:
        cp = RecordingControlPoint()
        collector = EventCollector()
        executor = WorkflowExecutor(
            workflow=Workflow.from_dict(psop), control_point=cp,
            engine_client=client, event_callback=collector,
        )
        result = await executor.run()

        # see result 1 -- failed, no raise
        assert result.success is False

        # see result 2 -- failure projection
        entry = [h for h in result.history if h["step"] == "diagnose"][0]
        assert entry["status"] == "failed"
        assert entry["error_code"] == "workflow.execution_failed"
        assert entry["error"] == "Agent not found: mockagent_not_registered"

        # see result 3 -- no protocol traffic
        assert not [e for e in collector.events if e["type"] == EventType.AGENT_REQUEST]

        # see result 4 -- downstream step skipped
        assert "report" not in result.step_outputs
        assert "report" not in [r.step_name for r in cp.self_task_requests]
    finally:
        await client.close()


async def _start_sse_sink() -> asyncio.Server:
    """A TCP listener that answers with an SSE stream that never terminates."""
    async def handle(reader, writer):
        try:
            await reader.read(4096)
            writer.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/event-stream\r\n"
                b"Cache-Control: no-cache\r\n"
                b"Connection: keep-alive\r\n\r\n"
            )
            await writer.drain()
            while True:
                writer.write(b": keepalive\n\n")
                await writer.drain()
                await asyncio.sleep(0.5)
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    return await asyncio.start_server(handle, "127.0.0.1", 0)


def _timeout_reject_psop(agent: str) -> dict:
    return {"id": "dispatch-006", "name": "timeout",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "probe", "agent": agent, "skill": "s"}],
                 "next": [{"step": "report", "condition": ""}]},
                {"name": "report", "step_type": "SelfLoop",
                 "subtasks": [{"description": "report", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-006")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_fail_dispatch_when_remote_agent_times_out_or_unreachable():
    """FIT-workflow-engine-sdk-task-dispatch-006: fail dispatch when the remote agent times out or is unreachable"""
    server = await _start_sse_sink()
    port = server.sockets[0].getsockname()[1]
    try:
        # --- timeout variant: silent streaming agent, bounded by the callback wait_for ---
        sink_card = make_card_dict("sink-agent", [f"http://127.0.0.1:{port}"],
                                   extensions=[TASK_T_URI])
        transport = A2ATransport(agent_cards=[sink_card], send_timeout_seconds=3)
        client = WorkflowEngineClient(transport)
        try:
            t0 = asyncio.get_event_loop().time()
            executor = WorkflowExecutor(
                workflow=Workflow.from_dict(_timeout_reject_psop("sink-agent")),
                control_point=_TaskTCPoint(), engine_client=client,
            )
            result = await executor.run()
            elapsed = asyncio.get_event_loop().time() - t0

            # see result 1 -- returns within ~10s, no hang
            assert result.success is False
            assert elapsed < 10
            entry = [h for h in result.history if h["step"] == "diagnose"][0]
            assert entry["status"] == "failed"

            # see result 2 -- stable timeout failure projection
            assert entry["error_code"] == "workflow.cancelled"
            assert entry["error"]

            # see result 4 -- dependent step never ran
            assert set(result.step_outputs) == {"diagnose"}
            assert "report" not in result.step_outputs
        finally:
            await client.close()

        # --- unreachable variant: connection refused ---
        dead_card = make_card_dict("dead-agent", ["http://127.0.0.1:1"],
                                   extensions=[TASK_T_URI])
        transport2 = A2ATransport(agent_cards=[dead_card], send_timeout_seconds=3)
        client2 = WorkflowEngineClient(transport2)
        try:
            executor = WorkflowExecutor(
                workflow=Workflow.from_dict(_timeout_reject_psop("dead-agent")),
                control_point=_TaskTCPoint(), engine_client=client2,
            )
            result = await executor.run()

            # see result 3 -- unreachable projection
            assert result.success is False
            entry = [h for h in result.history if h["step"] == "diagnose"][0]
            assert entry["status"] == "failed"
            assert entry["error_code"] == "workflow.execution_failed"
            assert entry["error"] == "All connection attempts failed"

            assert set(result.step_outputs) == {"diagnose"}
            assert "report" not in result.step_outputs
        finally:
            await client2.close()
    finally:
        server.close()
        await server.wait_closed()


def _ext_gate_psop(agent: str) -> dict:
    return {"id": "dispatch-008", "name": "extgate",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "probe", "agent": agent, "skill": "s"}],
                 "next": [{"step": "report", "condition": ""}]},
                {"name": "report", "step_type": "SelfLoop",
                 "subtasks": [{"description": "report", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-task-dispatch-008")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_reject_dispatch_missing_or_undeclared_required_extension():
    """FIT-workflow-engine-sdk-task-dispatch-008: reject a dispatch whose required A2A-T extension is missing or undeclared"""
    url = "http://127.0.0.1:9300/agents/an-l4-ran-agent"
    card_r = make_card_dict("card-R", [url], extensions=[TASK_T_URI], required_extensions=[TASK_T_URI])
    card_p = make_card_dict("card-P", [url], extensions=[])

    # --- variant 1: required Task-T extension missing (plain text content) ---
    class PlainCP(RecordingControlPoint):
        async def on_task(self, request):
            await super().on_task(request)
            return MessageContent.text(request.instruction)

    transport = A2ATransport(agent_cards=[card_r], send_timeout_seconds=60)
    client = WorkflowEngineClient(transport)
    try:
        cp = PlainCP()
        collector = EventCollector()
        executor = WorkflowExecutor(workflow=Workflow.from_dict(_ext_gate_psop("card-R")),
                                    control_point=cp, engine_client=client, event_callback=collector)
        result = await executor.run()

        # see result 1 + 2 -- rejection
        assert result.success is False
        entry = [h for h in result.history if h["step"] == "diagnose"][0]
        assert entry["status"] == "failed"
        assert entry["error_code"] == "workflow.execution_failed"
        assert entry["error"] == f"Required extension not activated: {TASK_T_URI}"
        assert set(result.step_outputs) == {"diagnose"}
    finally:
        await client.close()

    # --- variant 2: activated Task-T extension not declared by the card ---
    class TaskTCP(RecordingControlPoint):
        async def on_task(self, request):
            await super().on_task(request)
            return task_t_content(request.instruction)

    transport2 = A2ATransport(agent_cards=[card_p], send_timeout_seconds=60)
    client2 = WorkflowEngineClient(transport2)
    try:
        cp2 = TaskTCP()
        collector2 = EventCollector()
        executor = WorkflowExecutor(workflow=Workflow.from_dict(_ext_gate_psop("card-P")),
                                    control_point=cp2, engine_client=client2, event_callback=collector2)
        result = await executor.run()

        # see result 3 -- undeclared activation rejection
        assert result.success is False
        entry = [h for h in result.history if h["step"] == "diagnose"][0]
        assert entry["error_code"] == "workflow.execution_failed"
        assert entry["error"] == f"Extension not declared by AgentCard: {TASK_T_URI}"
        assert set(result.step_outputs) == {"diagnose"}

        # see result 4 -- no agent_response event (no protocol exchange)
        assert not [e for e in collector2.events if e["type"] == EventType.AGENT_RESPONSE]
    finally:
        await client2.close()
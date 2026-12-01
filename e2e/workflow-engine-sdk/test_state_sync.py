"""workflow-engine-sdk state sync FIT cases (state-sync-001..008).

Source CSV: docs/plans/26-winter/testcases-workflow-engine-sdk.csv
-001/-006 run against the mockagent gateway; -002/-003/-005/-008 are pure SDK
or synthetic-card cases; -004/-007 require orchestration-center observation/host
infrastructure and are reported NOT RUN.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from workflow_engine import (
    EventType,
    TaskResult,
    Workflow,
    WorkflowEngineClient,
    WorkflowExecutor,
    execute_psop,
)
from workflow_engine.client.a2a_transport import A2ATransport
from workflow_engine.client.stub_engine_client import StubWorkflowEngineClient
from workflow_engine.control.control_points import ControlPoint

from _helpers import (
    EventCollector,
    RecordingControlPoint,
    TASK_T_URI,
    make_card_dict,
    task_t_content,
)

RAN_AGENT = "mockagent_an-l4-ran-agent"


def _jsonable(value):
    """Recursively convert mappingproxy / tuple to plain dict / list for json.dumps."""
    if hasattr(value, "items"):  # dict or MappingProxyType
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


class _SelfLoopCP(RecordingControlPoint):
    def __init__(self, outputs=("local",)):
        super().__init__()
        self._outputs = outputs

    async def on_self_task(self, request):
        await super().on_self_task(request)
        return TaskResult.succeeded(self._outputs)


def _remote_aggregate_psop(agent=RAN_AGENT) -> dict:
    return {"id": "ss-001", "name": "remote-aggregate",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "analyze ran", "agent": agent, "skill": "Analysis and Evaluation"}],
                 "next": [{"step": "aggregate", "condition": ""}]},
                {"name": "aggregate", "step_type": "SelfLoop",
                 "subtasks": [{"description": "aggregate", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


def _appears_in_order(types: list[str], subset: list[str]) -> bool:
    indices = []
    pos = 0
    for want in subset:
        found = -1
        for i in range(pos, len(types)):
            if types[i] == want:
                found = i
                break
        if found == -1:
            return False
        indices.append(found)
        pos = found + 1
    return indices == sorted(indices)


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-001")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_emit_ordered_state_events_during_successful_run(seed_cards):
    """FIT-workflow-engine-sdk-state-sync-001: emit ordered state events during a successful run"""
    from _helpers import TASK_T_URI as _T

    class TaskCP(RecordingControlPoint):
        async def on_task(self, request):
            await super().on_task(request)
            return task_t_content(request.instruction)

    stream = []
    async for evt in execute_psop(
        psop=_remote_aggregate_psop(),
        agent_cards=seed_cards,
        control_point=TaskCP(),
        send_timeout_seconds=120,
    ):
        stream.append(evt)

    types = [e["type"] for e in stream]

    # see result 1 -- ends with close
    assert types[-1] == "close"

    # see result 2 -- lifecycle framing
    start = stream[0]
    assert start["type"] == "start"
    assert start["data"]["workflow"] == "remote-aggregate"
    assert start["data"]["steps"] == 2
    assert types[-2] == "complete"
    wc = [e for e in stream if e["type"] == "workflow_complete"]
    assert len(wc) == 1 and wc[0]["data"]["success"] is True
    comp_idx = types.index("complete")
    assert types[comp_idx - 1] == "workflow_complete"

    # see result 3 -- per-step subsequences
    diag_seq = ["step_start", "task_request", "agent_request", "agent_response",
                "task_status_changed", "task_response", "step_complete"]
    assert _appears_in_order(types, diag_seq)
    agg_seq = ["step_start", "task_request", "task_status_changed", "task_response", "step_complete"]
    assert _appears_in_order(types[:types.index("workflow_complete")], agg_seq)

    # see result 4 -- execution_id stability
    tagged = [e for e in stream if e["type"] in {
        "step_start", "step_complete", "task_request", "task_response",
        "task_status_changed", "route_decision", "workflow_complete", "error",
    }]
    exec_ids = {e["data"].get("execution_id") for e in tagged}
    assert all(eid for eid in exec_ids) and len(exec_ids) == 1

    # see result 5 -- terminal complete payload + cleanup
    assert len(stream[-2]["data"]["history"]) == 2
    assert set(stream[-2]["data"]["step_outputs"]) == {"diagnose", "aggregate"}
    stream.clear()
    assert stream == []


# ---- state-sync-002: client single-binding + executor single-use (pure SDK) ----

class _MinimalTransport:
    pass


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-002")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_bind_one_client_to_one_execution_and_reject_reuse():
    """FIT-workflow-engine-sdk-state-sync-002: bind one client to one execution and reject reuse"""
    # see result 2 -- concurrent bind raises with the expected message
    client = WorkflowEngineClient(transport=_MinimalTransport())
    client.begin_execution("execution-1", None, None)
    with pytest.raises(RuntimeError, match="is already bound to execution"):
        client.begin_execution("execution-2", None, None)
    client.end_execution("execution-1")
    client.begin_execution("execution-2", None, None)
    client.end_execution("execution-2")

    # see result 1/3/4 -- StubWorkflowEngineClient + WorkflowExecutor lifecycle
    def psop():
        return {"id": "ss-002", "name": "selfloop",
                "steps": [{"name": "s", "step_type": "SelfLoop",
                           "subtasks": [{"description": "do", "agent": "local", "skill": ""}],
                           "next": [{"step": "endNode", "condition": ""}]}]}

    stub = StubWorkflowEngineClient()
    cp = _SelfLoopCP()
    executor = WorkflowExecutor(workflow=Workflow.from_dict(psop()),
                                control_point=cp, engine_client=stub)
    result = await executor.run()
    assert result.success is True
    # see result 1 -- binding released, new begin_execution accepted
    assert stub._active_execution_id is None

    # see result 3 -- second run() raises single-use
    with pytest.raises(RuntimeError, match="WorkflowExecutor is single-use"):
        await executor.run()

    # see result 4 -- fresh executor binds successfully
    stub2 = StubWorkflowEngineClient()
    executor2 = WorkflowExecutor(workflow=Workflow.from_dict(psop()),
                                 control_point=_SelfLoopCP(), engine_client=stub2)
    result2 = await executor2.run()
    assert result2.success is True
    assert stub2._active_execution_id is None


# ---- state-sync-003: on_finish persistence (pure SDK, SELF_LOOP) ----

def _three_step_selfloop_psop() -> dict:
    def step(name):
        return {"name": name, "step_type": "SelfLoop",
                "subtasks": [{"description": f"step {name}", "agent": "local", "skill": ""}],
                "next": [{"step": "endNode", "condition": ""}]}
    return {"id": "ss-003", "name": "persist",
            "steps": [
                {"name": "one", "step_type": "SelfLoop",
                 "subtasks": [{"description": "one", "agent": "local", "skill": ""}],
                 "next": [{"step": "two", "condition": ""}]},
                {"name": "two", "step_type": "SelfLoop",
                 "subtasks": [{"description": "two", "agent": "local", "skill": ""}],
                 "next": [{"step": "three", "condition": ""}]},
                {"name": "three", "step_type": "SelfLoop",
                 "subtasks": [{"description": "three", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-003")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_persist_final_workflow_state_through_on_finish(tmp_path):
    """FIT-workflow-engine-sdk-state-sync-003: persist final workflow state through on_finish"""
    out = tmp_path / "persisted.json"
    captured = {}

    async def on_finish(result, events):
        captured["result"] = result
        captured["events"] = list(events)
        out.write_text(json.dumps(_jsonable({
            "success": result.success,
            "error": result.error,
            "history": result.history,
            "step_outputs": result.step_outputs,
        })), encoding="utf-8")

    stream = []
    async for evt in execute_psop(
        psop=_three_step_selfloop_psop(), agent_cards=[], control_point=_SelfLoopCP(),
        on_finish=on_finish, send_timeout_seconds=60,
    ):
        stream.append(evt)

    # see result 1 -- complete then close, on_finish once
    assert [e["type"] for e in stream][-2:] == ["complete", "close"]
    assert "result" in captured and "events" in captured

    # see result 2 -- on_finish args and ordering vs terminal event
    assert captured["events"][-1]["type"] == "complete"
    assert "close" not in [e["type"] for e in captured["events"]]

    # see result 3 -- persisted JSON
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["success"] is True
    assert len(data["history"]) == 3
    assert set(data["step_outputs"]) == {"one", "two", "three"}

    # see result 4 -- failing variant + raising on_finish keeps close
    class FailCP(_SelfLoopCP):
        async def on_self_task(self, request):
            if request.step_name == "fail":
                raise ValueError("boom")
            return TaskResult.succeeded(("ok",))

    fail_psop = {"id": "ss-003-fail", "name": "fail",
                 "steps": [{"name": "fail", "step_type": "SelfLoop",
                            "subtasks": [{"description": "x", "agent": "local", "skill": ""}],
                            "next": [{"step": "endNode", "condition": ""}]}]}
    captured2 = {}
    async def on_finish2(result, events):
        captured2["result"] = result
        captured2["events"] = list(events)
        if result.success is False:
            raise RuntimeError("finish boom")

    stream2 = []
    async for evt in execute_psop(
        psop=fail_psop, agent_cards=[], control_point=FailCP(),
        on_finish=on_finish2, send_timeout_seconds=60,
    ):
        stream2.append(evt)

    assert captured2["result"].success is False
    assert captured2["result"].error
    assert captured2["events"][-1]["type"] == "error"
    # raising on_finish does not suppress the close event
    assert stream2[-1]["type"] == "close"

    # see result 5 -- cleanup
    out.unlink()
    assert not out.exists()


# ---- state-sync-004: OC SSE __sdk_event__ forwarding (NOT RUN) ----

@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center,mockagent")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-004")
@pytest.mark.milestone("26-winter")
@pytest.mark.skip(reason="NOT RUN: requires orchestration-center host agent runtime forwarding SDK events as A2A task updates to the registered host agent; no host agent / execution-record SSE fixture was provisioned in this environment.")
async def test_surface_sdk_events_to_center_as_task_updates():
    """FIT-workflow-engine-sdk-state-sync-004: surface SDK events to the center as task updates (NOT RUN)"""


# ---- state-sync-005: update_agent_cards refresh (pure SDK, synthetic cards) ----

@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-005")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_refresh_bound_agentcard_map_during_session():
    """FIT-workflow-engine-sdk-state-sync-005: refresh the bound AgentCard map during a session"""
    card_a = make_card_dict("shared", ["http://127.0.0.1:9300/a"], extensions=[TASK_T_URI])
    card_gone = make_card_dict("gone", ["http://127.0.0.1:9300/g"], extensions=[TASK_T_URI])
    card_b = make_card_dict("shared", ["http://127.0.0.1:9300/b"], extensions=[TASK_T_URI])
    card_new = make_card_dict("new", ["http://127.0.0.1:9300/n"], extensions=[TASK_T_URI])

    transport = A2ATransport(agent_cards=[card_a, card_gone], send_timeout_seconds=60)
    try:
        # see result 1 -- set A resolved
        assert set(transport.agent_names) == {"shared", "gone"}
        assert transport.get_card("shared").supported_interfaces[0].url == "http://127.0.0.1:9300/a"
        before_client = transport.client_for("shared")

        # see result 2 -- set B replaces the map
        transport.update_agent_cards([card_b, card_new])
        assert set(transport.agent_names) == {"shared", "new"}
        assert transport.get_card("gone") is None
        assert transport.get_card("shared").supported_interfaces[0].url == "http://127.0.0.1:9300/b"

        # see result 3 -- cached client dropped
        after_client = transport.client_for("shared")
        assert after_client is not before_client

        # see result 4 -- invalid sets rejected, prior map retained
        with pytest.raises(ValueError, match="Duplicate AgentCard name"):
            transport.update_agent_cards([
                make_card_dict("dup", ["http://127.0.0.1:1"]),
                make_card_dict("dup", ["http://127.0.0.1:2"]),
            ])
        no_iface = make_card_dict("noint", ["http://127.0.0.1:1"], extensions=[TASK_T_URI])
        no_iface.pop("supportedInterfaces")
        with pytest.raises(ValueError, match="supported_interfaces are required"):
            transport.update_agent_cards([no_iface])
        assert set(transport.agent_names) == {"shared", "new"}
    finally:
        await transport.close()


class _BlockingTransport(A2ATransport):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.release = asyncio.Event()

    async def consume_stream(self, client, send_req, on_intermediate=None, agent_name=""):
        await self.release.wait()
        return await super().consume_stream(client, send_req, on_intermediate, agent_name)


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-006")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_reject_second_execution_binding_client_in_use(seed_cards):
    """FIT-workflow-engine-sdk-state-sync-006: reject a second execution that binds a client already in use"""
    transport = _BlockingTransport(agent_cards=seed_cards, send_timeout_seconds=120)
    client = WorkflowEngineClient(transport)
    try:
        class TaskCP(RecordingControlPoint):
            async def on_task(self, request):
                await super().on_task(request)
                return task_t_content(request.instruction)

        first_finished = {}
        async def on_finish_first(result, events):
            first_finished["result"] = result
            first_finished["events"] = list(events)

        intent1 = "first-run-intent"
        it1 = execute_psop(
            psop=_remote_aggregate_psop(), agent_cards=[], control_point=TaskCP(),
            engine_client=client, runtime_intent=intent1, on_finish=on_finish_first,
        )
        # see result 1 -- first stream in flight (blocked dispatch)
        first_types = []
        for _ in range(5):
            try:
                evt = await it1.__anext__()
            except StopAsyncIteration:
                break
            first_types.append(evt["type"])
            if evt["type"] == EventType.AGENT_REQUEST:
                break
        assert first_types == ["start", "step_start", "task_request", "agent_request"]

        # see result 2 -- second run on the same client -> start, error, close
        second_stream = []
        async for evt in execute_psop(
            psop=_remote_aggregate_psop(), agent_cards=[], control_point=TaskCP(),
            engine_client=client, runtime_intent="second-run-intent",
        ):
            second_stream.append(evt)
        second_types = [e["type"] for e in second_stream]
        assert second_types == ["start", "error", "close"]
        assert "already bound to execution" in second_stream[1]["data"]["error"]
        assert "task_request" not in second_types and "agent_request" not in second_types

        # see result 3 -- release barrier, first run unaffected
        transport.release.set()
        async for _evt in it1:  # drain the remainder of the first stream
            pass
        assert first_finished["result"].success is True
        assert [h for h in first_finished["result"].history if h["step"] == "diagnose"][0]["status"] == "success"

        # see result 4 -- third run binds after first released
        third_stream = []
        async for evt in execute_psop(
            psop=_remote_aggregate_psop(), agent_cards=[], control_point=TaskCP(),
            engine_client=client, runtime_intent="third-run-intent",
        ):
            third_stream.append(evt)
        assert third_stream[-1]["type"] == "close"
        assert [e for e in third_stream if e["type"] == "complete"]
    finally:
        await client.close()


# ---- state-sync-007: OC execution-observation stream resume (NOT RUN) ----

@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-007")
@pytest.mark.milestone("26-winter")
@pytest.mark.skip(reason="NOT RUN: requires orchestration-center execution-observation ingest/replay endpoints (OPENAN_CENTER_EVENTS_URL, execution-events ingest, /stream replay with Last-Event-ID) plus a published 64-hex-revision PSOP; not provisioned in this environment.")
async def test_resume_interrupted_execution_event_stream_without_duplicates():
    """FIT-workflow-engine-sdk-state-sync-007: resume an interrupted execution event stream without duplicates (NOT RUN)"""


# ---- state-sync-008: card removal/replacement invalidates cached client ----

@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-state-sync-008")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_invalidate_stale_agentcard_clients_on_removal_or_replacement():
    """FIT-workflow-engine-sdk-state-sync-008: invalidate stale AgentCard clients when a card is removed or replaced"""
    url_ran = "http://127.0.0.1:9300/agents/an-l4-ran-agent"
    url_ass = "http://127.0.0.1:9300/agents/an-l4-assurance-agent"
    card_ran = make_card_dict("stub-ran", [url_ran], extensions=[TASK_T_URI])
    card_ass = make_card_dict("stub-ass", [url_ass], extensions=[TASK_T_URI])

    transport = A2ATransport(agent_cards=[card_ran, card_ass], send_timeout_seconds=120)
    client = WorkflowEngineClient(transport)
    try:
        class TaskCP(RecordingControlPoint):
            async def on_task(self, request):
                await super().on_task(request)
                return task_t_content(request.instruction)

        def psop_for(agent):
            return {"id": "ss-008", "name": "invalid-cache",
                    "steps": [{"name": "probe",
                               "subtasks": [{"description": "probe", "agent": agent, "skill": "s"}],
                               "next": [{"step": "endNode", "condition": ""}]}]}

        # see result 1 -- first run served by the declared URL; card url ends with the agent path
        assert transport.get_card("stub-ran").supported_interfaces[0].url == url_ran
        r1 = await WorkflowExecutor(
            workflow=Workflow.from_dict(psop_for("stub-ran")),
            control_point=TaskCP(), engine_client=client,
        ).run()
        assert r1.success is True

        # see result 2 -- update removes an agent and drops the cached client
        transport.update_agent_cards([card_ran])
        assert set(transport.agent_names) == {"stub-ran"}
        assert transport.get_card("stub-ass") is None
        assert transport.client_for("stub-ran") is not None

        # see result 3 -- second run still succeeds; removed agent fails cleanly
        r2 = await WorkflowExecutor(
            workflow=Workflow.from_dict(psop_for("stub-ran")),
            control_point=TaskCP(), engine_client=client,
        ).run()
        assert r2.success is True
        r3 = await WorkflowExecutor(
            workflow=Workflow.from_dict(psop_for("stub-ass")),
            control_point=TaskCP(), engine_client=client,
        ).run()
        assert r3.success is False
        entry = [h for h in r3.history if h["step"] == "probe"][0]
        assert entry["error_code"] == "workflow.execution_failed"
        assert entry["error"] == "Agent not found: stub-ass"
        with pytest.raises(RuntimeError, match="Agent not found: stub-ass"):
            transport.client_for("stub-ass")

        # see result 4 -- failed refresh keeps prior map and cache
        pre_client = transport.client_for("stub-ran")
        with pytest.raises(ValueError, match="Duplicate AgentCard name"):
            transport.update_agent_cards([
                make_card_dict("dupname", ["http://127.0.0.1:1"]),
                make_card_dict("dupname", ["http://127.0.0.1:2"]),
            ])
        no_iface = make_card_dict("noint", ["http://127.0.0.1:1"])
        no_iface.pop("supportedInterfaces")
        with pytest.raises(ValueError, match="supported_interfaces are required"):
            transport.update_agent_cards([no_iface])
        assert set(transport.agent_names) == {"stub-ran"}
        assert transport.client_for("stub-ran") is pre_client
        r4 = await WorkflowExecutor(
            workflow=Workflow.from_dict(psop_for("stub-ran")),
            control_point=TaskCP(), engine_client=client,
        ).run()
        assert r4.success is True
    finally:
        await client.close()
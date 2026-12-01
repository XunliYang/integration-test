"""workflow-engine-sdk result callback FIT cases (result-callback-001..005).

Source CSV: docs/plans/26-winter/testcases-workflow-engine-sdk.csv
-001/-004 run against the mockagent gateway; -002/-003/-005 use stub/self-loop
workflows to exercise the SDK's result-projection and callback-containment logic
deterministically (no network).
"""

from __future__ import annotations

import asyncio

import pytest
from a2a.types import Part

from workflow_engine import (
    BusinessFailure,
    EventType,
    MessageContent,
    ReceivedArtifact,
    ReceivedMessage,
    SendMessageResult,
    TaskResult,
    Workflow,
    WorkflowExecutor,
    execute_psop,
)
from workflow_engine.client.stub_engine_client import StubWorkflowEngineClient

from _helpers import (
    EventCollector,
    RecordingControlPoint,
    TASK_T_URI,
    task_t_content,
)

RAN_AGENT = "mockagent_an-l4-ran-agent"


def _remote_aggregate_psop(agent=RAN_AGENT) -> dict:
    return {"id": "rc-001", "name": "handback",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "analyze ran", "agent": agent, "skill": "Analysis and Evaluation"}],
                 "next": [{"step": "aggregate", "condition": ""}]},
                {"name": "aggregate", "step_type": "SelfLoop",
                 "subtasks": [{"description": "aggregate", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


class _TaskCP(RecordingControlPoint):
    async def on_task(self, request):
        await super().on_task(request)
        return task_t_content(request.instruction)


class _SelfLoopCP(RecordingControlPoint):
    async def on_self_task(self, request):
        await super().on_self_task(request)
        return TaskResult.succeeded(("local",))


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-result-callback-001")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_hand_final_execution_result_to_on_finish(seed_cards):
    """FIT-workflow-engine-sdk-result-callback-001: hand the final execution result to on_finish"""
    captured = {}

    async def on_finish(result, events):
        captured["result"] = result
        captured["events"] = list(events)

    stream = []
    async for evt in execute_psop(
        psop=_remote_aggregate_psop(), agent_cards=seed_cards, control_point=_TaskCP(),
        runtime_intent="diagnose-policy-v3", on_finish=on_finish, send_timeout_seconds=120,
    ):
        stream.append(evt)

    # see result 1 -- on_finish invoked exactly once, stream ends close
    assert "result" in captured
    assert stream[-1]["type"] == "close"

    # see result 2 -- terminal framing
    assert captured["events"][-1]["type"] == "complete"
    assert "close" not in [e["type"] for e in captured["events"]]

    result = captured["result"]
    # see result 3 -- result structure
    assert result.success is True
    assert result.error is None
    assert len(result.history) == 2
    assert set(result.step_outputs) == {"diagnose", "aggregate"}

    # see result 4 -- diagnose entry projection + runtime intent
    diag = [h for h in result.history if h["step"] == "diagnose"][0]
    assert diag["agent"] == RAN_AGENT
    assert diag["task"] == "analyze ran"
    assert diag["status"] == "success"
    assert diag["task_id"]
    assert len(diag["outputs"]) > 0
    assert diag["error"] == "" and diag["error_code"] == ""

    # see result 5 -- complete event matches on_finish result
    complete = [e for e in captured["events"] if e["type"] == "complete"][-1]
    assert len(complete["data"]["history"]) == len(result.history)
    # key-for-key: event payload is JSON round-tripped (tuples become lists)
    assert set(complete["data"]["step_outputs"]) == set(result.step_outputs)


# ---- result-callback-002: upstream result projection (artifact vs message) ----

class _ArtifactStub(StubWorkflowEngineClient):
    """Returns an artifact reply for one agent and a message-only reply for the other."""

    async def send_message(self, agent_name, content):
        self.sent.append((agent_name, content))
        if agent_name == "artifactAgent":
            msg = ReceivedMessage(
                message=MessageContent(parts=(Part(text="msg-part-not-projected"),), metadata={"msg-meta": "artifact-msg"}),
                task_metadata={"task-meta": "artifact-task"},
                artifacts=(ReceivedArtifact(
                    artifact_id="art-1", name="report.pdf", description="d",
                    parts=(Part(text="artifact-text"),), metadata={"art-meta": "1"},
                ),),
            )
        else:
            msg = ReceivedMessage(
                message=MessageContent(parts=(Part(text="final-message"),), metadata={"msg-meta": "msg2"}),
                task_metadata={"task-meta": "msg-task"},
                artifacts=(),
            )
        return SendMessageResult(text="done", received_messages=(msg,),
                                 task_state="TASK_STATE_COMPLETED")


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-result-callback-002")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_project_upstream_results_artifact_and_message_only():
    """FIT-workflow-engine-sdk-result-callback-002: project upstream results from artifact and message-only replies"""
    psop = {"id": "rc-002", "name": "projection",
            "steps": [
                {"name": "collect",
                 "subtasks": [
                     {"description": "from-artifact", "agent": "artifactAgent", "skill": "s"},
                     {"description": "from-message", "agent": "messageAgent", "skill": "s"},
                 ],
                 "next": [{"step": "consume", "condition": ""}]},
                {"name": "consume", "step_type": "SelfLoop",
                 "subtasks": [{"description": "consume", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}

    class InspectCP(RecordingControlPoint):
        def __init__(self):
            super().__init__()
            self.upstream_snapshots = []
            self.self_task_snapshots = []

        async def on_task(self, request):
            await super().on_task(request)
            self.upstream_snapshots.append(request.workflow_input)
            return MessageContent.text(request.instruction)

        async def on_self_task(self, request):
            await super().on_self_task(request)
            self.self_task_snapshots.append(request.workflow_input)
            return TaskResult.succeeded(("local",))

    stub = _ArtifactStub()
    cp = InspectCP()
    executor = WorkflowExecutor(workflow=Workflow.from_dict(psop),
                                control_point=cp, engine_client=stub)
    result = await executor.run()

    # see result 1 -- success
    assert result.success is True

    # see result 2 -- collect step has two upstream-independent results
    diag = [h for h in result.history if h["step"] == "collect"]
    assert len(diag) == 2

    # see result 3 -- projection: artifact reply excludes duplicated message parts;
    # message-only reply projects from the final message parts
    by_agent = {h["agent"]: h for h in diag}
    assert by_agent["artifactAgent"]["outputs"] == ("artifact-text",)
    assert by_agent["messageAgent"]["outputs"] == ("final-message",)

    # see result 4 -- metadata preserved at original levels
    artifact_tr = [t for t in executor.step_execution_results["collect"]
                   if t.agent_name == "artifactAgent"][0]
    msg = artifact_tr.received_messages[0]
    assert msg.message.metadata["msg-meta"] == "artifact-msg"
    assert msg.task_metadata["task-meta"] == "artifact-task"
    art = msg.artifacts[0]
    assert art.artifact_id == "art-1" and art.name == "report.pdf"
    assert art.metadata["art-meta"] == "1"

    # see result 5 -- consume received the upstream snapshot
    assert len(cp.upstream_snapshots) == 2
    assert len(cp.self_task_snapshots[0].upstream_results) == 1


# ---- result-callback-003: stable failure codes + redaction (pure SDK) ----

def _selfloop_psop(step="fail"):
    return {"id": "rc-003", "name": "failcodes",
            "steps": [{"name": step, "step_type": "SelfLoop",
                       "subtasks": [{"description": "x", "agent": "local", "skill": ""}],
                       "next": [{"step": "endNode", "condition": ""}]}]}


def _run_selfloop(control_point) -> WorkflowExecutor:
    executor = WorkflowExecutor(
        workflow=Workflow.from_dict(_selfloop_psop()),
        control_point=control_point, engine_client=StubWorkflowEngineClient(),
    )
    return executor


class _RaiseCP(RecordingControlPoint):
    def __init__(self, exc):
        super().__init__()
        self._exc = exc

    async def on_self_task(self, request):
        await super().on_self_task(request)
        raise self._exc


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-result-callback-003")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_map_controlpoint_failures_to_stable_codes_and_redact():
    """FIT-workflow-engine-sdk-result-callback-003: map ControlPoint failures to stable codes and redact secrets"""
    # see result 1 -- business failure
    r1 = await _run_selfloop(_RaiseCP(BusinessFailure("biz.policy_rejected", "policy rejected"))).run()
    assert r1.success is False
    e1 = r1.history[0]
    assert e1["status"] == "failed"
    assert e1["error_code"] == "biz.policy_rejected"
    assert e1["error"] == "policy rejected"

    # see result 2 -- generic failure
    r2 = await _run_selfloop(_RaiseCP(ValueError("boom"))).run()
    e2 = r2.history[0]
    assert e2["error_code"] == "workflow.execution_failed"
    assert e2["error"] == "boom"

    # see result 3 -- timeout failure
    r3 = await _run_selfloop(_RaiseCP(TimeoutError())).run()
    e3 = r3.history[0]
    assert e3["error_code"] == "workflow.timeout"
    assert e3["error"] == "TimeoutError"

    # see result 4 -- redaction
    r4 = await _run_selfloop(_RaiseCP(ValueError("Bearer s3cr3t-value"))).run()
    e4 = r4.history[0]
    assert e4["error_code"] == "workflow.execution_failed"
    assert "Bearer ***" in e4["error"]
    assert "s3cr3t-value" not in e4["error"]
    assert "s3cr3t-value" not in str(e4.get("error_details", ""))


# ---- result-callback-004: on_event reshaping (mockagent) ----

async def _reshape(evt):
    t = evt["type"]
    if t in ("agent_request", "agent_response", "agent_status_update", "agent_artifact_update"):
        return None  # drop
    if t == "task_response":
        return [
            {"type": "business.task_ok", "data": dict(evt["data"])},
            {"type": "business.task_meta", "data": {"step": evt["data"].get("step")}},
        ]
    if t == "workflow_complete":
        return [evt, {"type": "psop_update", "data": {"payload": "business"}}]
    return evt


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-result-callback-004")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_reshape_events_through_on_event_transformer(seed_cards):
    """FIT-workflow-engine-sdk-result-callback-004: reshape events through the on_event transformer"""
    raw = {}

    async def on_finish(result, events):
        raw["events"] = list(events)

    stream = []
    async for evt in execute_psop(
        psop=_remote_aggregate_psop(), agent_cards=seed_cards, control_point=_TaskCP(),
        on_event=_reshape, on_finish=on_finish, send_timeout_seconds=120,
    ):
        stream.append(evt)

    types = [e["type"] for e in stream]

    # see result 1 -- framing preserved
    assert types[0] == "start" and types[-1] == "close"

    # see result 2 -- agent events dropped, task_response split, psop_update injected once
    assert not (set(types) & {"agent_request", "agent_response", "agent_status_update", "agent_artifact_update"})
    n_task_response = sum(1 for e in raw["events"] if e["type"] == "task_response")
    assert types.count("business.task_ok") == n_task_response
    assert types.count("business.task_meta") == n_task_response
    assert types.count("psop_update") == 1

    # see result 3 -- on_finish sees untransformed events
    assert any(e["type"] == "agent_request" for e in raw["events"])
    assert any(e["type"] == "agent_response" for e in raw["events"])

    # see result 4 -- raising transformer degrades to the original event, stream still closes
    def raising(evt):
        raise RuntimeError("transform boom")

    stream2 = []
    async for evt in execute_psop(
        psop=_remote_aggregate_psop(), agent_cards=seed_cards, control_point=_TaskCP(),
        on_event=raising, send_timeout_seconds=120,
    ):
        stream2.append(evt)
    types2 = [e["type"] for e in stream2]
    assert types2[0] == "start" and types2[-1] == "close"
    assert "agent_request" in types2 and "agent_response" in types2


# ---- result-callback-005: contain callback exceptions (stub) ----

def _remote_selfloop_psop():
    return {"id": "rc-005", "name": "contain",
            "steps": [
                {"name": "diagnose",
                 "subtasks": [{"description": "probe", "agent": "agentA", "skill": "s"}],
                 "next": [{"step": "report", "condition": ""}]},
                {"name": "report", "step_type": "SelfLoop",
                 "subtasks": [{"description": "report", "agent": "local", "skill": ""}],
                 "next": [{"step": "endNode", "condition": ""}]},
            ]}


class _ExplodeCP(RecordingControlPoint):
    async def on_task(self, request):
        await super().on_task(request)
        raise RuntimeError("on_task exploded")

    async def on_self_task(self, request):
        await super().on_self_task(request)
        return TaskResult.succeeded(("local",))


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("mockagent")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-result-callback-005")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_contain_exceptions_from_on_task_on_event_on_finish():
    """FIT-workflow-engine-sdk-result-callback-005: contain exceptions raised by on_task / on_event / on_finish"""
    stub = StubWorkflowEngineClient()

    # see result 1 + 2 -- on_task raising produces the exact failure sequence
    stream = []
    async for evt in execute_psop(
        psop=_remote_selfloop_psop(), agent_cards=[], control_point=_ExplodeCP(),
        engine_client=stub, send_timeout_seconds=60,
    ):
        stream.append(evt)
    types = [e["type"] for e in stream]
    assert types == [
        "start", "step_start", "task_request", "task_status_changed", "task_response",
        "error", "workflow_complete", "error", "close",
    ]

    diag_entry = stream[4]["data"]
    assert diag_entry["step"] == "diagnose"
    assert diag_entry["status"] == "failed"
    assert diag_entry["error"] == "on_task exploded"
    assert diag_entry["error_code"] == "workflow.execution_failed"

    first_error = stream[5]["data"]
    assert first_error["step"] == "diagnose"
    assert first_error["error_code"] == "workflow.step_failed"
    assert stream[7]["data"]["error"] == "Step execution failed"
    assert "report" not in stream[7]["data"]["step_outputs"]

    # see result 3 -- raising on_event yields original events unchanged
    def raising(evt):
        raise RuntimeError("event boom")

    baseline = []
    async for evt in execute_psop(
        psop=_remote_selfloop_psop(), agent_cards=[], control_point=_ExplodeCP(),
        engine_client=StubWorkflowEngineClient(), send_timeout_seconds=60,
    ):
        baseline.append(evt["type"])

    raised = []
    async for evt in execute_psop(
        psop=_remote_selfloop_psop(), agent_cards=[], control_point=_ExplodeCP(),
        engine_client=StubWorkflowEngineClient(), on_event=raising, send_timeout_seconds=60,
    ):
        raised.append(evt["type"])
    assert raised == baseline
    assert raised[-1] == "close"

    # see result 4 -- raising on_finish does not suppress complete/close on a successful run
    async def finish_boom(result, events):
        raise RuntimeError("finish boom")

    class _OkCP(RecordingControlPoint):
        async def on_task(self, request):
            await super().on_task(request)
            return MessageContent.text(request.instruction)

        async def on_self_task(self, request):
            await super().on_self_task(request)
            return TaskResult.succeeded(("local",))

    ok = []
    async for evt in execute_psop(
        psop=_remote_selfloop_psop(), agent_cards=[], control_point=_OkCP(),
        engine_client=StubWorkflowEngineClient(), on_finish=finish_boom, send_timeout_seconds=60,
    ):
        ok.append(evt["type"])
    assert ok[-2:] == ["complete", "close"]
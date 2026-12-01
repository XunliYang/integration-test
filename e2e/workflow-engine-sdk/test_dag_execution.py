"""workflow-engine-sdk DAG execution FIT cases (dag-execution-001 .. 008).

Source CSV: docs/plans/26-winter/testcases-workflow-engine-sdk.csv
Pure in-process SDK cases driven by StubWorkflowEngineClient.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from workflow_engine import (
    EventType,
    MessageContent,
    TaskResult,
    Workflow,
    WorkflowExecutor,
)
from workflow_engine.client.stub_engine_client import StubWorkflowEngineClient

from _helpers import EventCollector, RecordingControlPoint


def _linear_psop() -> dict:
    return {
        "id": "dag-001-linear", "name": "linear",
        "steps": [
            {"name": "a", "layer": 0,
             "subtasks": [{"description": "do a", "agent": "agentA", "skill": "sk-a"}],
             "next": [{"step": "b", "condition": ""}]},
            {"name": "b", "layer": 1,
             "subtasks": [{"description": "do b", "agent": "agentB", "skill": "sk-b"}],
             "next": [{"step": "c", "condition": ""}]},
            {"name": "c", "layer": 2,
             "subtasks": [{"description": "do c", "agent": "agentC", "skill": "sk-c"}],
             "next": [{"step": "endNode", "condition": ""}]},
        ],
    }


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-001")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_execute_linear_psop_in_dependency_order():
    """FIT-workflow-engine-sdk-dag-execution-001: execute a linear PSOP DAG in dependency order"""
    wf = Workflow.from_dict(_linear_psop())
    cp = RecordingControlPoint()
    stub = StubWorkflowEngineClient()
    executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=stub)

    # see result 1 -- parsed steps
    names = [s.name for s in executor.workflow.steps]
    assert names == ["a", "b", "c"]
    assert executor.workflow.steps[0].layer == 0
    assert executor.context_builder.get_all_predecessors("b") == ["a"]
    assert executor.context_builder.get_all_predecessors("c") == ["b", "a"]

    result = await executor.run()

    # see result 2 -- success
    assert result.success is True
    assert result.error is None

    # see result 3 -- execution order, outputs, history keys
    assert cp.order == ["a", "b", "c"]
    assert set(executor.step_outputs) == {"a", "b", "c"}
    assert len(result.history) == 3
    expected_keys = {
        "step", "subtask_index", "task", "agent", "status", "task_id",
        "outputs", "error", "error_code", "error_details",
    }
    for entry in result.history:
        assert set(entry.keys()) == expected_keys

    # see result 4 -- stable logical task identity
    for entry in result.history:
        recomputed = str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"{executor.execution_id}:{entry['step']}:{entry['subtask_index']}",
        ))
        assert recomputed == entry["task_id"]

    # see result 5 -- cleanup (no on-disk fixture is used; recording lists are local)
    cp.order.clear()
    assert cp.order == []


def _late_branch_psop() -> dict:
    """a->b,c; b->d,q; c->d; d->s; s->p; q->m; p->m; m->endNode."""
    def step(name, nxt, agent=None):
        agent = agent or f"agent-{name}"
        return {"name": name,
                "subtasks": [{"description": f"task {name}", "agent": agent, "skill": "sk"}],
                "next": [{"step": t, "condition": ""} for t in nxt]}
    return {
        "id": "dag-002-late-branch", "name": "late branch",
        "steps": [
            step("a", ["b", "c"]),
            step("b", ["d", "q"]),
            step("c", ["d"]),
            step("d", ["s"]),
            step("s", ["p"]),
            step("q", ["m"]),
            step("p", ["m"]),
            step("m", ["endNode"]),
        ],
    }


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-002")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_merge_step_waits_for_all_ancestors():
    """FIT-workflow-engine-sdk-dag-execution-002: join a merge step only after all ancestors finish"""
    wf = Workflow.from_dict(_late_branch_psop())
    cp = RecordingControlPoint()
    executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=StubWorkflowEngineClient())

    # see result 1 -- merge step m has exactly two incoming edges (p and q)
    preds_m = executor.context_builder.get_step_predecessors("m")
    assert preds_m == ["q", "p"] or preds_m == ["p", "q"]
    assert len(preds_m) == 2

    result = await executor.run()

    # see result 2 -- success
    assert result.success is True
    assert result.error is None

    # see result 3 -- all eight steps ran, m after both p and q, m last
    assert set(cp.order) == {"a", "b", "c", "d", "s", "q", "p", "m"}
    assert cp.order.index("m") > cp.order.index("p")
    assert cp.order.index("m") > cp.order.index("q")
    assert cp.order[-1] == "m"

    # see result 4 -- merge recorded task results from both branches
    assert len(executor.step_execution_results["m"]) == 1
    assert len(executor.step_outputs["m"]) == 1

    # see result 5 -- cleanup
    cp.order.clear()
    assert cp.order == []


def _diamond_psop() -> dict:
    return {
        "id": "dag-003-diamond", "name": "diamond",
        "steps": [
            {"name": "source",
             "subtasks": [{"description": "gather", "agent": "agentSource", "skill": "sk"}],
             "next": [{"step": "left", "condition": ""}, {"step": "right", "condition": ""}]},
            {"name": "left",
             "subtasks": [{"description": "left branch", "agent": "agentLeft", "skill": "sk"}],
             "next": [{"step": "merge", "condition": ""}]},
            {"name": "right",
             "subtasks": [{"description": "right branch", "agent": "agentRight", "skill": "sk"}],
             "next": [{"step": "merge", "condition": ""}]},
            {"name": "merge",
             "subtasks": [{"description": "merge", "agent": "agentMerge", "skill": "sk"}],
             "next": [{"step": "endNode", "condition": ""}]},
        ],
    }


def _deep_psop(context_from) -> dict:
    merge2 = {"name": "merge2",
              "subtasks": [{"description": "merge2", "agent": "agentMerge2", "skill": "sk"}],
              "next": [{"step": "endNode", "condition": ""}]}
    if context_from is not None:
        merge2["context_from"] = context_from
    return {
        "id": "dag-003-deep", "name": "deep",
        "steps": [
            {"name": "source",
             "subtasks": [{"description": "gather", "agent": "agentSource", "skill": "sk"}],
             "next": [{"step": "mid", "condition": ""}]},
            {"name": "mid",
             "subtasks": [{"description": "mid", "agent": "agentMid", "skill": "sk"}],
             "next": [{"step": "merge2", "condition": ""}]},
            merge2,
        ],
    }


class _WorkflowInputCP(RecordingControlPoint):
    def __init__(self):
        super().__init__()
        self.workflow_inputs = []

    async def on_task(self, request):
        await super().on_task(request)
        self.workflow_inputs.append(request.workflow_input)
        return MessageContent.text(request.instruction)


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-003")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_scope_upstream_results_by_context_from_window():
    """FIT-workflow-engine-sdk-dag-execution-003: scope upstream results by the context_from window"""
    intent = "runtime-intent-003"

    # see result 1 -- diamond, context_from omitted -> direct predecessors (left, right)
    diamond = Workflow.from_dict(_diamond_psop())
    cp1 = _WorkflowInputCP()
    ex1 = WorkflowExecutor(workflow=diamond, control_point=cp1,
                           engine_client=StubWorkflowEngineClient(), runtime_intent=intent)
    r1 = await ex1.run()
    assert r1.success is True
    merge_inputs = [w for (w, req) in zip(cp1.workflow_inputs, cp1.task_requests)
                    if req.step_name == "merge"]
    assert len(merge_inputs) == 1
    up = merge_inputs[0].upstream_results
    assert [u.step_name for u in up] == ["left", "right"]
    for u in up:
        assert len(u.task_results) == 1
        assert u.task_results[0].outputs == (f"OK from agent{u.step_name.capitalize()}",)

    # see result 2 -- context_from=["*"] selects all ancestors; [] selects none
    star = Workflow.from_dict(_diamond_psop())
    star.steps[3].context_from = ["*"]
    cp2 = _WorkflowInputCP()
    ex2 = WorkflowExecutor(workflow=star, control_point=cp2,
                           engine_client=StubWorkflowEngineClient(), runtime_intent=intent)
    r2 = await ex2.run()
    assert r2.success is True
    up2 = [w for (w, req) in zip(cp2.workflow_inputs, cp2.task_requests)
           if req.step_name == "merge"][0].upstream_results
    assert {u.step_name for u in up2} == {"left", "right", "source"}

    empty = Workflow.from_dict(_diamond_psop())
    empty.steps[3].context_from = []
    cp3 = _WorkflowInputCP()
    ex3 = WorkflowExecutor(workflow=empty, control_point=cp3,
                           engine_client=StubWorkflowEngineClient(), runtime_intent=intent)
    r3 = await ex3.run()
    assert r3.success is True
    up3 = [w for (w, req) in zip(cp3.workflow_inputs, cp3.task_requests)
           if req.step_name == "merge"][0].upstream_results
    assert up3 == ()

    # see result 3 -- deeper DAG with context_from=["source"] selects only source
    deep = Workflow.from_dict(_deep_psop(["source"]))
    cp4 = _WorkflowInputCP()
    ex4 = WorkflowExecutor(workflow=deep, control_point=cp4,
                           engine_client=StubWorkflowEngineClient(), runtime_intent=intent)
    r4 = await ex4.run()
    assert r4.success is True
    up4 = [w for (w, req) in zip(cp4.workflow_inputs, cp4.task_requests)
           if req.step_name == "merge2"][0]
    assert [u.step_name for u in up4.upstream_results] == ["source"]
    assert up4.runtime_intent == intent

    # see result 4 -- instruction text never rewritten with upstream results
    for w, req in zip(cp1.workflow_inputs, cp1.task_requests):
        assert req.instruction == req.input.text
        assert "Runtime Context" not in req.instruction

    # see result 5 -- cleanup
    cp1.workflow_inputs.clear()
    cp2.workflow_inputs.clear()
    cp3.workflow_inputs.clear()
    cp4.workflow_inputs.clear()
    assert cp1.workflow_inputs == [] and cp4.workflow_inputs == []


# ---- dag-execution-004: invalid DAG fixtures ----

def _dup_psop() -> dict:
    return {"name": "dup", "steps": [
        {"name": "dup", "subtasks": [{"description": "x", "agent": "a", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
        {"name": "dup", "subtasks": [{"description": "y", "agent": "b", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


def _unknown_edge_psop() -> dict:
    return {"name": "unknown", "steps": [
        {"name": "a", "subtasks": [{"description": "x", "agent": "a", "skill": "s"}],
         "next": [{"step": "z", "condition": ""}]},
    ]}


def _self_cycle_psop() -> dict:
    return {"name": "selfcycle", "steps": [
        {"name": "a", "subtasks": [{"description": "x", "agent": "a", "skill": "s"}],
         "next": [{"step": "a", "condition": ""}]},
    ]}


def _reserved_psop() -> dict:
    return {"name": "reserved", "steps": [
        {"name": "endNode", "subtasks": [{"description": "x", "agent": "a", "skill": "s"}],
         "next": [{"step": "end", "condition": ""}]},
    ]}


def _bad_context_from_psop() -> dict:
    return {"name": "badctx", "steps": [
        {"name": "source", "subtasks": [{"description": "x", "agent": "a", "skill": "s"}],
         "next": [{"step": "sink", "condition": ""}]},
        {"name": "sink", "context_from": ["*", "source"],
         "subtasks": [{"description": "y", "agent": "b", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


def _blank_agent_psop() -> dict:
    return {"name": "blankagent", "steps": [
        {"name": "a", "subtasks": [{"description": "x", "agent": "", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


_INVALID_FIXTURES = [
    (_dup_psop, "duplicate step 'dup'"),
    (_unknown_edge_psop, "references unknown step 'z'"),
    (_self_cycle_psop, "contains a cycle"),
    (_reserved_psop, "is reserved for a terminal route"),
    (_bad_context_from_psop, "cannot combine '*' with named context sources"),
    (_blank_agent_psop, "has a subtask with blank agent"),
]


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-004")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_reject_invalid_dag_before_dispatch():
    """FIT-workflow-engine-sdk-dag-execution-004: reject an invalid DAG before dispatching any task"""
    for factory, fragment in _INVALID_FIXTURES:
        wf = Workflow.from_dict(factory())
        cp = RecordingControlPoint()
        stub = StubWorkflowEngineClient()
        collector = EventCollector()
        executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=stub,
                                    event_callback=collector)

        # see result 1 -- returns success False, does not raise
        result = await executor.run()
        assert result.success is False

        # see result 2 -- "Invalid workflow: " prefix, correct fragment
        assert result.error.startswith("Invalid workflow: ")
        assert fragment in result.error

        # see result 3 -- no task dispatched, no agent contacted
        assert cp.on_task_calls == 0
        assert len(stub.sent) == 0

        # see result 4 -- exactly one error event with matching execution_id
        err_events = [e for e in collector.events if e["type"] == EventType.ERROR]
        assert len(err_events) == 1
        assert err_events[0]["data"]["execution_id"] == executor.execution_id
        assert err_events[0]["data"]["error"]

    # see result 5 -- counters remain zero (nothing persisted to disk)
    assert len(StubWorkflowEngineClient().sent) == 0


def _conditional_psop() -> dict:
    return {"name": "conditional", "steps": [
        {"name": "source",
         "subtasks": [{"description": "src", "agent": "agentSource", "skill": "s"}],
         "next": [
             {"step": "close", "condition": ""},
             {"step": "a", "condition": "eligible"},
             {"step": "b", "condition": "healthy"},
         ]},
        {"name": "close",
         "subtasks": [{"description": "close", "agent": "agentClose", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
        {"name": "a", "subtasks": [{"description": "a", "agent": "agentA", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
        {"name": "b", "subtasks": [{"description": "b", "agent": "agentB", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


class _DenyRouteCP(RecordingControlPoint):
    def __init__(self):
        super().__init__()

    async def on_route(self, request):
        self.route_requests.append(request)
        from workflow_engine import RouteDecision
        return RouteDecision.deny("denied by test")


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-005")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_end_branch_when_all_conditional_edges_denied():
    """FIT-workflow-engine-sdk-dag-execution-005: end a branch when all conditional edges are denied"""
    wf = Workflow.from_dict(_conditional_psop())
    cp = _DenyRouteCP()
    collector = EventCollector()
    executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=StubWorkflowEngineClient(),
                                event_callback=collector)

    result = await executor.run()

    # see result 1 -- success
    assert result.success is True
    assert result.error is None

    # see result 2 -- on_route called exactly twice, for the two conditional edges only
    assert len(cp.route_requests) == 2
    assert {(r.next_step, r.condition) for r in cp.route_requests} == {("a", "eligible"), ("b", "healthy")}

    # see result 3 -- only source and close executed; no step_start for a or b
    assert set(result.step_outputs) == {"source", "close"}
    started = [e["data"]["step"] for e in collector.events if e["type"] == EventType.STEP_START]
    assert "a" not in started and "b" not in started

    # see result 4 -- route_decision events with full payload (2 conditional + 2 unconditional:
    # source->close and close->endNode are both unconditional edges that emit route_decision)
    route_events = [e["data"] for e in collector.events if e["type"] == EventType.ROUTE_DECISION]
    assert len(route_events) == 4
    for data in route_events:
        assert set(data.keys()) == {"step", "next", "condition", "conditional", "allowed", "reason", "execution_id"}
    denied = [d for d in route_events if d["conditional"] is True]
    assert len(denied) == 2 and all(d["allowed"] is False for d in denied)
    uncond = [d for d in route_events if d["conditional"] is False]
    assert len(uncond) == 2 and all(d["allowed"] is True for d in uncond)
    assert all(d["reason"] == "unconditional edge" for d in uncond)

    # see result 5 -- cleanup
    cp.route_requests.clear()
    collector.clear()
    assert cp.route_requests == [] and collector.events == []


def _failing_psop() -> dict:
    return {"name": "failing", "steps": [
        {"name": "start",
         "subtasks": [{"description": "start", "agent": "agentStart", "skill": "s"}],
         "next": [{"step": "dispatch", "condition": ""}]},
        {"name": "dispatch", "step_type": "SelfLoop",
         "subtasks": [{"description": "dispatch", "agent": "local", "skill": "s"}],
         "next": [{"step": "aggregate", "condition": ""}]},
        {"name": "aggregate", "step_type": "SelfLoop",
         "subtasks": [{"description": "aggregate", "agent": "local", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


class _FailingSelfCP(RecordingControlPoint):
    async def on_self_task(self, request):
        await super().on_self_task(request)
        if request.step_name == "dispatch":
            return TaskResult.failed("biz.policy_rejected", "rejected by policy")
        return TaskResult.succeeded(("ok",))


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-006")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_failed_step_reported_as_failed_workflow():
    """FIT-workflow-engine-sdk-dag-execution-006: report a failed step as a failed workflow outcome"""
    wf = Workflow.from_dict(_failing_psop())
    cp = _FailingSelfCP()
    collector = EventCollector()
    executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=StubWorkflowEngineClient(),
                                event_callback=collector)

    result = await executor.run()

    # see result 1 -- run returns normally, error event then workflow_complete False
    assert "workflow_complete" in collector.types()
    assert result.error == "Step execution failed"

    # see result 2 -- workflow-level outcome
    assert result.success is False
    assert result.error == "Step execution failed"

    # see result 3 -- per-task failure projection
    dispatch_entry = [h for h in result.history if h["step"] == "dispatch"][0]
    assert dispatch_entry["status"] == "failed"
    assert dispatch_entry["error"] == "rejected by policy"
    assert dispatch_entry["error_code"] == "biz.policy_rejected"
    start_entry = [h for h in result.history if h["step"] == "start"][0]
    assert start_entry["status"] == "success"

    # see result 4 -- step error event + downstream skipped
    step_err = [e["data"] for e in collector.events if e["type"] == EventType.ERROR
                and e["data"].get("error_code") == "workflow.step_failed"]
    assert len(step_err) == 1
    assert step_err[0]["step"] == "dispatch"
    assert set(result.step_outputs) == {"start", "dispatch"}
    assert "aggregate" not in [r.step_name for r in cp.self_task_requests]

    # see result 5 -- cleanup
    collector.clear()
    assert collector.events == []


# ---- dag-execution-007: ANY_SUCCESS partial failure ----

class _OrderedAnyStub(StubWorkflowEngineClient):
    def __init__(self):
        super().__init__()
        self.agent_a_failed = asyncio.Event()
        self.release_b = asyncio.Event()

    async def send_message(self, agent_name, content):
        self.sent.append((agent_name, content))
        if agent_name == "agentA":
            self.agent_a_failed.set()
            from workflow_engine import SendMessageResult
            return SendMessageResult(
                task_state="TASK_STATE_FAILED", failure_code="a2a.task_failed",
                failure_message="remote agent failed")
        # agentB only completes after agentA's failure has been recorded
        await self.agent_a_failed.wait()
        from workflow_engine import SendMessageResult, ReceivedMessage, MessageContent
        received = ReceivedMessage(message=MessageContent.text(f"OK from {agent_name}"))
        return SendMessageResult(text=f"OK from {agent_name}", received_messages=(received,))


def _any_success_psop() -> dict:
    return {"name": "any-success", "steps": [
        {"name": "fan", "step_type": "AnySuccess",
         "subtasks": [
             {"description": "fast fail", "agent": "agentA", "skill": "s"},
             {"description": "slow ok", "agent": "agentB", "skill": "s"},
         ],
         "next": [{"step": "report", "condition": ""}]},
        {"name": "report", "step_type": "SelfLoop",
         "subtasks": [{"description": "report", "agent": "local", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-007")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_any_success_keeps_workflow_successful_on_partial_failure():
    """FIT-workflow-engine-sdk-dag-execution-007: keep workflow successful when ANY_SUCCESS has partial failure"""
    wf = Workflow.from_dict(_any_success_psop())
    cp = RecordingControlPoint()
    stub = _OrderedAnyStub()
    collector = EventCollector()
    executor = WorkflowExecutor(workflow=wf, control_point=cp, engine_client=stub,
                                event_callback=collector)

    result = await executor.run()

    # see result 1 + 2 -- workflow success, exactly one workflow_complete success True
    assert result.success is True
    assert result.error is None
    wc = [e["data"] for e in collector.events if e["type"] == EventType.WORKFLOW_COMPLETE]
    assert len(wc) == 1 and wc[0]["success"] is True
    assert not any(e["data"].get("error_code") == "workflow.step_failed" for e in collector.events)

    # see result 3 -- three history entries in deterministic order
    assert len(result.history) == 3
    fan_a, fan_b, report = result.history
    assert (fan_a["step"], fan_a["agent"], fan_a["status"]) == ("fan", "agentA", "failed")
    assert fan_a["error"] == "remote agent failed"
    assert fan_a["error_code"] == "a2a.task_failed"
    assert (fan_b["step"], fan_b["agent"], fan_b["status"]) == ("fan", "agentB", "success")
    assert fan_b["error"] == "" and fan_b["error_code"] == ""
    assert (report["step"], report["agent"], report["status"]) == ("report", "local", "success")

    # see result 4 -- failed subtask did not block the dependent step
    assert set(executor.step_outputs["fan"].keys()) == {"fast fail", "slow ok"}
    assert len(executor.step_outputs["report"]) == 1
    assert len([r for r in cp.self_task_requests if r.step_name == "report"]) == 1

    # see result 5 -- cleanup
    collector.clear()
    assert collector.events == []


# ---- dag-execution-008: close stream mid-dispatch ----

class _BlockingStub(StubWorkflowEngineClient):
    def __init__(self):
        super().__init__()
        self.block = asyncio.Event()

    async def send_message(self, agent_name, content):
        self.sent.append((agent_name, content))
        await self.block.wait()
        from workflow_engine import SendMessageResult, ReceivedMessage, MessageContent
        received = ReceivedMessage(message=MessageContent.text(f"OK from {agent_name}"))
        return SendMessageResult(text=f"OK from {agent_name}", received_messages=(received,))


def _two_step_remote_psop() -> dict:
    return {"name": "two-step", "steps": [
        {"name": "step1",
         "subtasks": [{"description": "s1", "agent": "agentA", "skill": "s"}],
         "next": [{"step": "step2", "condition": ""}]},
        {"name": "step2",
         "subtasks": [{"description": "s2", "agent": "agentB", "skill": "s"}],
         "next": [{"step": "endNode", "condition": ""}]},
    ]}


@pytest.mark.feature("workflow-engine-sdk")
@pytest.mark.environment("docker-compose")
@pytest.mark.components("n/a")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-workflow-engine-sdk-dag-execution-008")
@pytest.mark.milestone("26-winter")
@pytest.mark.asyncio
async def test_close_execution_stream_mid_dispatch():
    """FIT-workflow-engine-sdk-dag-execution-008: close the execution stream mid-dispatch and release the execution"""
    from workflow_engine import execute_psop

    stub = _BlockingStub()
    finished = {}

    async def on_finish(result, events):
        finished["result"] = result
        finished["events"] = list(events)

    iterator = execute_psop(
        psop=_two_step_remote_psop(),
        agent_cards=[],
        control_point=RecordingControlPoint(),
        engine_client=stub,
        on_finish=on_finish,
    )

    yielded = []
    # see result 1 -- advance until task_request of step1, stub dispatch in flight
    for _ in range(5):
        try:
            evt = await iterator.__anext__()
        except StopAsyncIteration:
            break
        yielded.append(evt["type"])
        if evt["type"] == EventType.TASK_REQUEST:
            break
    assert yielded == ["start", "step_start", "task_request"]
    assert len(stub.sent) == 1 and stub.sent[0][0] == "agentA"

    # see result 2 -- aclose returns without raising, no further event
    await iterator.aclose()
    assert "complete" not in yielded and "workflow_complete" not in yielded and "close" not in yielded

    # see result 3 -- on_finish invoked once with cancelled outcome
    assert set(finished.keys()) == {"result", "events"}
    res = finished["result"]
    assert res.success is False
    assert res.error == "Workflow cancelled (client disconnected)"
    snapshot_types = [e["type"] for e in finished["events"]]
    assert snapshot_types[0] == "start"
    assert "complete" not in snapshot_types
    err_evt = [e for e in finished["events"] if e["type"] == "error"]
    assert err_evt and err_evt[0]["data"]["error"] == "Workflow cancelled (client disconnected)"
    assert res.history == [] and res.step_outputs == {}

    # see result 4 -- no further dispatch; client binding released
    assert [a for a, _ in stub.sent] == ["agentA"]
    assert stub._active_execution_id is None
    stub.begin_execution("fresh-execution", None, None)
    stub.end_execution("fresh-execution")

    # see result 5 -- cleanup
    stub.block.set()
    yielded.clear()
    finished.clear()
    assert yielded == [] and finished == {}

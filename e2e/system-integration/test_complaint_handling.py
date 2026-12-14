"""SIT S4: home broadband complaint handling - branch workflows with openan-demo mockagent workers,
conditional routing to autonomous closure or expert handoff.

Source case table: docs/plans/26-winter/testcases-system-integration.csv
Covered case IDs: SIT-complaint-handling-001 .. SIT-complaint-handling-007
Specification: docs/plans/26-winter/sit-specs/complaint-handling.md

The workers are mockagent instances (a test dependency): they answer the Host Agent's
Task-T request from stub data, so worker artifacts are asserted by presence, part type and
dataset-match metadata - never by stub wording.
"""

from __future__ import annotations

import threading

import pytest

from utils import flows, psops
from utils import rules as rules_mod
from utils.http import HttpError, request
from utils.marks import sit_case
from utils.sse import of_type

pytestmark = [getattr(pytest.mark, "system-integration"), getattr(pytest.mark, "online"), getattr(pytest.mark, "26-winter")]

OC_MOCK = "orchestration-center;registry-center;workflow-exec-engine;a2a-t-sdk;mockagent"
HOST = psops.HOST_AGENT
CLOSURE_STEPS = [psops.STEP_CITY2, psops.STEP_MERGE, psops.STEP_CLOSURE]
HANDOFF_STEPS = [psops.STEP_CITY2, psops.STEP_MERGE, psops.STEP_HANDOFF]


# ---- helpers ----------------------------------------------------------------------


def _gateway_ready(sit_env) -> bool:
    if not sit_env.mockagent_gateway_url:
        pytest.skip("MOCKAGENT_GATEWAY_URL is not set (S4 needs the mockagent workers)")
    try:
        res = request("GET", sit_env.mockagent_gateway_url + "/health", timeout=15.0)
    except HttpError as exc:
        pytest.skip(f"mockagent gateway unavailable: {exc}")
    if res.status != 200:
        pytest.skip(f"mockagent gateway health: HTTP {res.status}")
    listed = {a.get("id") for a in (res.json or {}).get("agents") or []}
    missing = [i for i in psops.GATEWAY_INSTANCES if i not in listed]
    if missing:
        pytest.skip(f"mockagent gateway does not run the S4 workers {missing}; see README bring-up step 4")


def _execute(center, psop_id, evidence, label):
    frames = center.execute_psop(psop_id)
    evidence(f"{label}-frames", frames)
    return frames


def _response_for(frames, agent: str) -> dict:
    responses = [r for r in flows.agent_responses(frames) if r.get("agent") == agent]
    assert len(responses) == 1, f"expected one agent_response for {agent}, got {len(responses)}"
    return responses[0]


def _conditional_decisions(frames) -> dict:
    """``route_decision`` of the two conditional edges that leave ``merge_analysis``.

    The engine reports a ``route_decision`` for every edge, so the stream also carries the
    unconditional ones (``diagnosis_city2 -> merge_analysis`` and ``<target> -> end``); the case
    reads the closure / handoff decisions only.
    """
    decisions = flows.route_decisions(frames)
    return {step: decisions[step] for step in (psops.STEP_CLOSURE, psops.STEP_HANDOFF) if step in decisions}


def _assert_branch_run(frames, workers: list[str], route: str):
    flows.assert_center_prefix(frames)
    flows.assert_terminal(frames, "complete")
    assert flows.requested_workers(frames) == workers, flows.requested_workers(frames)
    decisions = flows.route_decisions(frames)
    assert _conditional_decisions(frames) == {psops.STEP_CLOSURE: route == "closure", psops.STEP_HANDOFF: route == "handoff"}, decisions
    started = {f["data"].get("step") for f in of_type(frames, "step_start")}
    target, other = (psops.STEP_CLOSURE, psops.STEP_HANDOFF) if route == "closure" else (psops.STEP_HANDOFF, psops.STEP_CLOSURE)
    assert target in started and other not in started, started
    for worker in workers:
        artifacts = flows.artifact_payloads(_response_for(frames, worker))
        assert len(artifacts) == 1, f"{worker}: expected one artifact, got {len(artifacts)}"


def _assert_customer_care_artifact(frames):
    artifacts = flows.artifact_payloads(_response_for(frames, psops.WORKER_CUSTOMER_CARE))[0]
    assert any("text" in p for p in artifacts.get("parts") or []), artifacts
    assert "openan.datasetMatch" in (artifacts.get("metadata") or {}), artifacts.get("metadata")


def _templates(run_id: str, label: str) -> dict[str, dict]:
    return {"A": psops.generation_template(psops.branch(psops.BRANCH_A, run_id, f"{label}A"), f"sit-{run_id}-generated-A"),
            "B": psops.generation_template(psops.branch(psops.BRANCH_B, run_id, f"{label}B"), f"sit-{run_id}-generated-B")}


# ---- S4 ---------------------------------------------------------------------------


@sit_case("SIT-complaint-handling-001", priority="P0", execution="smoke", components=OC_MOCK)
def test_execute_branch_a_closes_autonomously_with_three_workers(center, run_id, psop_factory, mock_rules, sit_env, evidence):
    """SIT-complaint-handling-001: branch A (outage/billing) closes autonomously with exactly its three workers"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    listed = {c.get("name") for c in center.agent_cards().data()}          # 1
    assert set(psops.BRANCH_A) <= listed, listed
    assert all("stub-responder" in {s.get("id") for s in next(c for c in center.agent_cards().data() if c["name"] == w).get("skills", [])}
               for w in psops.BRANCH_A)
    psop_id = psop_factory.create(psops.branch(psops.BRANCH_A, run_id, "001", route="closure"))

    frames = _execute(center, psop_id, evidence, "001")                     # 2
    _assert_branch_run(frames, psops.BRANCH_A, "closure")                   # 3, 4
    _assert_customer_care_artifact(frames)
    flows.assert_record(flows.record_of(center, psop_id), "success", steps=CLOSURE_STEPS)  # 5
    psop_factory.delete_all()                                                # 6
    psop_factory.assert_deleted()


@sit_case("SIT-complaint-handling-002", priority="P0", execution="smoke", components=OC_MOCK)
def test_execute_branch_b_closes_autonomously_with_three_workers(center, run_id, psop_factory, mock_rules, sit_env, evidence):
    """SIT-complaint-handling-002: branch B (streaming/speed) closes autonomously with exactly its three workers"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.branch(psops.BRANCH_B, run_id, "002", route="closure"))

    frames = _execute(center, psop_id, evidence, "002")                     # 1
    assert flows.requested_workers(frames) == psops.BRANCH_B, flows.requested_workers(frames)  # 2
    decisions = flows.route_decisions(frames)
    assert _conditional_decisions(frames) == {psops.STEP_CLOSURE: True, psops.STEP_HANDOFF: False}, decisions
    _assert_branch_run(frames, psops.BRANCH_B, "closure")
    flows.assert_record(flows.record_of(center, psop_id), "success", steps=CLOSURE_STEPS)  # 3
    psop_factory.delete_all()                                                # 4
    psop_factory.assert_deleted()


@sit_case("SIT-complaint-handling-003", priority="P0", execution="smoke", components=OC_MOCK)
def test_generate_recall_and_execute_branches_by_intent(center, run_id, psop_factory, mock_rules, sit_env, evidence):
    """SIT-complaint-handling-003: Intent is generated into the branch workflow, recalled by Intent and executed by the intent-driven entry"""
    _gateway_ready(sit_env)
    marker_a = f"sit-{run_id}-003-no-internet-for-two-days"
    marker_b = f"sit-{run_id}-003-youtube-and-netflix-playback-is-slow"
    templates = _templates(run_id, "003")
    mock_rules(rules_mod.rules(generation={marker_a: templates["A"], marker_b: templates["B"]},
                                retrieval={marker_a: [templates["A"]["name"]], marker_b: [templates["B"]["name"]]}))

    res_a = center.generate_intent(marker_a)
    res_b = center.generate_intent(marker_b)                                # 1
    evidence("003-generated-a", res_a.body)
    evidence("003-generated-b", res_b.body)
    assert res_a.status == 201 and res_b.status == 201, (res_a.body[:200], res_b.body[:200])
    psop_a, psop_b = res_a.data(), res_b.data()
    psop_factory.ids += [psop_a["id"], psop_b["id"]]
    assert psops.agents_of(psop_a) | {HOST} == set(psops.BRANCH_A) | {HOST}, psops.agents_of(psop_a)
    assert psops.agents_of(psop_b) | {HOST} == set(psops.BRANCH_B) | {HOST}, psops.agents_of(psop_b)
    edges = {e["step"]: e["condition"] for e in psop_a["steps"][1]["next"]}
    assert "route=allow" in edges[psops.STEP_CLOSURE] and "route=deny" in edges[psops.STEP_HANDOFF], edges
    ids_a = [r["workflow_id"] for r in center.search(marker_a).data()]      # 2
    ids_b = [r["workflow_id"] for r in center.search(marker_b).data()]
    assert ids_a == [psop_a["id"]] and ids_b == [psop_b["id"]], (ids_a, ids_b)

    frames_a, frames_b = center.execute_by_task(marker_a), center.execute_by_task(marker_b)  # 3
    evidence("003-frames-a", frames_a)
    evidence("003-frames-b", frames_b)
    for frames, psop, workers in ((frames_a, psop_a, psops.BRANCH_A), (frames_b, psop_b, psops.BRANCH_B)):
        seen = [f.get("type") for f in frames]
        phases = [f["data"].get("phase") for f in frames if f.get("type") == "start"]
        assert phases[:2] == ["searching", "loading"], phases
        assert frames[1]["data"].get("workflow_id") == psop["id"]
        assert "dispatching" in phases and seen[-1] in ("complete", "close"), seen
        assert flows.requested_workers(frames) == workers, flows.requested_workers(frames)
    assert flows.record_of(center, psop_a["id"])["status"] == "success"    # 4
    assert flows.record_of(center, psop_b["id"])["status"] == "success"
    psop_factory.delete_all()                                               # 5
    psop_factory.assert_deleted()


@sit_case("SIT-complaint-handling-004", priority="P1", execution="full", components=OC_MOCK)
def test_unresolved_complaint_routes_to_expert_handoff_with_context(center, run_id, psop_factory, mock_rules, sit_env, mock_llm, evidence):
    """SIT-complaint-handling-004: unresolved complaint routes to expert handoff carrying every upstream result"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.branch(psops.BRANCH_A, run_id, "004", route="handoff"))

    frames = _execute(center, psop_id, evidence, "004")                     # 1
    _assert_branch_run(frames, psops.BRANCH_A, "handoff")                   # 2
    prompts = mock_llm.chat_requests("performing a self-loop", psops.HANDOFF_TASK)  # 3
    assert len(prompts) == 1, f"expected one expert-handoff SelfLoop prompt, got {len(prompts)}"
    prompt = str(prompts[0]["body"]["messages"][-1]["content"])
    evidence("004-handoff-prompt", prompt)
    assert "### diagnosis_city2" in prompt and "### merge_analysis" in prompt, prompt[:500]
    context_start = prompt.index("# Execution Context")
    context_end = prompt.index("# Task")
    context = prompt[context_start:context_end]
    for worker in psops.BRANCH_A:
        assert worker in context, f"{worker} result missing from the handoff context"
    outputs = flows.complete_outputs(frames)                                # 4
    assert set(outputs) == set(HANDOFF_STEPS), list(outputs)
    psop_factory.delete_all()                                               # 5
    psop_factory.assert_deleted()
    mock_llm.clear_requests()
    mock_llm.assert_requests_empty()


@sit_case("SIT-complaint-handling-005", priority="P1", execution="full", components=OC_MOCK)
def test_unreachable_worker_fails_execution(center, run_id, psop_factory, mock_rules, sit_env, card_factory, unreachable_card_template, evidence):
    """SIT-complaint-handling-005: registered but unreachable worker fails the execution"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    card_factory.register(dict(unreachable_card_template, name=psops.WORKER_UNREACHABLE))
    psop = psops.replace_branch_worker(psops.branch(psops.BRANCH_A, run_id, "005"), psops.WORKER_BILLING, psops.WORKER_UNREACHABLE)
    psop_id = psop_factory.create(psop)

    frames = _execute(center, psop_id, evidence, "005")
    statuses = {r["agent"]: r["status"] for r in flows.task_responses(frames, psops.STEP_CITY2)}
    assert statuses == {psops.WORKER_CUSTOMER_CARE: "success", psops.WORKER_UNREACHABLE: "failed", psops.WORKER_FAN: "success"}, statuses
    failed = flows.task_responses(frames, psops.STEP_CITY2)[[r["agent"] for r in flows.task_responses(frames, psops.STEP_CITY2)].index(psops.WORKER_UNREACHABLE)]
    flows.assert_transport_error(failed)
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id)["status"] == "failed"
    psop_factory.delete_all()                                               # 2
    card_factory.delete_all()
    psop_factory.assert_deleted()
    card_factory.assert_deleted()


@sit_case("SIT-complaint-handling-006", priority="P1", execution="full", components=OC_MOCK)
def test_unregistered_worker_fails_before_request(center, run_id, psop_factory, mock_rules, sit_env, evidence):
    """SIT-complaint-handling-006: worker not registered fails before any request is sent"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    assert all(c.get("name") != psops.WORKER_UNREGISTERED for c in center.agent_cards().data())
    psop = psops.replace_branch_worker(psops.branch(psops.BRANCH_A, run_id, "006"), psops.WORKER_BILLING, psops.WORKER_UNREGISTERED)
    psop_id = psop_factory.create(psop)

    frames = _execute(center, psop_id, evidence, "006")
    responses = flows.task_responses(frames, psops.STEP_CITY2)
    failed = [r for r in responses if r.get("agent") == psops.WORKER_UNREGISTERED]
    assert len(failed) == 1 and failed[0].get("status") == "failed", failed
    assert not flows.artifact_payloads(failed[0]), "no agent response may be recorded"
    # the agent-level cause rides on the failing task_response; the error frames carry step-level text
    assert "Agent not found" in str(failed[0].get("error")), failed[0].get("error")
    assert not of_type(frames, "agent_request") or all(
        f["data"].get("agent") != psops.WORKER_UNREGISTERED for f in of_type(frames, "agent_request")), \
        "no request may be sent to the unregistered worker"
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id)["status"] == "failed"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-complaint-handling-007", priority="P2", execution="full", components=OC_MOCK)
def test_concurrent_branch_complaints_stay_isolated(center, run_id, psop_factory, mock_rules, sit_env, evidence):
    """SIT-complaint-handling-007: concurrent complaints of both branches stay isolated"""
    _gateway_ready(sit_env)
    mock_rules(rules_mod.rules())
    psop_a = psop_factory.create(psops.branch(psops.BRANCH_A, run_id, "007A"))
    psop_b = psop_factory.create(psops.branch(psops.BRANCH_B, run_id, "007B"))

    results: dict[str, list[dict]] = {}

    def run(key: str, psop_id: str) -> None:
        results[key] = center.execute_psop(psop_id)

    threads = [threading.Thread(target=run, args=("A", psop_a)), threading.Thread(target=run, args=("B", psop_b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(900)
    frames_a, frames_b = results["A"], results["B"]                         # 1
    evidence("007-frames-a", frames_a)
    evidence("007-frames-b", frames_b)
    flows.assert_terminal(frames_a, "complete")
    flows.assert_terminal(frames_b, "complete")
    assert flows.requested_workers(frames_a) == psops.BRANCH_A
    assert flows.requested_workers(frames_b) == psops.BRANCH_B
    task_ids_a = {r.get("task_id") for r in flows.task_requests(frames_a)}
    task_ids_b = {r.get("task_id") for r in flows.task_requests(frames_b)}
    assert task_ids_a and task_ids_b and not (task_ids_a & task_ids_b), (task_ids_a, task_ids_b)
    responses_a = {flows.dump(r) for r in flows.agent_responses(frames_a)}
    responses_b = {flows.dump(r) for r in flows.agent_responses(frames_b)}
    assert not (responses_a & responses_b), "an agent response appeared in both streams"
    assert flows.record_of(center, psop_a)["status"] == "success"          # 2
    assert flows.record_of(center, psop_b)["status"] == "success"
    psop_factory.delete_all()                                               # 3
    psop_factory.assert_deleted()

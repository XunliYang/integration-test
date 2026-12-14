"""SIT S3: cross-domain collaborative complaint handling without a pre-coded workflow - the
Orchestration Center generates the PSOP from the Intent, recalls it, and the Host Agent executes it.

Source case table: docs/plans/26-winter/testcases-system-integration.csv
Covered case IDs: SIT-cross-domain-complaint-001 .. SIT-cross-domain-complaint-008
Specification: docs/plans/26-winter/sit-specs/cross-domain-complaint.md

The Mock LLM answers the center's generation and retrieval calls from rule tables keyed on the
case's Intent marker; its PSOP templates carry real agent and skill names, which the Mock LLM
turns into the catalog tokens the generator expects.
"""

from __future__ import annotations

import threading

import pytest

from utils import flows, psops
from utils import rules as rules_mod
from utils.marks import sit_case
from utils.sse import of_type, types

pytestmark = [getattr(pytest.mark, "system-integration"), getattr(pytest.mark, "online"), getattr(pytest.mark, "26-winter")]

OC = "orchestration-center;registry-center;workflow-exec-engine;a2a-t-sdk"
CITY1, CITY2, HOST = psops.CITY1, psops.CITY2, psops.HOST_AGENT


# ---- helpers ----------------------------------------------------------------------


def _marker(run_id: str, case: str, tag: str) -> str:
    return f"sit-{run_id}-{case}-intent-{tag}"


def _templates(run_id: str, label: str) -> dict[str, dict]:
    """PSOP templates the Mock LLM generation table serves, with real agent and skill names."""
    single = psops.single_city(psops.STEP_CITY2, run_id, label)
    single["steps"][0]["next"] = [{"step": psops.STEP_MERGE, "condition": ""}]
    single["steps"].append({"name": psops.STEP_MERGE, "type": "SelfLoop", "layer": 1, "context_from": [psops.STEP_CITY2],
                            "subtasks": [{"description": "汇总诊断结论", "agent": HOST, "skill": psops.HOST_SKILL}],
                            "next": [{"step": "end", "condition": ""}]})
    return {"A": psops.generation_template(single, f"sit-{run_id}-generated-A"),
            "B": psops.generation_template(psops.two_city(run_id, label), f"sit-{run_id}-generated-B")}


def _generate(center, intent: str, name: str, evidence):
    res = center.generate_intent(intent, name)
    evidence(f"generate-{name}", res.body)
    return res


def _assert_generated(res, intent: str, name: str, steps: list[str], agents: set[str]):
    assert res.status == 201, f"expected 201, got {res.status} {res.body[:300]}"
    body = res.envelope()
    assert body.get("status") == "success", body
    psop = body["data"]
    assert psop.get("source") == "ai_intent" and psop.get("user_intent") == intent, (psop.get("source"), psop.get("user_intent"))
    assert psop.get("name") == name, psop.get("name")
    assert psops.step_names(psop) == steps, psops.step_names(psop)
    assert psops.agents_of(psop) == agents, psops.agents_of(psop)
    registered = {HOST, CITY1, CITY2}
    for step in psop["steps"]:
        for task in step["subtasks"]:
            assert task["agent"] in registered and not str(task["skill"]).startswith("s"), task
    return psop


# ---- S3 ---------------------------------------------------------------------------


@sit_case("SIT-cross-domain-complaint-001", priority="P0", execution="smoke", components=OC)
def test_generate_novel_intent_into_saved_psop_and_execute(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-cross-domain-complaint-001: novel Intent is generated into a saved PSOP and executed to completion"""
    marker = _marker(run_id, "001", "B")
    mock_rules(rules_mod.rules(generation={marker: _templates(run_id, "001")["B"]}))

    res = _generate(center, marker, f"sit-{run_id}-001-name", evidence)   # 1
    psop = _assert_generated(res, marker, f"sit-{run_id}-001-name",
                             [psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE], {CITY1, CITY2, HOST})
    psop_factory.ids.append(psop["id"])
    stored = center.external_psop(psop["id"])                              # 2
    assert stored.status == 200 and stored.data().get("id") == psop["id"] and stored.data().get("revision"), stored.body[:200]
    assert psops.step_names(stored.data()) == psops.step_names(psop)

    frames = center.execute_psop(psop["id"])                               # 3
    evidence("001-frames", frames)
    flows.assert_terminal(frames, "complete")
    assert [f["type"] for f in flows.negotiation_frames(frames, CITY1)] == ["negotiation_request", "negotiation_resolved"]
    assert flows.negotiation_frames(frames, CITY2) == []
    # the merge request must follow both diagnosis steps; the merge step's own step_complete
    # naturally follows its request, so only the diagnosis steps are compared
    diagnosis_done = [i for i, f in enumerate(frames) if f.get("type") == "step_complete"
                      and f.get("data", {}).get("step") in (psops.STEP_CITY1, psops.STEP_CITY2)]
    merge = [i for i, f in enumerate(frames) if f.get("type") == "task_request" and f["data"].get("step") == psops.STEP_MERGE]
    assert len(diagnosis_done) == 2 and len(merge) == 1, (diagnosis_done, merge)
    assert merge[0] > max(diagnosis_done), f"merge_analysis requested at {merge[0]} before both diagnosis steps completed at {diagnosis_done}"
    flows.assert_record(flows.record_of(center, psop["id"]), "success",      # 4
                        steps=[psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE])
    psop_factory.delete_all()                                               # 5
    psop_factory.assert_deleted()


@sit_case("SIT-cross-domain-complaint-002", priority="P0", execution="smoke", components=OC)
def test_recall_generated_psop_by_intent_and_execute(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-cross-domain-complaint-002: generated PSOP is recalled by Intent and executed by the intent-driven entry"""
    marker = _marker(run_id, "002", "A")
    template = _templates(run_id, "002")["A"]
    mock_rules(rules_mod.rules(generation={marker: template}, retrieval={marker: [template["name"]]}))

    res = _generate(center, marker, None, evidence)                         # 1
    psop = _assert_generated(res, marker, template["name"], [psops.STEP_CITY2, psops.STEP_MERGE], {CITY2, HOST})
    psop_factory.ids.append(psop["id"])
    search = center.search(marker, top_n=3)                                 # 2
    assert search.status == 200, search.body[:200]
    results = search.data()
    assert [r.get("workflow_id") for r in results] == [psop["id"]], results
    retrieved = center.retrieve_by_intent(marker)                           # 3
    assert retrieved.status == 200 and (retrieved.data() or {}).get("id") == psop["id"], retrieved.body[:200]
    before = center.workflow_ids()

    frames = center.execute_by_task(marker)                                 # 4
    evidence("002-frames", frames)
    seen = types(frames)
    assert seen[0] == "start" and frames[0]["data"].get("phase") == "searching", frames[0]
    assert seen[1] == "start" and frames[1]["data"].get("phase") == "loading" and frames[1]["data"].get("workflow_id") == psop["id"], frames[1]
    # the intent-driven entry publishes the recalled PSOP (psop_update) between loading and
    # dispatching, so the dispatching start is read by its phase, not by its index
    dispatching = [i for i, f in enumerate(frames) if f.get("type") == "start" and (f.get("data") or {}).get("phase") == "dispatching"]
    assert len(dispatching) == 1 and dispatching[0] > 1, seen[:8]
    assert all(t in ("start", "psop_update") for t in seen[2:dispatching[0]]), seen[:8]
    flows.assert_terminal(frames, "complete")
    # the generated PSOP ends with the merge_analysis SelfLoop on the Host Agent, whose
    # task_request is Host-local work: only the workers are compared, the Host request is the merge step
    assert flows.requested_workers(frames) == [CITY2], flows.task_requests(frames)
    assert [(d.get("step"), d.get("agent")) for d in flows.task_requests(frames)] == [(psops.STEP_CITY2, CITY2), (psops.STEP_MERGE, HOST)], \
        flows.task_requests(frames)
    assert center.workflow_ids() == before, "intent-driven execution must not generate a PSOP"
    flows.assert_record(flows.record_of(center, psop["id"]), "success", steps=[psops.STEP_CITY2, psops.STEP_MERGE])  # 5
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-cross-domain-complaint-003", priority="P1", execution="full", components=OC)
def test_unmatched_intent_returns_no_match_and_executes_nothing(center, run_id, mock_rules, evidence):
    """SIT-cross-domain-complaint-003: Intent with no matching workflow returns no match and executes nothing"""
    marker = _marker(run_id, "003", "Z")
    mock_rules(rules_mod.rules(retrieval={marker: []}))

    search = center.search(marker)                                          # 1
    assert search.status == 200 and search.data() == [], search.body[:200]
    retrieved = center.retrieve_by_intent(marker)                           # 2
    assert retrieved.status == 200 and retrieved.envelope().get("data") is None, retrieved.body[:200]
    assert "No matching workflow found" in str(retrieved.envelope().get("message"))
    before = center.execution_records()

    frames = center.execute_by_task(marker)                                 # 3
    evidence("003-frames", frames)
    seen = types(frames)
    assert seen[0] == "start" and frames[0]["data"].get("phase") == "searching"
    assert seen.count("error") == 1 and of_type(frames, "error")[0]["data"].get("code") == "PSOP_NOT_FOUND", seen
    assert not of_type(frames, "task_request")
    # the center records a no-match dispatch as a failed execution under a dispatch-<epoch> id
    after = center.execution_records()                                    # 4
    known = {r.get("execution_id") for r in before}
    added = [r for r in after if r.get("execution_id") not in known]
    assert len(added) == 1, added
    assert added[0].get("status") == "failed" and added[0].get("step_count") == 0, added[0]
    assert str(added[0].get("error", "")).startswith("PSOP_NOT_FOUND"), added[0]
    assert [r for r in after if r.get("execution_id") in known] == before, "existing records changed"
    mock_rules(rules_mod.rules())                                           # 5 (asserted empty by the fixture)


@sit_case("SIT-cross-domain-complaint-004", priority="P1", execution="full", components=OC)
def test_two_generated_psops_recalled_only_by_own_intent(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-cross-domain-complaint-004: two generated workflows are recalled only by their own Intent"""
    marker_a, marker_b = _marker(run_id, "004", "A"), _marker(run_id, "004", "B")
    templates = _templates(run_id, "004")
    mock_rules(rules_mod.rules(generation={marker_a: templates["A"], marker_b: templates["B"]},
                                retrieval={marker_a: [templates["A"]["name"]], marker_b: [templates["B"]["name"]]}))

    res_a = _generate(center, marker_a, None, evidence)                     # 1
    res_b = _generate(center, marker_b, None, evidence)
    psop_a = _assert_generated(res_a, marker_a, templates["A"]["name"], [psops.STEP_CITY2, psops.STEP_MERGE], {CITY2, HOST})
    psop_b = _assert_generated(res_b, marker_b, templates["B"]["name"], [psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE], {CITY1, CITY2, HOST})
    assert psop_a["id"] != psop_b["id"]
    psop_factory.ids += [psop_a["id"], psop_b["id"]]
    assert [r["workflow_id"] for r in center.search(marker_a).data()] == [psop_a["id"]]  # 2
    assert [r["workflow_id"] for r in center.search(marker_b).data()] == [psop_b["id"]]
    frames_a, frames_b = center.execute_psop(psop_a["id"]), center.execute_psop(psop_b["id"])  # 3
    evidence("004-frames-a", frames_a)
    evidence("004-frames-b", frames_b)
    flows.assert_terminal(frames_a, "complete")
    flows.assert_terminal(frames_b, "complete")
    # template A ends with the merge_analysis SelfLoop on the Host Agent, whose task_request is
    # Host-local work: only the workers are compared, as in case 002
    assert flows.requested_workers(frames_a) == [CITY2]
    assert flows.requested_workers(frames_b) == [CITY1, CITY2]
    assert flows.record_of(center, psop_a["id"])["status"] == "success"    # 4
    assert flows.record_of(center, psop_b["id"])["status"] == "success"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-cross-domain-complaint-005", priority="P1", execution="full", components=OC)
def test_invalid_skill_token_rejected_and_nothing_saved(center, run_id, mock_rules, mock_llm, evidence):
    """SIT-cross-domain-complaint-005: generation referencing a skill outside the catalog is rejected and nothing is saved"""
    marker = _marker(run_id, "005", "X")
    template = _templates(run_id, "005")["A"]
    # Catalog tokens are s1..s<N> over every (agent, skill) pair, and N grows with the registry
    # (158 on the lab stack), so a "high" number is not invalid; s0 is never issued.
    template["steps"][0]["subtasks"][0]["skill"] = "s0"
    mock_rules(rules_mod.rules(generation={marker: template}))
    before = center.workflow_ids()

    res = _generate(center, marker, None, evidence)                         # 1
    assert res.status == 422, f"expected 422, got {res.status} {res.body[:300]}"
    body = res.envelope()
    assert body.get("status") == "error" and body.get("data") is None, body
    assert "catalog" in str(body.get("message", "")).lower() or "skill" in str(body.get("message", "")).lower(), body
    assert center.workflow_ids() == before                                   # 2
    generation_requests = mock_llm.chat_requests(marker, "Generate a PSOP workflow")
    assert len(generation_requests) == 2, f"expected the generator's correction retry (2 requests), got {len(generation_requests)}"  # 3
    mock_rules(rules_mod.rules())                                           # 4


@sit_case("SIT-cross-domain-complaint-006", priority="P1", execution="full", components=OC)
def test_direct_intent_invocation_lets_host_agent_recall_workflow(center, run_id, host_card, psop_factory, mock_rules, mock_llm, sit_env, evidence):
    """SIT-cross-domain-complaint-006: direct invocation with an Intent only makes the Host Agent recall and execute the workflow"""
    marker = _marker(run_id, "006", "A")
    template = _templates(run_id, "006")["A"]
    mock_rules(rules_mod.rules(generation={marker: template}, retrieval={marker: [template["name"]]}))
    psop = _assert_generated(_generate(center, marker, None, evidence), marker, template["name"],
                             [psops.STEP_CITY2, psops.STEP_MERGE], {CITY2, HOST})
    psop_factory.ids.append(psop["id"])
    mock_llm.clear_requests()

    result = flows.invoke_host(host_card, verify_tls=sit_env.agents_verify_tls, text=marker)  # 1
    events = result.sdk_events()
    evidence("006-sdk-events", events)
    assert result.final_state() == "TASK_STATE_COMPLETED", result.states()
    flows.assert_sdk_terminal(events, "complete")
    # the merge_analysis SelfLoop is Host-local work: only the worker request is compared
    assert flows.requested_workers(events) == [CITY2]
    searches = mock_llm.chat_requests(marker, "select the top")            # 2
    assert len(searches) == 1, f"expected exactly one Host-Agent search for the marker, got {len(searches)}"
    assert center.records_for_psop(psop["id"]) == []                       # 3
    psop_factory.delete_all()
    psop_factory.assert_deleted()
    mock_llm.clear_rules()
    mock_llm.clear_requests()
    mock_llm.assert_rules_empty()


@sit_case("SIT-cross-domain-complaint-007", priority="P2", execution="full", components=OC)
def test_concurrent_novel_intents_execute_isolated_workflows(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-cross-domain-complaint-007: two concurrent novel Intents execute isolated workflows"""
    marker_a, marker_b = _marker(run_id, "007", "A"), _marker(run_id, "007", "B")
    templates = _templates(run_id, "007")
    mock_rules(rules_mod.rules(generation={marker_a: templates["A"], marker_b: templates["B"]},
                                retrieval={marker_a: [templates["A"]["name"]], marker_b: [templates["B"]["name"]]}))
    psop_a = _assert_generated(_generate(center, marker_a, None, evidence), marker_a, templates["A"]["name"],
                               [psops.STEP_CITY2, psops.STEP_MERGE], {CITY2, HOST})
    psop_b = _assert_generated(_generate(center, marker_b, None, evidence), marker_b, templates["B"]["name"],
                               [psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE], {CITY1, CITY2, HOST})
    psop_factory.ids += [psop_a["id"], psop_b["id"]]

    results: dict[str, list[dict]] = {}
    def run(key: str, marker: str) -> None:
        results[key] = center.execute_by_task(marker)
    threads = [threading.Thread(target=run, args=("A", marker_a)), threading.Thread(target=run, args=("B", marker_b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(900)
    frames_a, frames_b = results["A"], results["B"]                         # 1
    evidence("007-frames-a", frames_a)
    evidence("007-frames-b", frames_b)
    flows.assert_terminal(frames_a, "complete")
    flows.assert_terminal(frames_b, "complete")
    # template A ends with the merge_analysis SelfLoop on the Host Agent, whose task_request is
    # Host-local work: only the workers are compared, as in case 002
    assert flows.requested_workers(frames_a) == [CITY2]
    assert flows.requested_workers(frames_b) == [CITY1, CITY2]
    ids_a = {f["data"].get("execution_id") for f in frames_a if f["data"].get("execution_id")}
    ids_b = {f["data"].get("execution_id") for f in frames_b if f["data"].get("execution_id")}
    assert ids_a and ids_b and not (ids_a & ids_b), (ids_a, ids_b)
    assert flows.record_of(center, psop_a["id"])["status"] == "success"    # 2
    record_b = flows.record_of(center, psop_b["id"])
    assert record_b["status"] == "success" and len(record_b.get("execution_history") or []) == 3
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-cross-domain-complaint-008", priority="P2", execution="slow", components=OC, real=True)
def test_real_llm_generated_psop_validates_and_executes(center, run_id, psop_factory, evidence):
    """SIT-cross-domain-complaint-008: real LLM: generated PSOP validates and executes (structure only)"""
    # a real model answered this generation in about 110 s on the lab stack (two planning calls),
    # longer than the client's default read timeout
    res = center.generate_intent("A customer reports that the dedicated line between two cities is degraded; "
                                 "diagnose it with the SPN domain agents and summarize the result.",
                                 f"sit-{run_id}-008-real", timeout=420)
    evidence("008-generate", res.body)
    if res.status != 201:
        pytest.fail(f"generation failed: HTTP {res.status} {res.body[:300]}")
    psop = res.data()
    psop_factory.ids.append(psop["id"])
    agents = {c["name"] for c in center.agent_cards().data()}               # 1
    assert psops.agents_of(psop) <= agents, (psops.agents_of(psop), agents)
    assert psop["steps"] and all(s["subtasks"] for s in psop["steps"])
    assert center.external_psop(psop["id"]).status == 200
    frames = center.execute_psop(psop["id"])                                # 2
    evidence("008-frames", frames)
    seen = types(frames)
    if seen[-1] == "close" or "complete" in seen:
        flows.assert_terminal(frames, "complete")
        assert flows.record_of(center, psop["id"])["status"] == "success"   # 3
    else:
        flows.assert_terminal(frames, "error")
        errors = of_type(frames, "error")
        # the center relays the SDK's step-level error and then adds its own execution-outcome error
        # frame ("Host Agent task failed") for a failed run; the failed step is read from the former
        step_errors = [e["data"] for e in errors if e["data"].get("step")]
        assert len(step_errors) == 1 and step_errors[0].get("error_code") == "workflow.step_failed", errors
    psop_factory.delete_all()                                               # 4
    psop_factory.assert_deleted()

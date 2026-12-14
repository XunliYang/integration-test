"""SIT S1: SPN dedicated-line complaint, single city - orchestration-driven execution and direct invocation.

Source case table: docs/plans/26-winter/testcases-system-integration.csv
Covered case IDs: SIT-spn-line-diagnosis-001 .. SIT-spn-line-diagnosis-009
Specification: docs/plans/26-winter/sit-specs/spn-line-diagnosis.md

The Host Agent and the SPN workers are the orchestration-center sample agents; every LLM call
they and the center make is answered by the Mock LLM. Assertions land on SSE frame types and
data fields, A2A task states and ``__sdk_event__`` payloads, execution records and registry
cards - never on generated wording (the one exception, 004, compares the Mock LLM's own fixed
string echoed through both entry points).
"""

from __future__ import annotations

import pytest

from utils import flows, psops
from utils import rules as rules_mod
from utils.a2a import A2AResult
from utils.marks import sit_case
from utils.sse import assert_order, first_of_type, of_type, types

pytestmark = [getattr(pytest.mark, "system-integration"), getattr(pytest.mark, "online"), getattr(pytest.mark, "26-winter")]

OC = "orchestration-center;registry-center;workflow-exec-engine;a2a-t-sdk"
CITY1 = psops.CITY1
CITY2 = psops.CITY2
CITY1_PORT = psops.CITY1_PORT


# ---- helpers ----------------------------------------------------------------------


def _execute(center, psop_id, evidence, label):
    frames = center.execute_psop(psop_id)
    evidence(f"{label}-frames", frames)
    return frames


def _invoke_host(host_card, sit_env, psop_id, evidence, label, text="SPN dedicated-line complaint diagnosis") -> A2AResult:
    result = flows.invoke_host(host_card, verify_tls=sit_env.agents_verify_tls,
                               metadata={"__orch_psop_id__": psop_id}, text=text)
    events = result.sdk_events()
    evidence(f"{label}-sdk-events", events)
    return result


def _assert_accepted_negotiation(frames, agent, exchange=1):
    negotiation = flows.negotiation_frames(frames, agent)
    assert [f["type"] for f in negotiation] == ["negotiation_request", "negotiation_resolved"], \
        [f["type"] for f in negotiation]
    request = negotiation[0]["data"]
    assert request.get("exchange") == exchange, request
    assert "PROPOSE" in flows.dump(request), request
    assert "Negotiation-T/information-negotiation/propose/v1" in flows.dump(request), request
    reply = flows.dump(negotiation[1]["data"].get("reply"))
    assert "ACCEPT" in reply, negotiation[1]["data"]
    assert CITY1_PORT in reply, "the ACCEPT must carry the City1 port from the Host Agent's complaint data"


# ---- S1 ---------------------------------------------------------------------------


@sit_case("SIT-spn-line-diagnosis-001", priority="P0", execution="smoke", components=OC)
def test_execute_single_city_diagnosis_completes_without_negotiation(center, run_id, psop_factory, evidence):
    """SIT-spn-line-diagnosis-001: orchestration-driven single-city diagnosis completes without negotiation"""
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY2, run_id, "001"))

    # 1. execute and read the stream
    frames = _execute(center, psop_id, evidence, "001")
    # 2. frame order
    flows.assert_center_prefix(frames)
    flows.assert_terminal(frames, "complete")
    # 3. task_request / agent_response
    assert flows.requested_agents(frames) == [CITY2], flows.requested_agents(frames)
    responses = flows.agent_responses(frames)
    assert len(responses) == 1, responses
    artifacts = flows.artifact_payloads(responses[0])
    assert len(artifacts) == 1 and artifacts[0].get("parts"), responses[0]
    # 4./5. execution record
    detail = flows.record_of(center, psop_id)
    evidence("001-record", detail)
    flows.assert_record(detail, "success", steps=[psops.STEP_CITY2])
    assert "complete" in types(detail.get("events") or []), "record events must hold the complete frame"
    # 6. cleanup
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-002", priority="P0", execution="smoke", components=OC)
def test_execute_missing_slot_diagnosis_completes_after_accepted_negotiation(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-spn-line-diagnosis-002: orchestration-driven diagnosis completes after one accepted negotiation"""
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY1, run_id, "002"))

    frames = _execute(center, psop_id, evidence, "002")                      # 1
    flows.assert_terminal(frames, "complete")
    _assert_accepted_negotiation(frames, CITY1, exchange=1)                  # 2
    responses = flows.task_responses(frames, psops.STEP_CITY1)               # 3
    assert len(responses) == 1 and responses[0].get("status") == "success", responses
    flows.assert_record(flows.record_of(center, psop_id), "success", steps=[psops.STEP_CITY1])  # 4
    psop_factory.delete_all()                                                # 5
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-003", priority="P0", execution="smoke", components=OC)
def test_invoke_host_agent_directly_completes_without_center_record(center, run_id, registry, host_card, psop_factory, sit_env, evidence):
    """SIT-spn-line-diagnosis-003: direct invocation of the Host Agent completes without a center execution record"""
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY2, run_id, "003"))
    assert center.records_for_psop(psop_id) == []

    result = _invoke_host(host_card, sit_env, psop_id, evidence, "003")      # 1
    assert result.final_state() == "TASK_STATE_COMPLETED", result.states()
    events = result.sdk_events()                                             # 2
    flows.assert_sdk_terminal(events, "complete")
    assert_order(events, "start", "step_start", "task_request", "agent_request", "agent_response", "step_complete", "complete")
    assert first_of_type(events, "start")["data"].get("execution_id"), "SDK start event carries no execution_id"
    assert [d.get("agent") for d in flows.task_requests(events)] == [CITY2]
    assert center.records_for_psop(psop_id) == []                            # 3
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-004", priority="P1", execution="full", components=OC)
def test_invoke_directly_and_via_center_reach_same_worker_and_outcome(center, run_id, host_card, psop_factory, mock_rules, sit_env, evidence):
    """SIT-spn-line-diagnosis-004: direct invocation and orchestration-driven execution reach the same worker and outcome"""
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY1, run_id, "004"))

    frames = _execute(center, psop_id, evidence, "004-center")              # 1
    flows.assert_terminal(frames, "complete")
    result = _invoke_host(host_card, sit_env, psop_id, evidence, "004-direct")  # 2
    direct = result.sdk_events()
    flows.assert_sdk_terminal(direct, "complete")
    # 3. compare
    assert flows.requested_agents(frames) == flows.requested_agents(direct) == [CITY1]
    _assert_accepted_negotiation(frames, CITY1)
    _assert_accepted_negotiation(direct, CITY1)
    center_artifacts = flows.artifact_payloads(flows.agent_responses(frames)[0])
    direct_artifacts = flows.artifact_payloads(flows.agent_responses(direct)[0])
    assert len(center_artifacts) == len(direct_artifacts) == 1
    assert flows.task_t_metadata(center_artifacts[0]) == flows.task_t_metadata(direct_artifacts[0])
    assert flows.task_t_metadata(center_artifacts[0]), "the diagnosis artifact carries no Task-T metadata"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-005", priority="P1", execution="full", components=OC)
def test_declared_other_host_rejected_by_both_entry_points(center, run_id, host_card, psop_factory, sit_env, evidence):
    """SIT-spn-line-diagnosis-005: PSOP declared for another host is rejected by both entry points"""
    psop = psops.declared_host(psops.single_city(psops.STEP_CITY2, run_id, "005"), psops.DECLARED_OTHER_HOST)
    psop_id = psop_factory.create(psop)

    frames = _execute(center, psop_id, evidence, "005-center")              # 1
    # the center resolves the declared host before it dispatches: the resolution error ends the
    # stream right after the PSOP snapshot, and no dispatching start announces a dispatch
    assert types(frames) == ["start", "psop_update", "error"], types(frames)
    assert frames[0]["data"].get("phase") == "loading", frames[0]
    errors = of_type(frames, "error")
    assert len(errors) == 1 and errors[0]["data"].get("code") == "HOST_AGENT_NOT_FOUND", errors
    assert not of_type(frames, "task_request"), "no SDK event may follow the dispatch error"
    assert types(frames)[-1] == "error"

    result = _invoke_host(host_card, sit_env, psop_id, evidence, "005-direct")  # 2
    assert result.final_state() == "TASK_STATE_FAILED", result.states()
    events = result.sdk_events()
    error = flows.error_event(events)
    assert psops.DECLARED_OTHER_HOST in flows.dump(error) and psops.HOST_AGENT in flows.dump(error), error
    assert not of_type(events, "task_request")

    detail = flows.record_of(center, psop_id)                               # 3
    assert detail.get("status") == "failed", detail
    assert "HOST_AGENT_NOT_FOUND" in str(detail.get("error")), detail.get("error")
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-006", priority="P1", execution="full", components=OC)
def test_unreachable_worker_fails_execution_with_transport_error(center, run_id, registry, city2_card, card_factory, psop_factory, evidence):
    """SIT-spn-line-diagnosis-006: registered but unreachable worker fails the execution with a transport error"""
    card_factory.register(flows.renamed_card(city2_card, "SPN Domain Agent City9", psops.UNREACHABLE_URL))
    psop = psops.replace_worker(psops.single_city(psops.STEP_CITY2, run_id, "006"),
                                psops.STEP_CITY2, "SPN Domain Agent City9", psops.CITY2_SKILL)
    psop_id = psop_factory.create(psop)

    frames = _execute(center, psop_id, evidence, "006")                     # 1
    flows.assert_terminal(frames, "error")
    responses = flows.task_responses(frames, psops.STEP_CITY2)              # 2
    assert len(responses) == 1 and responses[0].get("status") == "failed", responses
    flows.assert_transport_error(responses[0])
    assert responses[0].get("agent") == "SPN Domain Agent City9"
    detail = flows.record_of(center, psop_id)
    assert detail.get("status") == "failed", detail
    psop_factory.delete_all()                                                # 3
    card_factory.delete_all()
    psop_factory.assert_deleted()
    card_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-007", priority="P1", execution="full", components=OC)
def test_unregistered_worker_fails_before_request(center, run_id, registry, psop_factory, evidence):
    """SIT-spn-line-diagnosis-007: worker not registered in the registry fails before any request is sent"""
    assert all(c.get("name") != "SPN Domain Agent City8" for c in registry.cards()), "precondition: City8 must not be registered"
    psop = psops.replace_worker(psops.single_city(psops.STEP_CITY2, run_id, "007"),
                                psops.STEP_CITY2, "SPN Domain Agent City8", psops.CITY2_SKILL)
    psop_id = psop_factory.create(psop)

    frames = _execute(center, psop_id, evidence, "007")
    flows.assert_terminal(frames, "error")
    responses = flows.task_responses(frames, psops.STEP_CITY2)
    assert len(responses) == 1 and responses[0].get("status") == "failed", responses
    # the agent-level cause rides on the failing task_response; the error frames carry step-level text
    assert "Agent not found" in str(responses[0].get("error")), responses[0].get("error")
    assert not flows.artifact_payloads(responses[0]), "no agent response may be recorded"
    assert not of_type(frames, "agent_request"), "no request may be sent to the unregistered worker"
    assert flows.record_of(center, psop_id).get("status") == "failed"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-diagnosis-008", priority="P1", execution="full", components=OC)
def test_dispatch_raw_intent_lets_host_agent_recall_workflow(center, mock_llm, psop_factory, mock_rules, run_id, evidence):
    """SIT-spn-line-diagnosis-008: raw-intent dispatch lets the Host Agent recall the workflow itself"""
    psop = psops.single_city(psops.STEP_CITY2, run_id, "008")
    marker = f"sit-{run_id}-008-recall-marker"
    mock_rules(rules_mod.rules(retrieval={marker: [psop["name"]]}))
    psop_id = psop_factory.create(psop)

    frames = center.dispatch(marker, psops.HOST_AGENT)                      # 1
    evidence("008-frames", frames)
    assert types(frames)[0] == "start" and frames[0]["data"].get("phase") == "dispatching", frames[0]
    assert "psop_update" not in types(frames), "raw dispatch carries no PSOP snapshot"
    flows.assert_terminal(frames, "complete")
    assert flows.requested_agents(frames) == [CITY2]

    searches = mock_llm.chat_requests(marker, "select the top")            # 2
    assert len(searches) == 1, f"expected one Host-Agent retrieval for the marker, got {len(searches)}"
    # the center records a raw-intent dispatch under dispatch-<epoch> with the Intent as its name,
    # not under the id of the PSOP the Host Agent recalled
    flows.assert_record(center.record_detail(center.wait_record_named(marker)), "success", steps=[psops.STEP_CITY2])  # 3

    psop_factory.delete_all()                                               # 4
    psop_factory.assert_deleted()
    mock_llm.clear_rules()
    mock_llm.clear_requests()
    mock_llm.assert_rules_empty()


@sit_case("SIT-spn-line-diagnosis-009", priority="P2", execution="slow", components=OC, real=True)
def test_real_llm_single_city_diagnosis_completes(center, run_id, psop_factory, evidence):
    """SIT-spn-line-diagnosis-009: real LLM: orchestration-driven single-city diagnosis completes (structure only)"""
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY2, run_id, "009"))

    frames = _execute(center, psop_id, evidence, "009")
    flows.assert_terminal(frames, "complete")
    responses = flows.agent_responses(frames)
    assert len(responses) == 1 and responses[0].get("agent") == CITY2
    artifacts = flows.artifact_payloads(responses[0])
    assert artifacts and flows.task_t_metadata(artifacts[0]).strip(), "diagnosis artifact must carry non-empty Task-T metadata"
    assert flows.record_of(center, psop_id).get("status") == "success"
    psop_factory.delete_all()
    psop_factory.assert_deleted()

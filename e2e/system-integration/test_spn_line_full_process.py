"""SIT S2: SPN dedicated-line complaint, cross-city full process - parallel diagnosis, aggregation,
negotiation outcomes and the Authorization-T / Notification-T lifecycle of the sample agents.

Source case table: docs/plans/26-winter/testcases-system-integration.csv
Covered case IDs: SIT-spn-line-full-process-001 .. SIT-spn-line-full-process-009
Specification: docs/plans/26-winter/sit-specs/spn-line-full-process.md
"""

from __future__ import annotations

import pytest

from utils import flows, psops
from utils import rules as rules_mod
from utils.a2a import Subscription, send_message
from utils.a2at import request_for
from utils.marks import sit_case
from utils.sse import index_of, of_type

pytestmark = [getattr(pytest.mark, "system-integration"), getattr(pytest.mark, "online"), getattr(pytest.mark, "26-winter")]

OC = "orchestration-center;registry-center;workflow-exec-engine;a2a-t-sdk"
CITY1, CITY2 = psops.CITY1, psops.CITY2
CITY1_PORT = psops.CITY1_PORT
TEMPLATE_ID = "spn_cross_city_diagnosis"

# The sample lifecycle's own Authorization-T / Notification-T data (samples/spn_host_agent/content.py).
WHITELIST_POLICY = {"授权策略的操作类型": "新增授权策略",
                    "动网操作的授权策略列表": "1. 业务场景是业务投诉诊断，处置类型是业务抢通，操作名称是光模块更换，有效期是2026-06-01~2030-06-18"}
AUTH_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"授权策略的操作类型": {"type": "string"}, "动网操作的授权策略列表": {"type": "string"}},
               "required": ["授权策略的操作类型"]}
# An English-rendered policy whose operation is outside the worker's whitelist (no 业务抢通 / 光模块 / 授权 token).
ROUTING_POLICY = {"authorization_policy_operation_type": "Add authorization policy",
                  "network_operation_authorization_policy_list": "1. Business scenario: capacity expansion; handling type: parameter tuning; operation name: routing adjustment; validity: 2026-06-01~2030-06-18"}
SUBSCRIPTION = {"订阅条件": "子网名称：SPN承载子网",
                "上报通知数据格式": "业务抢通事件数据包含：执行状态、投诉诊断任务流水号、OSS侧事件流水号、接入端口名称、自动抢通授权状态、方案名称、方案详情、执行结束时间、执行结果，以及执行失败时必填的失败原因。"}
NOTIFICATION_SCHEMA = {"type": "object", "additionalProperties": False,
                       "properties": {"订阅条件": {"type": "string"}, "上报通知数据格式": {"type": "string"}},
                       "required": ["上报通知数据格式"]}
RECOVERY_FIELDS = {
    "业务抢通方案执行状态", "投诉诊断任务流水号", "OSS侧事件流水号", "接入端口名称", "是否已授权OMC自动抢通",
    "业务抢通方案名称", "业务抢通方案详情", "业务抢通方案执行结束时间", "业务抢通方案执行结果", "业务抢通方案执行失败原因",
}
NOTIFICATION_TEMPLATE_URI = "Notification-T/network-layer/service-recovery/v1"


# ---- helpers ----------------------------------------------------------------------


def _execute(center, psop_id, evidence, label):
    frames = center.execute_psop(psop_id)
    evidence(f"{label}-frames", frames)
    return frames


def _assert_parallel_diagnosis(frames):
    starts = [index_of(frames, "step_start", key="step", value=psops.STEP_CITY1),
              index_of(frames, "step_start", key="step", value=psops.STEP_CITY2)]
    completes = [index_of(frames, "step_complete", key="step", value=psops.STEP_CITY1),
                 index_of(frames, "step_complete", key="step", value=psops.STEP_CITY2)]
    merge = [i for i, f in enumerate(frames) if f.get("type") == "task_request" and f["data"].get("step") == psops.STEP_MERGE]
    assert max(starts) < min(completes), f"diagnosis steps did not run in parallel: starts={starts} completes={completes}"
    if merge:
        assert min(completes) < merge[0], "aggregation must be requested only after both diagnosis steps completed"


def _negotiation_reply(frames, agent):
    negotiation = flows.negotiation_frames(frames, agent)
    assert negotiation, f"no negotiation frames for {agent}"
    kinds = [f["type"] for f in negotiation]
    resolved = [f for f in negotiation if f["type"] == "negotiation_resolved"]
    failed = [f for f in negotiation if f["type"] == "negotiation_failed"]
    return kinds, (flows.dump(resolved[-1]["data"].get("reply")) if resolved else ""), (flows.dump(failed[-1]["data"]) if failed else "")


def _open_subscription(card, a2at, sit_env) -> Subscription:
    content = a2at.notification_prompt(SUBSCRIPTION, NOTIFICATION_SCHEMA)
    request = request_for(content, text="订阅业务抢通结果通知")
    return Subscription(card, request, verify_tls=sit_env.agents_verify_tls)


def _send_policy(card, builder, data, schema, sit_env):
    content = builder.auth_prompt(data, schema)
    result = send_message(card, request_for(content, text="下发授权放行策略"), verify_tls=sit_env.agents_verify_tls)
    return result.final_state()


# ---- S2 ---------------------------------------------------------------------------


@sit_case("SIT-spn-line-full-process-001", priority="P0", execution="smoke", components=OC)
def test_execute_two_city_diagnosis_aggregates_into_one_result(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-spn-line-full-process-001: parallel two-city diagnosis with accepted negotiation aggregates into one result"""
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.two_city(run_id, "001"))

    frames = _execute(center, psop_id, evidence, "001")                      # 1
    flows.assert_terminal(frames, "complete")
    _assert_parallel_diagnosis(frames)                                      # 2
    negotiation = flows.negotiation_frames(frames, CITY1)                   # 3
    assert [f["type"] for f in negotiation] == ["negotiation_request", "negotiation_resolved"], negotiation
    assert negotiation[0]["data"].get("exchange") == 1
    assert "ACCEPT" in flows.dump(negotiation[1]["data"].get("reply"))
    assert flows.negotiation_frames(frames, CITY2) == []
    statuses = {r["step"]: r["status"] for r in flows.task_responses(frames)}
    assert statuses == {psops.STEP_CITY1: "success", psops.STEP_CITY2: "success", psops.STEP_MERGE: "success"}, statuses
    # the center's task_request frames carry step, subtask_index, agent and status but no skill;
    # the skill of the merge step is read from the PSOP the center saved
    merge_requests = [f["data"] for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    assert len(merge_requests) == 1 and merge_requests[0].get("agent") == psops.HOST_AGENT, merge_requests    # 4
    stored = center.external_psop(psop_id)
    assert stored.status == 200 and psops.skills_of(stored.data(), psops.STEP_MERGE) == [psops.HOST_SKILL], stored.body[:300]
    outputs = flows.complete_outputs(frames)
    assert set(outputs) >= {psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE}, list(outputs)
    flows.assert_record(flows.record_of(center, psop_id), "success",
                        steps=[psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE])  # 5
    psop_factory.delete_all()                                                # 6
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-full-process-002", priority="P1", execution="full", components=OC)
def test_rejected_negotiation_fails_city1_without_affecting_city2(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-spn-line-full-process-002: rejected negotiation fails the City1 task and the execution without affecting City2"""
    mock_rules(rules_mod.load_rules("negotiation_reject"))
    psop_id = psop_factory.create(psops.two_city(run_id, "002"))

    frames = _execute(center, psop_id, evidence, "002")
    kinds, reply, failed = _negotiation_reply(frames, CITY1)
    assert "REJECT" in reply or "reject" in failed.lower() or "REJECT" in failed, (kinds, reply, failed)
    statuses = {r["step"]: r["status"] for r in flows.task_responses(frames)}
    assert statuses.get(psops.STEP_CITY1) == "failed", statuses
    assert statuses.get(psops.STEP_CITY2) == "success", statuses
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id).get("status") == "failed"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-full-process-003", priority="P1", execution="full", components=OC)
def test_aborted_negotiation_fails_city1_task(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-spn-line-full-process-003: aborted negotiation fails the City1 task with negotiation.aborted"""
    mock_rules(rules_mod.load_rules("negotiation_abort"))
    psop_id = psop_factory.create(psops.two_city(run_id, "003"))

    frames = _execute(center, psop_id, evidence, "003")
    kinds, reply, failed = _negotiation_reply(frames, CITY1)
    assert "ABORT" in reply or "abort" in failed.lower(), (kinds, reply, failed)
    city1 = flows.task_responses(frames, psops.STEP_CITY1)
    assert len(city1) == 1 and city1[0].get("status") == "failed", city1
    assert city1[0].get("error_code") == "negotiation.aborted", city1[0]
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id).get("status") == "failed"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-full-process-004", priority="P1", execution="full", components=OC)
def test_unresolved_accept_fails_city1_task_on_worker(center, run_id, psop_factory, mock_rules, evidence):
    """SIT-spn-line-full-process-004: ACCEPT that leaves the requested field unresolved fails on the worker"""
    mock_rules(rules_mod.load_rules("negotiation_unresolved_accept"))
    psop_id = psop_factory.create(psops.two_city(run_id, "004"))

    frames = _execute(center, psop_id, evidence, "004")
    kinds, reply, _ = _negotiation_reply(frames, CITY1)
    assert "ACCEPT" in reply, (kinds, reply)
    statuses = {r["step"]: r["status"] for r in flows.task_responses(frames)}
    assert statuses.get(psops.STEP_CITY1) == "failed", statuses
    assert not flows.artifact_payloads(flows.task_responses(frames, psops.STEP_CITY1)[0]), "no diagnosis artifact"
    assert statuses.get(psops.STEP_CITY2) == "success", statuses
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id).get("status") == "failed"
    psop_factory.delete_all()
    psop_factory.assert_deleted()


@pytest.mark.xfail(reason="COMPONENT_BUG: a failed parallel step hides the sibling step result", strict=True)
@sit_case("SIT-spn-line-full-process-005", priority="P1", execution="full", components=OC)
def test_unreachable_worker_fails_execution_and_prevents_aggregation(center, run_id, registry, city2_card, card_factory, psop_factory, mock_rules, evidence):
    """SIT-spn-line-full-process-005: one unreachable worker fails the execution and prevents aggregation"""
    mock_rules(rules_mod.rules())
    card_factory.register(flows.renamed_card(city2_card, "SPN Domain Agent City9", psops.UNREACHABLE_URL))
    psop_id = psop_factory.create(psops.two_city(run_id, "005", city2_agent="SPN Domain Agent City9"))

    frames = _execute(center, psop_id, evidence, "005")
    statuses = {r["step"]: r["status"] for r in flows.task_responses(frames)}
    assert statuses.get(psops.STEP_CITY1) == "success", statuses
    assert "ACCEPT" in _negotiation_reply(frames, CITY1)[1]
    city9 = flows.task_responses(frames, psops.STEP_CITY2)
    assert len(city9) == 1 and city9[0].get("status") == "failed" and city9[0].get("agent") == "SPN Domain Agent City9", city9
    flows.assert_transport_error(city9[0])
    assert not [f for f in of_type(frames, "task_request") if f["data"].get("step") == psops.STEP_MERGE]
    flows.assert_terminal(frames, "error")
    assert flows.record_of(center, psop_id).get("status") == "failed"
    psop_factory.delete_all()
    card_factory.delete_all()
    psop_factory.assert_deleted()
    card_factory.assert_deleted()


@sit_case("SIT-spn-line-full-process-006", priority="P0", execution="smoke", components=OC)
def test_authorized_diagnosis_pushes_successful_recovery_result(center, run_id, psop_factory, mock_rules, city1_card, a2at, sit_env, evidence):
    """SIT-spn-line-full-process-006: authorized City1 diagnosis pushes a successful recovery result to Notification-T subscribers"""
    mock_rules(rules_mod.rules())
    psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY1, run_id, "006"))

    with _open_subscription(city1_card, a2at, sit_env) as subscription:
        assert subscription.wait_artifact("notification-subscription", timeout=60).get("name") == "notification-subscription"
        frames = _execute(center, psop_id, evidence, "006")                  # 1
        flows.assert_terminal(frames, "complete")
        pushed = subscription.wait_artifact("recovery-result", timeout=120)   # 2
        evidence("006-recovery-result", pushed)
        data = flows.A2AResult.artifact_data(pushed) or {}                   # 3
        assert set(data) == RECOVERY_FIELDS, set(data)
        assert data["是否已授权OMC自动抢通"] == "是" and data["业务抢通方案执行结果"] == "成功", data
        assert data["接入端口名称"] == CITY1_PORT, data
        # the worker reports the A2A task id of its Task-T request (the ``task_id`` of its
        # agent_status_update frames), not the workflow-level ``logical_task_id``
        worker_task_ids = {f["data"].get("task_id") for f in of_type(frames, "agent_status_update")
                           if f["data"].get("agent") == CITY1}
        assert len(worker_task_ids) == 1, worker_task_ids
        assert str(data["投诉诊断任务流水号"]) == str(next(iter(worker_task_ids))), (data["投诉诊断任务流水号"], worker_task_ids)
        assert pushed.get("metadata", {}).get("templateUri") == NOTIFICATION_TEMPLATE_URI, pushed.get("metadata")
        flows.assert_record(flows.record_of(center, psop_id), "success", steps=[psops.STEP_CITY1])  # 4
    psop_factory.delete_all()                                                # 5
    psop_factory.assert_deleted()


@sit_case("SIT-spn-line-full-process-007", priority="P1", execution="full", components=OC)
def test_non_whitelisted_policy_yields_unauthorized_recovery_result(center, run_id, psop_factory, mock_rules, city1_card, a2at, sit_env, evidence):
    """SIT-spn-line-full-process-007: policy outside the authorization whitelist yields a failed, unauthorized recovery result"""
    from utils.a2at import A2atContent

    mock_rules(rules_mod.rules())
    english = A2atContent(sit_env.mock_llm_url, language="en-US")
    try:
        assert _send_policy(city1_card, english, ROUTING_POLICY, _EN_AUTH_SCHEMA, sit_env) == "TASK_STATE_COMPLETED"
        psop_id = psop_factory.create(psops.single_city(psops.STEP_CITY1, run_id, "007"))
        with _open_subscription(city1_card, a2at, sit_env) as subscription:
            subscription.wait_artifact("notification-subscription", timeout=60)
            frames = _execute(center, psop_id, evidence, "007")
            flows.assert_terminal(frames, "complete")
            pushed = subscription.wait_artifact("recovery-result", timeout=120)
            data = flows.A2AResult.artifact_data(pushed) or {}
            assert set(data) == RECOVERY_FIELDS, set(data)
            assert data["是否已授权OMC自动抢通"] == "否" and data["业务抢通方案执行结果"] == "失败", data
            assert str(data["业务抢通方案执行失败原因"]).strip(), data
    finally:
        # cleanup: restore the whitelist policy and prove the worker accepts it again
        assert _send_policy(city1_card, a2at, WHITELIST_POLICY, AUTH_SCHEMA, sit_env) == "TASK_STATE_COMPLETED"
        from utils.a2at import cleanup_env
        cleanup_env(english)
    psop_factory.delete_all()
    psop_factory.assert_deleted()


_EN_AUTH_SCHEMA = {"type": "object", "additionalProperties": False,
                   "properties": {"authorization_policy_operation_type": {"type": "string"},
                                  "network_operation_authorization_policy_list": {"type": "string"}},
                   "required": ["authorization_policy_operation_type"]}


@sit_case("SIT-spn-line-full-process-008", priority="P2", execution="full", components=OC)
def test_bundled_template_imports_without_persisting(center, evidence):
    """SIT-spn-line-full-process-008: bundled template imports to the published three-step workflow without being persisted"""
    templates = center.templates()                                          # 1
    evidence("008-templates", templates)
    matches = [t for t in templates if t.get("id") == TEMPLATE_ID or t.get("name", "").startswith("SPN")]
    assert matches and matches[0].get("step_count") == 3, templates

    res = center.import_template(matches[0]["id"])                          # 2
    body = res.envelope()
    assert body.get("status") == "success" and "editing" in str(body.get("message", "")).lower(), body
    psop = body["data"]
    assert psop.get("steps") and [s["name"] for s in psop["steps"]] == [psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE]
    merge = psop["steps"][2]
    assert merge.get("type") == "SelfLoop" and merge["subtasks"][0]["agent"] == psops.HOST_AGENT
    assert set(merge.get("context_from") or []) == {psops.STEP_CITY1, psops.STEP_CITY2}
    assert all(not s.get("next") or s["next"][0].get("step") in ("end", "endNode") for s in psop["steps"] if s["name"] == psops.STEP_MERGE)
    assert center.get_workflow(psop["id"]).status == 404                   # 3


@sit_case("SIT-spn-line-full-process-009", priority="P2", execution="slow", components=OC, real=True)
def test_real_llm_parallel_diagnosis_aggregates(center, run_id, psop_factory, evidence):
    """SIT-spn-line-full-process-009: real LLM: parallel diagnosis and aggregation complete (structure only)"""
    psop_id = psop_factory.create(psops.two_city(run_id, "009"))

    frames = _execute(center, psop_id, evidence, "009")
    flows.assert_terminal(frames, "complete")
    _assert_parallel_diagnosis(frames)
    assert [f["type"] for f in flows.negotiation_frames(frames, CITY1)] == ["negotiation_request", "negotiation_resolved"]
    assert flows.negotiation_frames(frames, CITY2) == []
    merge = flows.task_responses(frames, psops.STEP_MERGE)
    assert len(merge) == 1 and merge[0].get("status") == "success"
    outputs = flows.complete_outputs(frames)
    assert flows.dump(outputs.get(psops.STEP_MERGE, "")).strip(), "SelfLoop output must not be empty"
    flows.assert_record(flows.record_of(center, psop_id), "success",
                        steps=[psops.STEP_CITY1, psops.STEP_CITY2, psops.STEP_MERGE])
    psop_factory.delete_all()
    psop_factory.assert_deleted()

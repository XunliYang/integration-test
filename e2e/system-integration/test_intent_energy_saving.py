"""SIT S5: intent-driven RAN energy saving - Task-T ``ran-energy-saving`` request, validation and
Negotiation-T with the mockagent RAN worker.

Source case table: docs/plans/26-winter/testcases-system-integration.csv
Covered case IDs: SIT-intent-energy-saving-001 .. SIT-intent-energy-saving-004
Specification: docs/plans/26-winter/sit-specs/intent-energy-saving.md

The worker is the mockagent instance ``energy-saving-stub`` run with its A2A-T SDK pointed at
the Mock LLM (README bring-up step 4), so the SDK's real validation decides whether the request
is complete or needs negotiation. The test is the Negotiation-T client: it answers a proposal by
re-sending the Task-T request on the same task with the carried ``negotiationContext``.
"""

from __future__ import annotations

import pytest

from utils import flows
from utils import rules as rules_mod
from utils.a2a import build_request, send_message
from utils.a2at import RAN_ENERGY_SAVING_URI, proposal_of, request_for
from utils.http import HttpError, request
from utils.marks import sit_case
from utils.registry import RegistryClient

pytestmark = [getattr(pytest.mark, "system-integration"), getattr(pytest.mark, "online"), getattr(pytest.mark, "26-winter")]

DEPS = "registry-center;a2a-t-sdk;mockagent"
WORKER = "mockagent_energy-saving-stub"
ORG = "OpenAN-Stub"
TASK_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Task-T/v1"
NEGOTIATION_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Negotiation-T/v1"
PROPOSE_TEMPLATE = "Negotiation-T/information-negotiation/propose/v1"
# section labels of the dataset's ran-energy-saving report (openan-demo mockagent datasets)
REPORT_SECTIONS = ("任务执行结果", "节能增益")
ROUND_LIMIT = 5

# zh-CN slot names of Task-T/network-layer/ran-energy-saving/v1 (packaged slot.json).
SLOTS = {"操作类型": "Create",
         "任务描述": "基于任务对象和任务上下文，执行节能任务，达成任务目标，并按照预期输出的格式返回节能结果。",
         "任务对象": "区域：松山湖管委会",
         "任务目标": "节能增益目标：15%",
         "任务上下文": "分时段保障速率目标：{00:00~07:00,2Mbps}，{07:00~17:30,10Mbps}，{17:30~23:00,20Mbps}",
         "预期输出": "输出节能任务意图报告。"}
REQUIRED = ["操作类型", "任务对象", "任务描述"]
SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {key: {"type": "string"} for key in SLOTS}, "required": REQUIRED}


# ---- helpers ----------------------------------------------------------------------


def _worker_card(registry, sit_env) -> dict:
    if not sit_env.mockagent_gateway_url:
        pytest.skip("MOCKAGENT_GATEWAY_URL is not set (S5 needs the mockagent RAN worker)")
    try:
        request("GET", sit_env.mockagent_gateway_url + "/health", timeout=15.0)
    except HttpError as exc:
        pytest.skip(f"mockagent gateway unavailable: {exc}")
    return registry.card(WORKER)


def _task_t_request(a2at, slots: dict, *, task_id: str | None = None, context_id: str | None = None,
                    negotiation_context: dict | None = None, text: str = "执行无线网络节能任务"):
    content = a2at.task_prompt(slots, SCHEMA, RAN_ENERGY_SAVING_URI)
    metadata = content.build_metadata_content()
    if negotiation_context is not None:
        metadata["negotiationContext"] = negotiation_context
    return build_request(text=text, task_id=task_id, context_id=context_id, metadata=metadata)


def _send(card, req, sit_env):
    return send_message(card, req, verify_tls=sit_env.agents_verify_tls)


def _task_ids(result) -> tuple[str, str]:
    update = next((e["data"] for e in result.events if e["kind"] in ("task", "status_update") and e["data"].get("taskId")), None)
    assert update is not None, f"no task id received; events={result.events[:3]}"
    return update["taskId"], update.get("contextId", "")


def _proposal(result) -> dict:
    """The PROPOSE status message of an ``INPUT_REQUIRED`` result."""
    messages = [m for m in result.status_messages() if m["state"] == "TASK_STATE_INPUT_REQUIRED"]
    assert len(messages) == 1, f"expected one INPUT_REQUIRED status message, got {len(messages)}"
    return messages[0]["message"]


def _assert_proposal(message: dict, round_no: int):
    context, prompt, template = proposal_of(message)
    assert template == PROPOSE_TEMPLATE, template
    assert context["performative"] == "PROPOSE" and context["round"] == round_no and context["maxRounds"] == ROUND_LIMIT, context
    assert "任务目标" in prompt, prompt


def _assert_energy_saving_artifact(result):
    """The worker's answer: the dataset's ``ran-energy-saving`` report delivered as a text part.

    mockagent selects its stub in the order LLM -> dataset match -> variant pool
    (openan-demo ``mockagent_engine/agent/executor.py`` ``_select_stub``). The Mock LLM refuses the
    simulator call, so the dataset entry answers: its text is the artifact's text part and is
    repeated under the Task-T extension metadata. The structured ``energyManagement.EnergySaving``
    values live in the agent's ``stubVariants`` and are used only when no dataset entry matches.
    """
    assert result.artifacts(), f"no artifact delivered; states={result.states()}"
    artifact = result.artifacts()[0]
    text = result.artifact_text(artifact)
    assert text.strip(), artifact
    assert all(section in text for section in REPORT_SECTIONS), text[:300]
    assert flows.task_t_metadata(artifact) == text, artifact.get("metadata")
    match = result.dataset_match()
    assert match and match.get("dataset") in ("seed", "expanded"), match


# ---- S5 ---------------------------------------------------------------------------


@sit_case("SIT-intent-energy-saving-001", priority="P0", execution="smoke", components=DEPS)
def test_complete_task_t_request_answered_with_saving_action(registry, a2at, sit_env, mock_rules, mock_llm, evidence):
    """SIT-intent-energy-saving-001: complete Task-T energy-saving request is validated and answered with the saving action"""
    mock_rules(rules_mod.rules())
    cards = registry.cards(name=WORKER, organization=ORG)                 # 1
    assert len(cards) == 1 and "stub-responder" in RegistryClient.card_skills(cards[0]), cards
    assert {TASK_T_URI, NEGOTIATION_T_URI} <= RegistryClient.card_extensions(cards[0]), RegistryClient.card_extensions(cards[0])
    card = _worker_card(registry, sit_env)

    request_ = _task_t_request(a2at, SLOTS)                                # 2
    metadata = request_.message.metadata
    rendered = str(metadata[TASK_T_URI])
    assert str(metadata["templateUri"]) == RAN_ENERGY_SAVING_URI
    assert all(value in rendered for value in SLOTS.values()), rendered[:400]

    result = _send(card, request_, sit_env)                                # 3
    evidence("001-events", result.events)
    assert result.final_state() == "TASK_STATE_COMPLETED", result.states()
    assert "TASK_STATE_INPUT_REQUIRED" not in result.states()
    assert result.states()[:2] == ["TASK_STATE_SUBMITTED", "TASK_STATE_WORKING"], result.states()
    _assert_energy_saving_artifact(result)                                 # 4
    mock_llm.clear_requests()                                              # 5
    mock_llm.assert_requests_empty()


@sit_case("SIT-intent-energy-saving-002", priority="P0", execution="smoke", components=DEPS)
def test_missing_target_slot_proposes_once_then_accept_completes(registry, a2at, sit_env, mock_rules, mock_llm, evidence):
    """SIT-intent-energy-saving-002: missing target slot raises one information-negotiation proposal; accepted value completes the request"""
    mock_rules(rules_mod.rules())
    card = _worker_card(registry, sit_env)
    blank = dict(SLOTS, **{"任务目标": ""})

    first = _send(card, _task_t_request(a2at, blank), sit_env)              # 1
    evidence("002-first", first.events)
    assert first.final_state() == "TASK_STATE_INPUT_REQUIRED", first.states()
    assert not first.artifacts(), "no artifact before the proposal"
    message = _proposal(first)                                             # 2
    _assert_proposal(message, round_no=1)
    context, _, _ = proposal_of(message)
    task_id, context_id = _task_ids(first)

    accept_context = {**context, "performative": "ACCEPT"}
    second = _send(card, _task_t_request(a2at, SLOTS, task_id=task_id, context_id=context_id,  # 3
                                         negotiation_context=accept_context, text="补充任务目标后重新下发"), sit_env)
    evidence("002-second", second.events)
    proposals = [m for m in second.status_messages() if m["state"] == "TASK_STATE_INPUT_REQUIRED"]
    assert not proposals, "the re-sent complete request must not raise a second proposal"
    assert second.final_state() == "TASK_STATE_COMPLETED", second.states()  # 4
    _assert_energy_saving_artifact(second)
    mock_llm.clear_requests()                                              # 5
    mock_llm.assert_requests_empty()


@sit_case("SIT-intent-energy-saving-003", priority="P1", execution="full", components=DEPS)
def test_rejected_proposal_cancels_without_answer(registry, a2at, sit_env, mock_rules, mock_llm, evidence):
    """SIT-intent-energy-saving-003: rejected proposal cancels the request without an answer"""
    mock_rules(rules_mod.rules())
    card = _worker_card(registry, sit_env)
    blank = dict(SLOTS, **{"任务目标": ""})

    first = _send(card, _task_t_request(a2at, blank), sit_env)              # 1
    assert first.final_state() == "TASK_STATE_INPUT_REQUIRED", first.states()
    context, _, _ = proposal_of(_proposal(first))
    task_id, context_id = _task_ids(first)
    reject = a2at.reject(context, {"任务目标": "cannot be supplied: no energy-saving target was agreed"})
    second = _send(card, request_for(reject, text="拒绝协商", task_id=task_id, context_id=context_id), sit_env)  # 2
    evidence("003-second", second.events)
    assert second.final_state() == "TASK_STATE_CANCELED", second.states()
    assert any("reject" in str(m["message"].get("parts", "")).lower() for m in second.status_messages()), second.status_messages()
    assert not second.artifacts(), "no artifact after a rejected proposal"
    mock_llm.clear_requests()                                              # 3
    mock_llm.assert_requests_empty()


@sit_case("SIT-intent-energy-saving-004", priority="P1", execution="full", components=DEPS)
def test_unanswered_proposals_stop_at_round_limit(registry, a2at, sit_env, mock_rules, mock_llm, evidence):
    """SIT-intent-energy-saving-004: unanswered proposals stop after the agreed round limit"""
    mock_rules(rules_mod.rules())
    card = _worker_card(registry, sit_env)
    blank = dict(SLOTS, **{"任务目标": ""})

    first = _send(card, _task_t_request(a2at, blank), sit_env)              # 1
    assert first.final_state() == "TASK_STATE_INPUT_REQUIRED", first.states()
    context, _, _ = proposal_of(_proposal(first))
    assert context["round"] == 1, context
    task_id, context_id = _task_ids(first)
    proposals = [context]
    result = first
    for _ in range(ROUND_LIMIT + 1):                                       # 2
        carried = {**context, "performative": "ACCEPT"}
        result = _send(card, _task_t_request(a2at, blank, task_id=task_id, context_id=context_id,
                                             negotiation_context=carried, text="未补充任务目标，原样重发"), sit_env)
        if result.final_state() != "TASK_STATE_INPUT_REQUIRED":
            break
        context, _, _ = proposal_of(_proposal(result))
        proposals.append(context)
    evidence("004-last-events", result.events)
    assert [c["round"] for c in proposals] == list(range(1, ROUND_LIMIT + 1)), proposals  # 3
    assert all(c["maxRounds"] == ROUND_LIMIT for c in proposals)
    assert result.final_state() == "TASK_STATE_FAILED", result.states()
    assert any("exhausted" in str(m["message"].get("parts", "")).lower() for m in result.status_messages()), result.status_messages()
    assert not result.artifacts()
    mock_llm.clear_requests()                                              # 4
    mock_llm.assert_requests_empty()

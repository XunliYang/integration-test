"""FIT-a2a-t-sdk-authorization-*: Authorization-T policy-management messages and the low-risk approval loop."""

import pytest

from a2at.config import EXTENSION_URIS, TEMPLATE_URI_KEY, load_json
from a2at.inspect import agent_events, failed, headings, methods, records, requests, states
from a2at.testing import BOTH_STACKS, case, ok

AUTHORIZATION = EXTENSION_URIS["Authorization-T"]
TASK = EXTENSION_URIS["Task-T"]
TEMPLATE = "Authorization-T/authorization-policy-management/v1"
HEADINGS = ["Authorization Policy Operation Type", "Authorization Policy Operation Description", "Network Operation Authorization Policy List",
            "Expected Output", "Terminology Explanation"]
POLICIES = ("policy-add", "policy-modify", "policy-delete", "policy-query")


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-authorization-001", "P0", "smoke")
def test_policy_management_messages_for_the_four_operations(stack):
    stack.start("validate-only")
    fixtures = {name: load_json(f"authz/{name}.json")["data"] for name in POLICIES}
    # 1. one envelope per operation
    ok(stack.client("generate", "--from-data", "authz/", "--template", TEMPLATE, "--out", "envelopes/"))
    assert sorted(path.stem for path in stack.path("envelopes").glob("*.json")) == sorted(POLICIES)
    for name, data in fixtures.items():
        envelope = stack.read_json(f"envelopes/{name}.json")
        assert list(envelope) == [AUTHORIZATION, TEMPLATE_URI_KEY]
        assert envelope[TEMPLATE_URI_KEY] == TEMPLATE
        prompt = envelope[AUTHORIZATION]
        assert headings(prompt) == HEADINGS
        assert prompt.splitlines()[1] == data["authorization_policy_operation_type"]
        assert f"## Network Operation Authorization Policy List\n{data['network_operation_authorization_policy_list'] or ''}\n" in prompt
    # 2-3. peer validation answers 200 / success and returns the fixture fields
    ok(stack.client("validate", "--agent", stack.card_url, "--envelopes", "envelopes/", "--out", "validated.json"))
    results = stack.read_json("validated.json")
    assert sorted(results) == sorted(POLICIES)
    for name, data in fixtures.items():
        assert results[name]["status"] == 200 and results[name]["body"]["success"] is True, f"{name}: {results[name]}"
        assert results[name]["body"]["data"]["authorization_policy_operation_type"] == data["authorization_policy_operation_type"]
        assert results[name]["body"]["data"]["network_operation_authorization_policy_list"] == data["network_operation_authorization_policy_list"]
    ok(stack.check("--json-equal", "authz/expected.json", "validated.json"))
    assert not failed(stack.agent_evidence())
    # 4. nothing is left
    assert stack.clean() == []


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-authorization-002", "P0", "smoke")
def test_low_risk_change_is_approved_automatically_and_the_requester_completes(stack):
    change = "RAN energy-saving task modify in Region A"
    stack.start("authorization-auto-approve")
    ok(stack.client("stream", "--flow", "authorization", "--request", "task/ran-energy-saving.modify.json", "--authz", "authz/request-low.json"))
    events = stack.events()
    asked, follow_up = requests(events)
    # 1. the request carries the task and the authorization prompts naming the low-risk change
    assert asked["headers"]["A2A-Extensions"].split(",") == sorted([TASK, AUTHORIZATION])
    assert TASK in asked["metadata"] and AUTHORIZATION in asked["metadata"]
    assert "risk level: low" in asked["metadata"][AUTHORIZATION] and change in asked["metadata"][AUTHORIZATION]
    agent = agent_events(events)
    assert agent[0]["kind"] == "message" and agent[0]["text"] == "authorization approved"
    decision = agent[0]["metadata"][AUTHORIZATION]
    assert agent[0]["metadata"][TEMPLATE_URI_KEY] == TEMPLATE
    assert "approved" in decision and change in decision and headings(decision) == HEADINGS
    assert follow_up["headers"]["A2A-Extensions"] == TASK and TASK in follow_up["metadata"]
    assert states(agent) == ["submitted", "working", "completed"]
    # 2. the agent validated both prompts, decided from the risk level and generated the decision
    log = stack.agent_evidence()
    assert not failed(log), failed(log)
    assert methods(log) == ["validate_task_prompt_and_data_filling", "validate_auth_prompt_and_data_filling", "authorization_decision",
                            "generate_auth_prompt_from_data_with_schema", "validate_task_prompt_and_data_filling"]
    validated = records(log, "validate_auth_prompt_and_data_filling")[0]
    assert "risk level: low" in validated["result"]["data"]["network_operation_authorization_policy_list"]
    decision_record = records(log, "authorization_decision")[0]
    assert decision_record["result"] == {"change": change, "risk": "low", "decision": "approve"}
    assert "input-required" not in states(agent)
    # 3. nothing is left
    assert stack.clean() == []

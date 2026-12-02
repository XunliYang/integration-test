"""FIT-a2a-t-sdk-negotiation-*: Negotiation-T conversations and envelopes between the reference client and the reference agent."""

import pytest

from a2at.config import EXTENSION_URIS, NEGOTIATION_CONTEXT_KEY, TEMPLATE_URI_KEY, load_json
from a2at.inspect import (agent_events, context_of, data_of, headings, is_subsequence, is_uuid, methods, records, requests,
                          states, template_of)
from a2at.testing import BOTH_STACKS, case, ok

NEGOTIATION = EXTENSION_URIS["Negotiation-T"]
TASK = EXTENSION_URIS["Task-T"]
INFORMATION_PROPOSE = "Negotiation-T/information-negotiation/propose/v1"
INFORMATION_ACCEPT = "Negotiation-T/information-negotiation/accept-reject/v1"
FEASIBILITY_PROPOSE = "Negotiation-T/feasibility-negotiation/propose/v1"
FEASIBILITY_ACCEPT = "Negotiation-T/feasibility-negotiation/accept-reject/v1"
TARGET_PROPOSE = "Negotiation-T/target-negotiation/propose/v1"
TARGET_ACCEPT = "Negotiation-T/target-negotiation/accept-reject/v1"
ABORT = "Negotiation-T/common/abort/v1"


def talk(stack, *args) -> list:
    """Run one conversation and return its events (the requests of the client and the agent's events, in order)."""
    ok(stack.client("stream", *args))
    name = args[args.index("--out") + 1] if "--out" in args else "events.jsonl"
    return stack.events(name)


def assert_completed_on(events: list, negotiation_id: str) -> None:
    """The task ran under the negotiation context and completed."""
    agent = agent_events(events)
    assert states(agent)[0] == "submitted" and states(agent)[-1] == "completed" and "working" in states(agent)
    assert {event["context_id"] for event in agent if event["kind"] in ("task", "status", "artifact")} == {negotiation_id}


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-negotiation-001", "P0", "smoke")
def test_information_negotiation_loop_completes_with_an_accepted_propose(stack):
    stack.start("negotiation-information-accept")
    events = talk(stack, "--request", "task/ran-energy-saving.create.json", "--decision", "negotiation/information-accept.json")
    agent = agent_events(events)
    # 1. the propose is the agent's first event: no Task before it, the context is a fresh round-1 negotiation
    assert agent[0]["kind"] == "message" and NEGOTIATION in agent[0]["metadata"]
    assert template_of(agent[0]) == INFORMATION_PROPOSE
    context = context_of(agent[0])
    assert is_uuid(context["id"]) and context["round"] == 1 and context["maxRounds"] == 5 and context["performative"] == "PROPOSE"
    assert agent[0]["context_id"] == context["id"]
    assert_completed_on(events, context["id"])
    # the client answered with the propose's id, round 1, ACCEPT
    answer = [request for request in requests(events) if NEGOTIATION in request["metadata"]]
    assert len(answer) == 1 and template_of(answer[0]) == INFORMATION_ACCEPT
    assert answer[0]["metadata"][NEGOTIATION_CONTEXT_KEY] == {"id": context["id"], "round": 1, "maxRounds": 5, "performative": "ACCEPT"}
    assert "## Information Negotiation Result\nAccept" in answer[0]["metadata"][NEGOTIATION]
    # 2. the agent validated the task, proposed and validated the accept, all successfully and in this order
    log = stack.agent_evidence()
    assert not failed_entries(log), failed_entries(log)
    assert is_subsequence(methods(log), ["validate_task_prompt_and_data_filling", "generate_negotiation_propose_prompt_from_data",
                                         "validate_task_prompt_and_data_filling", "validate_accept_prompt_and_data_filling"])
    propose = records(log, "generate_negotiation_propose_prompt_from_data")[0]
    accept = records(log, "validate_accept_prompt_and_data_filling")[0]
    assert propose["template_uri"] == INFORMATION_PROPOSE and accept["template_uri"] == INFORMATION_ACCEPT
    assert accept["negotiation_context"] == {"id": context["id"], "round": 1, "max_rounds": 5, "performative": "ACCEPT"}
    assert data_of(accept)["conclusion"] == "Accept"
    # 3. nothing is left
    assert stack.clean() == []


def failed_entries(entries: list) -> list:
    return [entry for entry in entries if not entry.get("success")]


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-negotiation-002", "P0", "smoke")
def test_feasibility_negotiation_loop_completes_for_both_actions(stack):
    summary = load_json("negotiation/feasibility-accept.json")["content"]["feasibility_summary"]
    # 1-2. the evaluation request
    stack.start("negotiation-feasibility-evaluation")
    evaluation = talk(stack, "--request", "task/ran-energy-saving.create.json", "--decision", "negotiation/feasibility-accept.json", "--out", "events-evaluation.jsonl")
    assert feasibility_proposal(evaluation) == ["Feasibility Negotiation", "Under Evaluation Description"]
    assert_completed_on(evaluation, context_of(agent_events(evaluation)[0])["id"])
    stack.keep("agent.jsonl", "agent-evaluation.jsonl")
    agent_evaluation = stack.agent_evidence("agent-evaluation.jsonl")
    # 3-4. the alternative proposal after an infeasible outcome
    stack.restart("negotiation-feasibility-alternative")
    alternative = talk(stack, "--request", "task/ran-energy-saving.create.json", "--decision", "negotiation/feasibility-accept.json", "--out", "events-alternative.jsonl")
    assert feasibility_proposal(alternative) == ["Feasibility Negotiation", "Infeasible Evaluation Details and Proposal"]
    assert_completed_on(alternative, context_of(agent_events(alternative)[0])["id"])
    stack.keep("agent.jsonl", "agent-alternative.jsonl")
    agent_alternative = stack.agent_evidence("agent-alternative.jsonl")
    for log in (agent_evaluation, agent_alternative):
        assert not failed_entries(log), failed_entries(log)
        assert is_subsequence(methods(log), ["validate_task_prompt_and_data_filling", "generate_negotiation_propose_prompt_from_data",
                                             "validate_accept_prompt_and_data_filling"])
        propose = records(log, "generate_negotiation_propose_prompt_from_data")[0]
        accept = records(log, "validate_accept_prompt_and_data_filling")[0]
        assert propose["template_uri"] == FEASIBILITY_PROPOSE and propose["negotiation_context"]["round"] == 1
        assert accept["template_uri"] == FEASIBILITY_ACCEPT and data_of(accept)["feasibility_summary"] == summary
        assert data_of(accept)["conclusion"] == "Accept"
    # 5. nothing is left
    assert stack.clean() == []


def feasibility_proposal(events: list) -> list:
    """The headings of the agent's feasibility propose."""
    first = agent_events(events)[0]
    assert first["kind"] == "message" and template_of(first) == FEASIBILITY_PROPOSE
    assert context_of(first)["round"] == 1 and context_of(first)["performative"] == "PROPOSE"
    answer = [request for request in requests(events) if NEGOTIATION in request["metadata"]][0]
    assert template_of(answer) == FEASIBILITY_ACCEPT
    assert "## Feasibility Negotiation Result\nAccept" in answer["metadata"][NEGOTIATION]
    assert "## Feasibility Assessment Result Confirmation" in answer["metadata"][NEGOTIATION]
    return headings(first["metadata"][NEGOTIATION])


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-negotiation-003", "P0", "smoke")
def test_target_negotiation_loop_completes_with_a_confirmed_intent(stack):
    intent = load_json("negotiation/target-accept.json")["content"]["confirmed_intent"]
    stack.start("negotiation-target-accept")
    events = talk(stack, "--request", "task/ran-energy-saving.create.json", "--decision", "negotiation/target-accept.json")
    # 1. round 1: the understanding statement and the questions; no alignment section (nothing to align with yet) and no
    #    confirmation request (it excludes the question sections)
    first = agent_events(events)[0]
    assert first["kind"] == "message" and template_of(first) == TARGET_PROPOSE
    assert context_of(first)["round"] == 1 and context_of(first)["performative"] == "PROPOSE"
    assert headings(first["metadata"][NEGOTIATION]) == ["Target Negotiation", "Intent Understanding Statement", "Content to Clarify"]
    answer = [request for request in requests(events) if NEGOTIATION in request["metadata"]][0]
    assert template_of(answer) == TARGET_ACCEPT
    result, _, content = answer["metadata"][NEGOTIATION].partition("## Target Negotiation Result Content")
    assert "## Target Negotiation Result\nAccept\n" in result and content.strip() == intent
    assert_completed_on(events, context_of(first)["id"])
    # 2. the agent validated the accept and got the confirmed intent back
    log = stack.agent_evidence()
    assert not failed_entries(log), failed_entries(log)
    accept = records(log, "validate_accept_prompt_and_data_filling")[0]
    assert accept["template_uri"] == TARGET_ACCEPT and data_of(accept)["conclusion"] == "Accept"
    assert data_of(accept)["confirmed_intent"] == intent
    # 3. nothing is left
    assert stack.clean() == []


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-negotiation-009", "P0", "smoke")
def test_every_negotiation_message_conforms_to_its_template_in_both_prompt_languages(stack):
    stack.start("validate-only")
    matrix = load_json("negotiation-matrix.json")
    assert len(matrix) == 14
    for language in ("en-US", "zh-CN"):
        ok(stack.client("generate", "--matrix", "negotiation-matrix.json", "--language", language, "--out", f"envelopes/{language}/"))
        envelopes = {entry["name"]: stack.read_json(f"envelopes/{language}/{entry['name']}.json") for entry in matrix}
        assert len(list((stack.path("envelopes") / language).glob("*.json"))) == 14
        for entry in matrix:
            envelope = envelopes[entry["name"]]
            assert list(envelope) == [NEGOTIATION, TEMPLATE_URI_KEY, NEGOTIATION_CONTEXT_KEY]
            assert envelope[TEMPLATE_URI_KEY] == entry["template_uri"]
            # the generator takes the performative from the addressed template, not from the carried context
            assert entry["context"]["performative"] != entry["performative"]
            assert envelope[NEGOTIATION_CONTEXT_KEY]["performative"] == entry["performative"]
            assert envelope[NEGOTIATION_CONTEXT_KEY]["id"] == entry["context"]["id"]
            for marker in ("{{", "(required)", "(optional)", "Requirement:"):
                assert marker not in envelope[NEGOTIATION], f"{entry['name']}.{language}: {marker!r}"
        # the three abort entries share the common template; a blank slot drops its section
        assert all(envelopes[name][TEMPLATE_URI_KEY] == ABORT for name in ("information-abort", "target-abort", "feasibility-abort"))
        assert "## Understanding Alignment and Clarification" not in envelopes["target-propose"][NEGOTIATION]
        assert "## Target Clarification Confirmation Request" not in envelopes["target-propose"][NEGOTIATION]
        # 3. every prompt equals its golden file
        checked = ok(stack.check("--golden", "golden/negotiation", "--actual", f"envelopes/{language}/", "--language", language))
        assert checked.output.strip().startswith("PASS"), checked.output
    # 4. nothing is left
    assert stack.clean() == []


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-negotiation-010", "P0", "smoke")
def test_peer_validation_returns_the_data_the_generator_supplied(stack):
    stack.start("validate-only")
    expected = load_json("negotiation/validate-set/expected.json")
    assert len(expected) == 8
    ok(stack.client("generate", "--from-data", "negotiation/validate-set/", "--out", "envelopes/"))
    envelopes = {path.stem: stack.read_json(f"envelopes/{path.stem}.json") for path in sorted(stack.path("envelopes").glob("*.json"))}
    assert sorted(envelopes) == sorted(expected)
    for name, envelope in envelopes.items():
        assert list(envelope) == [NEGOTIATION, TEMPLATE_URI_KEY, NEGOTIATION_CONTEXT_KEY]
        assert envelope[TEMPLATE_URI_KEY] == expected[name]["template_uri"]
    # 2-3. every /validate call answers 200 / success and returns the generator's content plus the merged context
    ok(stack.client("validate", "--agent", stack.card_url, "--envelopes", "envelopes/", "--out", "validated.json"))
    results = stack.read_json("validated.json")
    assert sorted(results) == sorted(expected)
    for name, result in results.items():
        assert result["status"] == 200 and result["body"]["success"] is True, f"{name}: {result}"
        context = envelopes[name][NEGOTIATION_CONTEXT_KEY]
        data = result["body"]["data"]
        assert data["id"] == context["id"] and data["round"] == context["round"] and data["maxRounds"] == context["maxRounds"]
    ok(stack.check("--json-equal", "negotiation/validate-set/expected.json", "validated.json"))
    # the agent validated each envelope once, successfully
    log = stack.agent_evidence()
    assert not failed_entries(log), failed_entries(log)
    assert sorted(methods(log)) == sorted(f"validate_{name.split('-')[-1]}_prompt_and_data_filling" for name in expected)
    # 4. nothing is left
    assert stack.clean() == []

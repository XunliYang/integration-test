"""FIT-a2a-t-sdk-sample-*: the repository samples of the two SDKs, run as their READMEs say."""

import pytest

from a2at.samples import CARD_PATH, FAULT_MANAGEMENT_SERVICES, RAN_ENERGY_SAVING_SERVICE, artifact_names, event_sequence
from a2at.testing import PYTHON_ONLY, case, ok

REGISTRY, _ = FAULT_MANAGEMENT_SERVICES["registry"]
SERVER, _ = FAULT_MANAGEMENT_SERVICES["server"]
CLIENT, _ = FAULT_MANAGEMENT_SERVICES["client"]
NEGOTIATION_ACCEPT = {"demo-information.log": "Negotiation-T/information-negotiation/accept-reject/v1",
                      "demo-target.log": "Negotiation-T/target-negotiation/accept-reject/v1",
                      "demo-feasibility.log": "Negotiation-T/feasibility-negotiation/accept-reject/v1"}
DEMO_SEQUENCE = ["message", "submitted", *["working"] * 10, "artifact"]


@pytest.mark.parametrize("stack_name", PYTHON_ONLY)
@case("FIT-a2a-t-sdk-sample-001", "P1", "full")
def test_python_fault_management_sample_quick_start(stack):
    # 1. the registry center and the server of the sample
    stack.sample_start("registry")
    stack.sample_start("server")
    # 2. the registered card
    status, body = stack.fetch(f"{stack.sample_url('registry')}{CARD_PATH}")
    assert status == 200, body
    cards = body["agentCards"]
    assert len(cards) == 1 and cards[0]["name"] == "SPN Domain Agent" and cards[0]["provider"]["organization"] == "Huawei"
    # 3-4. the client stops after two Incident artifacts
    client = ok(stack.sample_run(CLIENT, env={"A2AT_SAMPLE_MAX_ARTIFACTS": "2"}))
    log = client.output
    assert "[client] agent-discovered: url=" in log and "[client] bootstrap-ready" in log
    assert log.count("[client] artifact-received: name=faultManagement.Incident") == 2
    completed = [line for line in log.splitlines() if line.startswith("[client] stream-completed")]
    assert completed and "artifacts=2" in completed[-1]
    server_log = stack.sample_log("server")
    stack.path("server.log").write_text(server_log, encoding="utf-8", newline="\n")
    assert "[server] prompt-validation: success" in server_log
    assert "[server] task-status: TASK_STATE_SUBMITTED" in server_log and "[server] task-status: TASK_STATE_WORKING" in server_log
    assert "[server] artifact-pushed: count=2" in server_log
    assert "[client] status-received: state=TASK_STATE_WORKING text=Incident reporting task in progress" in log
    # 5. the sample services are removed and nothing is left
    stack.stop_samples()
    assert stack.clean() == []


@pytest.mark.parametrize("stack_name", PYTHON_ONLY)
@case("FIT-a2a-t-sdk-sample-002", "P1", "full")
def test_python_ran_energy_saving_demo_runs_the_three_negotiation_kinds_on_both_channels(stack):
    runs = {"demo-information.log": ["--scenario", "negotiation"], "demo-target.log": ["--negotiation", "target"],
            "demo-feasibility.log": ["--negotiation", "feasibility"], "demo-webhook.log": ["--scenario", "negotiation", "--transport", "webhook"]}
    logs = {}
    for name, args in runs.items():
        result = ok(stack.sample_run(RAN_ENERGY_SAVING_SERVICE, *args))
        stack.path(name).write_text(result.output, encoding="utf-8", newline="\n")
        logs[name] = result.output
    # 1. the information negotiation over SSE: the accept names its template, the task reports and never completes
    assert "negotiation-accept: generated (round=1) template_uri=Negotiation-T/information-negotiation/accept-reject/v1" in logs["demo-information.log"]
    assert event_sequence(logs["demo-information.log"]) == DEMO_SEQUENCE
    assert artifact_names(logs["demo-information.log"]) == ["energy saving intent report"]
    assert completed_line(logs["demo-information.log"]) == "[client] stream-completed: events=13 artifacts=1"
    # 2. target and feasibility name their templates and report the same sequence
    for name in ("demo-target.log", "demo-feasibility.log"):
        assert f"template_uri={NEGOTIATION_ACCEPT[name]}" in logs[name]
        assert event_sequence(logs[name]) == DEMO_SEQUENCE
        assert completed_line(logs[name]) == "[client] stream-completed: events=13 artifacts=1"
    # 3. the webhook channel delivers the same events and no delivery is rejected
    webhook = logs["demo-webhook.log"]
    assert event_sequence(webhook) == DEMO_SEQUENCE
    assert completed_line(webhook) == "[client] stream-completed: events=13 artifacts=1 transport=webhook"
    assert not [line for line in webhook.splitlines() if "401" in line]
    # 4. nothing is left
    stack.stop_samples()
    assert stack.clean() == []


def completed_line(log: str) -> str | None:
    lines = [line for line in log.splitlines() if line.startswith("[client] stream-completed")]
    return lines[-1] if lines else None

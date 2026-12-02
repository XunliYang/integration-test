"""FIT-a2a-t-sdk-notification-*: Notification-T subscriptions and the notifications they deliver."""

import json

import pytest

from a2at.config import EXTENSION_URIS, TEMPLATE_URI_KEY, load_json
from a2at.inspect import agent_events, artifacts, failed, headings, methods, records, requests, states
from a2at.testing import BOTH_STACKS, case, ok

NOTIFICATION = EXTENSION_URIS["Notification-T"]
HEADINGS = ["Subscription Description", "Notification Topic", "Subscribe Condition", "Notification Data Format", "Expected Output"]


INCIDENT = "Notification-T/network-layer/subscribe-incident/v1"
SERVICE_RECOVERY = "Notification-T/network-layer/service-recovery/v1"


def notification_artifacts(events: list, template_uri: str) -> list:
    """The artifact events that carry a Notification-T prompt of the expected template with the headings of the template."""
    delivered = artifacts(events)
    for event in delivered:
        assert NOTIFICATION in event["metadata"] and event["metadata"][TEMPLATE_URI_KEY] == template_uri
        assert headings(event["metadata"][NOTIFICATION]) == HEADINGS
    return delivered


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-notification-001", "P0", "smoke")
def test_incident_subscription_delivers_notification_t_notifications(stack):
    stack.start("notification-subscribe-incident")
    ok(stack.client("stream", "--flow", "notification", "--request", "notification/subscribe-incident.json", "--until-artifacts", "3"))
    events = stack.events()
    # 1. submitted, working, three incidents, and the task stays working: the subscription is still open
    assert states(agent_events(events)) == ["submitted", "working"]
    delivered = notification_artifacts(events, INCIDENT)
    assert [event["name"] for event in delivered] == ["ref.incident"] * 3
    assert [json.loads(event["text"])["incident_id"] for event in delivered] == ["INC-2026-0001"] * 3
    # 2. the agent validated the subscription and generated three notifications
    log = stack.agent_evidence()
    assert not failed(log), failed(log)
    assert methods(log) == ["validate_notification_prompt_and_data_filling"] + ["generate_notification_prompt_from_data_with_schema"] * 3
    validated = records(log, "validate_notification_prompt_and_data_filling")[0]
    assert validated["result"]["data"]["notification_topic"] == load_json("notification/subscribe-incident.json")["data"]["notification_topic"]
    # 3. nothing is left
    assert stack.clean() == []


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-notification-002", "P0", "smoke")
def test_service_recovery_sequence_delivers_its_notifications_and_completes(stack):
    stack.start("notification-service-recovery")
    ok(stack.client("stream", "--flow", "notification", "--from-text", "text/service-recovery.txt", "--then-data", "notification/service-recovery.json"))
    events = stack.events()
    # 1. the text subscription is accepted (submitted), the data subscription reports five events and completes
    first, second = requests(events)
    assert NOTIFICATION in first["metadata"] and second["task_id"] is not None and NOTIFICATION in second["metadata"]
    assert sequence_until_second_request(events) == ["task:submitted"]
    assert states(agent_events(events)) == ["submitted", "working", "completed"]
    delivered = notification_artifacts(events, SERVICE_RECOVERY)
    assert len(delivered) == 5 and [event["name"] for event in delivered] == ["ref.notification"] * 5
    # 2. two validations, the second with the fixture's data format; five generated notifications
    log = stack.agent_evidence()
    assert not failed(log), failed(log)
    validations = records(log, "validate_notification_prompt_and_data_filling")
    assert len(validations) == 2 and len(records(log, "generate_notification_prompt_from_data_with_schema")) == 5
    assert validations[1]["result"]["data"]["notification_data_format"] == load_json("notification/service-recovery.json")["data"]["notification_data_format"]
    # 3. nothing is left
    assert stack.clean() == []


def sequence_until_second_request(events: list) -> list:
    """The agent events before the client's second message."""
    cut = [index for index, event in enumerate(events) if event.get("kind") == "request"][1]
    return [f"{event['kind']}:{event['state']}" for event in agent_events(events[:cut])]

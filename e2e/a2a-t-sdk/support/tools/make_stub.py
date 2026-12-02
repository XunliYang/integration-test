"""Write the stub LLM scripts of the Python stack (``static/stub/python/*.json``).

Usage: python support/tools/make_stub.py e2e/a2a-t-sdk/static

Every script lists rules in matching order; the first rule whose facts equal the request's answers. ``default`` is the
script of the happy paths: the two semantic validation rules read the parameters from the message under validation, so
no fixture data is baked into the stub. The other scripts put the failure of their case in front of the default rules.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RECOGNITION = (
    ("battery", "ran-intelligent-backup-battery-endurance"),
    ("incident", "subscribe-incident"),
    ("leased line", "private-line-complaint"),
    ("service recovery", "service-recovery"),
    ("energy", "ran-energy-saving"),
)
EMPTY_TASK = {"operation_type": None, "task_description": None, "task_object": None, "task_target": None, "task_context": None, "expected_output": None}


def write(out: Path, name: str, rules: list) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(rules, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def recognition_rules(matched: bool = True) -> list:
    if not matched:
        return [{"kind": "scenario_recognition", "response": {"matched": False, "scenario_code": None, "error_message": "The input does not match any supported scenario."}}]
    return [{"kind": "scenario_recognition", "contains": marker, "response": {"matched": True, "scenario_code": code, "error_message": None}}
            for marker, code in RECOGNITION]


#: Slot values the stub "extracts" from the unstructured text fixtures of ``static/text`` (marker -> slots).
TEXT_SLOTS = (
    ("I need the energy saving area", {"required_information_items": "Energy saving area"}),
    ("energy saving task", {"operation_type": "Create", "task_description": "Execute the energy-saving task for Region A", "task_object": "Area: Region A",
                            "task_target": "energy saving gain target: 15%", "task_context": None, "expected_output": "the wireless network energy saving result"}),
    ("leased line complaint", {"task_object": "Area: Region B", "task_context": "The customer reports an interruption since 09:00"}),
    ("incident notifications", {"notification_topic": "RAN fault", "subscribe_condition": "incident level: critical",
                                "notification_data_format": "incident name, incident level, network element"}),
    ("service recovery events", {"subscribe_condition": "subnetwork name: xx subnetwork",
                                 "notification_data_format": "service recovery plan execution status, recovery plan name"}),
)


def slot_rules() -> list:
    return [{"kind": "slot_extraction", "contains": marker, "response": {"slots": slots, "slot_errors": []}} for marker, slots in TEXT_SLOTS] + [
        {"kind": "slot_extraction", "slots_from_input": True},
    ]


def semantic_rules() -> list:
    return [{"kind": "content_semantic", "params_from_prompt": True}, {"kind": "negotiation_semantic", "params_from_prompt": True}]


def violation(slot: str, label: str, actual: str, code: str = "slot.constraint_violated") -> dict:
    return {"kind": "content_semantic", "verdict": False, "errors": [{"slot_name": slot, "code": code, "facts": {"slot_label": label, "actual": actual}}]}


def missing(slot: str, label: str) -> dict:
    return {"kind": "content_semantic", "verdict": False, "errors": [{"slot_name": slot, "code": "slot.not_provided", "facts": {"slot_label": label}}]}


def main() -> None:
    out = Path(sys.argv[1]).resolve() / "stub" / "python"
    base = recognition_rules() + slot_rules()
    write(out, "default", base + semantic_rules())
    write(out, "unmatched", recognition_rules(matched=False) + slot_rules() + semantic_rules())
    write(out, "tampered", [{"kind": "negotiation_semantic", "params_from_prompt": True, "verdict": False,
                             "errors": [{"slot_name": "section.info_items", "code": "negotiation.field_inconsistency",
                                         "facts": {"section_label": "section.info_items", "reason": "the area differs from the proposed one"}}]}] + base + semantic_rules())
    write(out, "task-invalid", [
        {"kind": "slot_extraction", "contains": "Delete", "response": {"slots": EMPTY_TASK, "slot_errors": [
            {"slot_name": "operation_type", "code": "slot.constraint_violated", "facts": {"slot_label": "Operation Type", "actual": "Delete"}}]}},
        violation("operation_type", "Operation Type", "Delete"),
    ] + base + semantic_rules())
    write(out, "authz-invalid", [
        {"kind": "slot_extraction", "contains": "suspend authorization policy",
         "response": {"slots": {"authorization_policy_operation_type": None, "network_operation_authorization_policy_list": "7d8c7b00-3c8c-4f9e-9b1e-9b17b6a3e5c3"},
                      "slot_errors": [{"slot_name": "authorization_policy_operation_type", "code": "slot.constraint_violated",
                                       "facts": {"slot_label": "Authorization Policy Operation Type", "actual": "suspend authorization policy"}}]}},
        violation("authorization_policy_operation_type", "Authorization Policy Operation Type", "suspend authorization policy"),
    ] + base + semantic_rules())
    write(out, "notification-invalid", [
        {"kind": "slot_extraction", "contains": "service recovery events",
         "response": {"slots": {"notification_data_format": None, "subscribe_condition": "subnetwork name: xx subnetwork"},
                      "slot_errors": [{"slot_name": "notification_data_format", "code": "slot.not_provided", "facts": {"slot_label": "Notification Data Format"}}]}},
        missing("notification_data_format", "Notification Data Format"),
    ] + base + semantic_rules())
    write(out, "wrong-types", [{"kind": "extract_information_propose", "response": {"items": "Region A", "relationship": 5}}])
    write(out, "demo", [
        {"kind": "scenario_recognition", "contains": "leased line", "response": {"matched": True, "scenario_code": "private-line-complaint", "error_message": None}},
        {"kind": "slot_extraction", "contains": "leased line",
         "response": {"slots": {"task_type": "Private line complaint", "task_description": "Diagnose the leased line complaint",
                                "task_target": "restore the leased line service", "task_object": "Area: Region B",
                                "task_context": "The customer reports an interruption since 09:00", "expected_output": None}, "slot_errors": []}},
        {"kind": "extract_information_propose", "response": {"items": [{"name": "Energy saving area", "value": "Region A"}], "relationship": None}},
    ] + base + semantic_rules())
    print(f"stub scripts written to {out}: {sorted(path.name for path in out.glob('*.json'))}")


if __name__ == "__main__":
    main()

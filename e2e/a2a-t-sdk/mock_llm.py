"""Mock LLM client for a2a-t-sdk interface-flow tests.

Implements the ``LLMClient`` protocol's ``structured`` method without touching a
real LLM endpoint: it inspects the ``json_schema.required`` to tell the four LLM
steps apart and returns a canned result for each. Tests only assert the
interface flow (structure, error codes, non-empty fields), never model text.

Every call is recorded with its resolved ``call_type`` and the canned ``result``
returned to the caller step (kept in ``self.calls``) for diagnostics.
"""

from __future__ import annotations

import json
from typing import Any

from a2a_t.llm.models import LLMResponse

#: Scenario code recognized by scenario resolution (from the scenario catalog).
SCENARIO_CODE = "ran-energy-saving"

#: Call-type labels recorded per LLM call.
CALL_SLOT_EXTRACTION = "slot_extraction"
CALL_SCENARIO_RECOGNITION = "scenario_recognition"
CALL_CONTENT_SEMANTIC_VALIDATION = "content_semantic_validation"
CALL_SLOT_SEMANTIC_VALIDATION = "slot_semantic_validation"

#: Canned scenario-recognition result ({"matched", "scenario_code", "error_message"}).
DEFAULT_SCENARIO_RESULT: dict[str, Any] = {
    "matched": True,
    "scenario_code": SCENARIO_CODE,
    "error_message": None,
}

#: Canned slot-extraction result for a legal input — every required slot filled.
DEFAULT_SLOT_RESULT: dict[str, Any] = {
    "slots": {
        "operation_type": "Create",
        "task_description": (
            "Based on [Task Object](#task-object) and [Task Context](#task-context), output a "
            "wireless network energy saving plan that achieves the wireless network energy saving "
            "goal defined in [Task Target](#task-target), and return the wireless network energy "
            "saving result in the format defined in [Expected Output](#expected-output)."
        ),
        "task_object": "A2ATestRegion",
        "task_target": None,
        "task_context": 'Energy saving time range: start time "00:00:00", end time "22:00:00"',
        "expected_output": None,
    },
    "slot_errors": [],
}

#: Canned slot-extraction result for an invalid input — reports a constraint violation.
INVALID_SLOT_RESULT: dict[str, Any] = {
    "slots": {
        "operation_type": "Create",
        "task_description": None,
        "task_object": "A2ATestRegion",
        "task_target": None,
        "task_context": None,
        "expected_output": None,
    },
    "slot_errors": [
        {
            "slot_name": "task_context",
            "code": "slot.constraint_violated",
            "facts": {"slot_label": "Cell RAT", "actual": "3G"},
        },
    ],
}

#: Canned slot-extraction results for the other three Task-T scenarios
#: (slot keys must match each scenario's slot schema exactly).

#: private-line-complaint — required: task_object, task_context.
PRIVATE_LINE_SLOT_RESULT: dict[str, Any] = {
    "slots": {
        "task_object": "Access port name: P180-SZ-PTN7900-23-TPA1EG24-17",
        "task_context": "Complaint category: private line interruption. "
        "OSS-side event sequence number: event-id-20260511-09013",
    },
    "slot_errors": [],
}

#: ipran-service-assurance — required: task_object, task_context.
IPRAN_SLOT_RESULT: dict[str, Any] = {
    "slots": {
        "task_object": "Service identifier: s1-l3vnp; Service scenario: ToB; Priority: high; "
        "Service type: L3VPN; UNI device name: NE1; UNI interface: Ge1/0/1; Customer name: Customer 1",
        "task_context": "Incident serial number: 1673735459373056",
    },
    "slot_errors": [],
}

#: ran-intelligent-backup-battery-endurance — required: operation_type, task_description.
BACKUP_BATTERY_SLOT_RESULT: dict[str, Any] = {
    "slots": {
        "operation_type": "Create",
        "task_description": (
            "Based on [Task Object](#task-object) and [Task Context](#task-context), perform "
            "wireless intelligent backup power management to achieve the backup power target "
            "defined in [Task Target](#task-target), and return the task processing result "
            "according to the structure defined in [Expected Output](#expected-output)."
        ),
        "task_target": "4h",
        "task_object": "Site A: 460-00-2136088-511",
        "task_context": None,
        "expected_output": None,
    },
    "slot_errors": [],
}

#: Name → canned slot result, referenced by the ``mock.slot_result`` field of input-case JSON.
SLOT_RESULTS: dict[str, dict[str, Any]] = {
    "DEFAULT_SLOT_RESULT": DEFAULT_SLOT_RESULT,
    "INVALID_SLOT_RESULT": INVALID_SLOT_RESULT,
    "PRIVATE_LINE_SLOT_RESULT": PRIVATE_LINE_SLOT_RESULT,
    "IPRAN_SLOT_RESULT": IPRAN_SLOT_RESULT,
    "BACKUP_BATTERY_SLOT_RESULT": BACKUP_BATTERY_SLOT_RESULT,
}

#: Canned semantic-validation result for the slot validator (check_task_prompt) — {"passed", "errors"}.
DEFAULT_SEMANTIC_RESULT: dict[str, Any] = {
    "passed": True,
    "errors": [],
}

#: Canned semantic-validation result for the content validator
#: (validate_task_prompt_and_data_filling) — {"semantic_verdict", "errors", "params"}.
DEFAULT_CONTENT_SEMANTIC_RESULT: dict[str, Any] = {
    "semantic_verdict": True,
    "errors": [],
    "params": {"area": "A2ATestRegion"},
}


class MockLLMClient:
    """Fake LLM client returning canned results per LLM step (no real endpoint)."""

    def __init__(
        self,
        *,
        slot_result: dict[str, Any] | None = None,
        scenario_result: dict[str, Any] | None = None,
        semantic_result: dict[str, Any] | None = None,
        content_semantic_result: dict[str, Any] | None = None,
    ) -> None:
        self.slot_result = slot_result if slot_result is not None else DEFAULT_SLOT_RESULT
        self.scenario_result = scenario_result if scenario_result is not None else DEFAULT_SCENARIO_RESULT
        self.semantic_result = semantic_result if semantic_result is not None else DEFAULT_SEMANTIC_RESULT
        self.content_semantic_result = (
            content_semantic_result if content_semantic_result is not None else DEFAULT_CONTENT_SEMANTIC_RESULT
        )
        self.calls: list[dict[str, Any]] = []

    @staticmethod
    def _call_type(json_schema: dict[str, Any]) -> str:
        """Resolve the LLM step label from the output contract's required keys."""
        required = json_schema.get("required", [])
        if "slots" in required:
            return CALL_SLOT_EXTRACTION
        if "matched" in required:
            return CALL_SCENARIO_RECOGNITION
        if "semantic_verdict" in required:
            return CALL_CONTENT_SEMANTIC_VALIDATION
        return CALL_SLOT_SEMANTIC_VALIDATION

    def structured(
        self,
        *,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Return a canned result, chosen by the json_schema's required keys."""
        call_type = self._call_type(json_schema)
        if call_type == CALL_SLOT_EXTRACTION:
            result = self.slot_result
        elif call_type == CALL_SCENARIO_RECOGNITION:
            result = self.scenario_result
        elif call_type == CALL_CONTENT_SEMANTIC_VALIDATION:
            result = self.content_semantic_result
        else:
            result = self.semantic_result
        self.calls.append(
            {
                "call_type": call_type,
                "messages": messages,
                "json_schema": json_schema,
                "result": result,
            }
        )
        return LLMResponse(
            content=json.dumps(result),
            model="mock-model",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            metadata={},
        )

    def calls_of_type(self, call_type: str) -> list[dict[str, Any]]:
        """Return every recorded call of the given ``call_type``."""
        return [call for call in self.calls if call["call_type"] == call_type]

    def last_result_of_type(self, call_type: str) -> dict[str, Any] | None:
        """Return the canned result of the last call of the given ``call_type``, or ``None``."""
        calls = self.calls_of_type(call_type)
        return calls[-1]["result"] if calls else None
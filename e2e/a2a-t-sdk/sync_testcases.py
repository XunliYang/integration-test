"""Generate / verify the 16-column test-case registry CSV from the input-case JSON files.

Single source of truth: ``resources/ran-energy-saving-create/*.json``. This script derives the
registry's derivable columns (Case ID / Case Name / Case Type / Priority / Steps / Expected
Result / Automated Test / Notes) from the JSON files and fills the fixed planning columns
(Milestone / Module / Component Deps / Requirement Link / Precondition / Automatable / Owners)
from constants, then writes ``docs/plans/26-winter/a2a-t-sdk-testcases.csv``.

Usage:
    python sync_testcases.py            # regenerate the CSV from the JSON files
    python sync_testcases.py --check    # verify the existing CSV matches the JSON (CI)
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_RESOURCES_DIR = _HERE / "resources"
_OUTPUT_CSV = _HERE.parent.parent / "docs" / "plans" / "26-winter" / "a2a-t-sdk-testcases.csv"

_FIELDS = [
    "Milestone",
    "Case Name",
    "Case ID",
    "Module",
    "Component Deps",
    "Requirement Link",
    "Case Type",
    "Priority",
    "Precondition",
    "Steps",
    "Expected Result",
    "Automatable",
    "Automated Test",
    "Dev Owner",
    "Test Owner",
    "Notes",
]

_FIXED = {
    "Milestone": "26-winter",
    "Module": "a2a-t-sdk",
    "Component Deps": "n/a",
    "Precondition": "a2a-t-sdk installed; e2e/.env exists with dummy A2AT_LLM_* values",
    "Automatable": "Yes",
    "Dev Owner": "<Dev Owner>",
    "Test Owner": "<Test Owner>",
}

# 数据文件 → (测试文件, 测试函数, 备注扩展名)
_TEST_TARGETS: dict[str, tuple[str, str, str]] = {
    "input_case_from_text.json": ("test_task_t_from_text_workflow.py", "test_task_t_from_text_workflow", "from-text"),
    "input_case_from_data.json": ("test_task_t_from_data_workflow.py", "test_task_t_from_data_workflow", "from-data"),
    "input_case_scenario.json": ("test_task_prompt_scenario.py", "test_scenario_recognition_succeeds", "scenario"),
    "input_case_compliance.json": ("test_task_prompt_compliance.py", "test_check_task_prompt_returns_result", "compliance"),
}

_CASE_TYPES = {"正常": "Functional Test", "异常": "Exception Test", "边界": "Boundary Test"}


def _format_step(step: dict) -> str:
    api = step["api"]
    parts: list[str] = []
    for key, value in step["args"].items():
        if isinstance(value, dict) and "$fromStep" in value:
            parts.append(f"{key}=<step{value['$fromStep']}.{value['$field']}>")
        elif isinstance(value, str):
            displayed = value if len(value) <= 60 else value[:60] + "…"
            parts.append(f"{key}={json.dumps(displayed, ensure_ascii=False)}")
        else:
            parts.append(f"{key}={json.dumps(value, ensure_ascii=False)}")
    return f"{api}({', '.join(parts)})"


def _format_expected(expected: list[dict]) -> str:
    lines: list[str] = []
    for idx, exp in enumerate(expected, start=1):
        if exp["result"] == "error":
            lines.append(f"{idx}. raises {exp['error_code']}")
            continue
        checks: list[str] = []
        if "template_uri" in exp:
            checks.append("template_uri matches")
        if "headings" in exp:
            checks.append(f"promptText contains {len(exp['headings'])} section headings")
        if exp.get("check_extension_uri"):
            checks.append("extension_uri non-empty")
        if exp.get("check_success"):
            checks.append("success is True")
        if "data" in exp:
            checks.append(f"data == {json.dumps(exp['data'], ensure_ascii=False)}")
        lines.append(f"{idx}. {'; '.join(checks)}")
    return "\n".join(lines)


def _discover() -> list[tuple[str, str, list[dict]]]:
    entries: list[tuple[str, str, list[dict]]] = []
    for scenario_dir in sorted(_RESOURCES_DIR.iterdir()):
        if not scenario_dir.is_dir():
            continue
        for data_file in sorted(scenario_dir.glob("input_case_*.json")):
            cases = json.loads(data_file.read_text(encoding="utf-8"))
            entries.append((scenario_dir.name, data_file.name, cases))
    return entries


def build_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for scenario_dir, data_file, cases in _discover():
        test_file, test_func, tag = _TEST_TARGETS[data_file]
        for case in cases:
            notes = f"Data-driven; input in resources/{scenario_dir}/{data_file}; flow={tag}; LLM mocked"
            rows.append(
                {
                    **_FIXED,
                    "Case Name": case.get("case_name", case["id"]),
                    "Case ID": case["id"],
                    "Requirement Link": case.get("requirementLink", ""),
                    "Case Type": _CASE_TYPES.get(case.get("caseCategory", "正常"), "Functional Test"),
                    "Priority": case.get("priority", "P1"),
                    "Steps": "\n".join(_format_step(step) for step in case["input"]),
                    "Expected Result": _format_expected(case["expected"]),
                    "Automated Test": f"{test_file}::{test_func}[{case['id']}]",
                    "Notes": notes,
                }
            )
    return rows


def _to_csv_text(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _read_existing() -> dict[str, dict[str, str]]:
    if not _OUTPUT_CSV.exists():
        return {}
    with open(_OUTPUT_CSV, encoding="utf-8-sig", newline="") as handle:
        return {row["Case ID"]: row for row in csv.DictReader(handle)}


def generate() -> None:
    rows = build_rows()
    _OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_CSV, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[sync_testcases] 已生成 {_OUTPUT_CSV}（{len(rows)} 个用例）")


def check() -> int:
    new_rows = build_rows()
    new_by_id = {row["Case ID"]: row for row in new_rows}
    existing = _read_existing()

    missing = [cid for cid in new_by_id if cid not in existing]
    extra = [cid for cid in existing if cid not in new_by_id]
    mismatched: list[str] = []
    for cid in new_by_id.keys() & existing.keys():
        if new_by_id[cid] != existing[cid]:
            mismatched.append(cid)

    if not missing and not extra and not mismatched:
        print(f"[sync_testcases] 一致：{len(new_by_id)} 个用例与 JSON 对齐")
        return 0
    if missing:
        print(f"[sync_testcases] CSV 缺失这些 Case ID：{missing}")
    if extra:
        print(f"[sync_testcases] CSV 多余这些 Case ID：{extra}")
    if mismatched:
        print(f"[sync_testcases] CSV 与 JSON 不一致的 Case ID：{mismatched}")
        new_to_diff = [cid for cid in new_by_id if cid in mismatched]
        print(_to_csv_text([new_by_id[cid] for cid in new_to_diff]))
    return 1


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        raise SystemExit(check())
    generate()
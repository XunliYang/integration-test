from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from a2a_t.client import A2ATClient
from a2a_t.client.prompt_generation.prompt_generation_orchestrator_builder import (
    PromptGenerationOrchestratorBuilder,
)
from a2a_t.server import A2ATServer
from a2a_t.server.prompt_compliance.content_validator import build_content_validators
from a2a_t.server.prompt_compliance.prompt_compliance_orchestrator_builder import (
    PromptComplianceOrchestratorBuilder,
)

from mock_llm import MockLLMClient, SLOT_RESULTS

# 会话级 LLM 配置：e2e/.env（mock 测试仍需 A2AT_LLM_* 占位值，因为构造时会校验）
ENV_PATH = HERE.parent / ".env"

# 用例 ID 清单（带连字符，供 -m 过滤与报告追溯）
CASE_IDS = (
    "FIT-a2a-t-sdk-from-text-001",
    "FIT-a2a-t-sdk-from-text-002",
    "FIT-a2a-t-sdk-from-data-001",
    "FIT-a2a-t-sdk-scenario-001",
    "FIT-a2a-t-sdk-compliance-001",
    "FIT-a2a-t-sdk-plc-001",
    "FIT-a2a-t-sdk-ipran-001",
    "FIT-a2a-t-sdk-backup-battery-001",
)

# markers 注册（strict-markers 必需）
MARKER_NAMES = [
    "a2a-t-sdk",
    "26-winter",
    "online",
    "P0",
    "P1",
    "smoke",
    "full",
    "skip-temporarily",
    *CASE_IDS,
]


def pytest_configure(config):
    for name in MARKER_NAMES:
        config.addinivalue_line("markers", f"{name}: a2a-t-sdk test package label")


# ---------------------------------------------------------------------------
# 测试数据（对齐 a2a-t-corpus：from_text / from_data 各一份输入，端到端串联）
# ---------------------------------------------------------------------------

RESOURCES_DIR = HERE / "resources"

# api 名 → (目标对象, 方法名)
_APIS: dict[str, tuple[str, str]] = {
    "generate_task_prompt_from_text": ("client", "generate_task_prompt_from_text"),
    "generate_task_prompt_from_data_with_schema": ("client", "generate_task_prompt_from_data_with_schema"),
    "generate_task_prompt": ("client", "generate_task_prompt"),
    "check_task_prompt": ("server", "check_task_prompt"),
    "validate_task_prompt_and_data_filling": ("server", "validate_task_prompt_and_data_filling"),
}


def load_cases(data_file: str) -> list[dict]:
    """Load every scenario directory's ``data_file``, merged in sorted directory order."""
    cases: list[dict] = []
    for scenario_dir in sorted(RESOURCES_DIR.iterdir()):
        if not scenario_dir.is_dir():
            continue
        case_file = scenario_dir / data_file
        if case_file.exists():
            cases.extend(json.loads(case_file.read_text(encoding="utf-8")))
    return cases


def case_params(data_file: str) -> list:
    """Build parametrize args for one data file, attaching case-id / priority markers."""
    cases = load_cases(data_file)
    params = []
    for case in cases:
        prio = case.get("priority", "P1")
        tag = "smoke" if prio == "P0" else "full"
        marks = [
            getattr(pytest.mark, case["id"]),
            getattr(pytest.mark, "26-winter"),
            getattr(pytest.mark, prio),
            getattr(pytest.mark, tag),
        ]
        params.append(pytest.param(case, marks=marks, id=case["id"]))
    return params


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_llm(request) -> MockLLMClient:
    """Canned LLM client; a workflow case may select its slot_result via the mock preset."""
    return MockLLMClient()


@pytest.fixture
def client(mock_llm: MockLLMClient, monkeypatch) -> A2ATClient:
    """A2ATClient whose prompt-generation LLM step is replaced by the mock client."""
    real = _build_client()
    orchestrator = PromptGenerationOrchestratorBuilder().build(
        config=real._config,
        llm_client=mock_llm,
    )
    monkeypatch.setattr(real, "_prompt_generation_orchestrator", orchestrator)
    return real


@pytest.fixture
def server(mock_llm: MockLLMClient, monkeypatch) -> A2ATServer:
    """A2ATServer whose compliance and content-validation LLM steps are replaced by the mock client."""
    real = _build_server()
    orchestrator = PromptComplianceOrchestratorBuilder().build(
        config=real._config,
        llm_client=mock_llm,
    )
    monkeypatch.setattr(real, "_prompt_compliance_orchestrator", orchestrator)
    real._content_validators = build_content_validators(config=real._config, llm_client=mock_llm)
    return real


def _build_client() -> A2ATClient:
    if not ENV_PATH.exists():
        pytest.skip(f"a2a-t-sdk env not found: {ENV_PATH} (copy .env.template to .env, LLM values may be dummy)")
    try:
        return A2ATClient(env_path=ENV_PATH)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"a2a-t-sdk client construction failed (set dummy A2AT_LLM_* in {ENV_PATH}): {exc}")


def _build_server() -> A2ATServer:
    if not ENV_PATH.exists():
        pytest.skip(f"a2a-t-sdk env not found: {ENV_PATH} (copy .env.template to .env, LLM values may be dummy)")
    try:
        return A2ATServer(env_path=ENV_PATH)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"a2a-t-sdk server construction failed (set dummy A2AT_LLM_* in {ENV_PATH}): {exc}")


# ---------------------------------------------------------------------------
# Workflow 执行器：读输入 case 的多步 API 流程，串联执行并断言
# ---------------------------------------------------------------------------


def _apply_mock_preset(mock_llm: MockLLMClient, mock_cfg: dict | None) -> None:
    if not mock_cfg:
        return
    name = mock_cfg.get("slot_result")
    if name in SLOT_RESULTS:
        mock_llm.slot_result = SLOT_RESULTS[name]


def _resolve_args(args: dict, step_results: list) -> dict:
    resolved: dict[str, object] = {}
    for key, value in args.items():
        if isinstance(value, dict) and "$fromStep" in value:
            src = step_results[value["$fromStep"] - 1]
            resolved[key] = getattr(src, value["$field"], None)
        else:
            resolved[key] = value
    return resolved


def _summarize(result: object) -> dict[str, object]:
    out: dict[str, object] = {}
    for field in ("template_uri", "extension_uri", "success", "data", "context"):
        if hasattr(result, field):
            out[field] = getattr(result, field)
    prompt_text = getattr(result, "prompt_text", None)
    if prompt_text is not None:
        out["prompt_text"] = prompt_text
    return out


def _error_code_of(exc: BaseException) -> str:
    code = getattr(exc, "code_str", None)
    if isinstance(code, str):
        return code
    return type(exc).__name__


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _assert_step(
    case_id: str,
    api: str,
    idx: int,
    expected: dict,
    failed: bool,
    result: object,
    output: dict,
) -> None:
    failures: list[str] = []

    def check(desc: str, passed: bool) -> None:
        if not passed:
            failures.append(desc)

    if expected["result"] == "error":
        code = output.get("error_code")
        check(f"step{idx} 抛出 {expected['error_code']}", failed and code == expected["error_code"])
    elif failed:
        check(f"step{idx} 不应抛异常（实际 {output.get('error_code')}）", False)
    else:
        if "template_uri" in expected:
            check(
                f"template_uri == {expected['template_uri']}",
                getattr(result, "template_uri", None) == expected["template_uri"],
            )
        for heading in expected.get("headings", []):
            prompt_text = getattr(result, "prompt_text", None) or ""
            check(f"prompt_text 含 '{heading}'", heading in prompt_text)
        if expected.get("check_extension_uri"):
            check("extension_uri 非空", bool(getattr(result, "extension_uri", None)))
        if expected.get("check_success"):
            check("success is True", getattr(result, "success", None) is True)
        for key, value in expected.get("data", {}).items():
            data = getattr(result, "data", None) or {}
            check(f"data['{key}'] == {value}", data.get(key) == value)

    if failures:
        raise AssertionError(
            f"用例断言失败\n"
            f"  case_id = {case_id}\n"
            f"  接口    = {api}\n"
            f"  步骤    = step{idx}\n"
            f"  期望值  = {_json(expected)}\n"
            f"  实际值  = {_json(output)}\n"
            f"  失败断言 = {'; '.join(failures)}"
        )


def run_workflow_case(
    case: dict,
    client: A2ATClient,
    server: A2ATServer,
    mock_llm: MockLLMClient,
) -> None:
    """Execute one input case's multi-step API flow (aligned with a2a-t-corpus run_case)."""
    case_id = case["id"]
    _apply_mock_preset(mock_llm, case.get("mock"))
    step_results: list[object] = []
    for idx, step in enumerate(case["input"], start=1):
        api = step["api"]
        target_name, method_name = _APIS[api]
        target = client if target_name == "client" else server
        method = getattr(target, method_name)
        args = _resolve_args(step["args"], step_results)
        try:
            result = method(**args)
            failed = False
            output = _summarize(result)
        except Exception as exc:  # noqa: BLE001 - business errors are expected outcomes
            result = exc
            failed = True
            output = {"error_code": _error_code_of(exc)}
        step_results.append(result)
        _assert_step(case_id, api, idx, case["expected"][idx - 1], failed, result, output)

import pytest

from conftest import case_params, run_workflow_case

pytestmark = [
    getattr(pytest.mark, "a2a-t-sdk"),
    pytest.mark.online,
]


@pytest.mark.parametrize("case", case_params("input_case_compliance.json"))
def test_check_task_prompt_returns_result(case, client, server, mock_llm):
    run_workflow_case(case, client, server, mock_llm)
import pytest

from conftest import case_params, run_workflow_case

pytestmark = [
    getattr(pytest.mark, "a2a-t-sdk"),
    pytest.mark.online,
]


@pytest.mark.parametrize("case", case_params("input_case_from_text.json"))
def test_task_t_from_text_workflow(case, client, server, mock_llm):
    run_workflow_case(case, client, server, mock_llm)
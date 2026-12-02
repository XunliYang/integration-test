"""FIT-a2a-t-sdk-task-template-*: Task-T prompts from data for every shipped template."""

import pytest

from a2at.config import EXTENSION_URIS, TEMPLATE_URI_KEY, load_json
from a2at.inspect import failed, methods
from a2at.testing import BOTH_STACKS, case, ok

TASK = EXTENSION_URIS["Task-T"]
#: The Task-T templates each stack ships at its pinned revision (Java main ships two of the four).
TEMPLATES = {"python": ("ran-energy-saving", "private-line-complaint", "ipran-service-assurance", "ran-intelligent-backup-battery-endurance"),
             "java": ("ran-energy-saving", "private-line-complaint")}


@pytest.mark.parametrize("stack_name", BOTH_STACKS)
@case("FIT-a2a-t-sdk-task-template-001", "P0", "smoke")
def test_task_prompt_from_data_for_every_shipped_task_template(stack):
    stack.start("validate-only")
    members = load_json("task/expected.json")
    # 1. one envelope per template; its headings are those of the template, in order, with every slot filled
    ok(stack.client("generate", "--from-data", "task/", "--out", "envelopes/"))
    rendered = sorted(path.stem for path in stack.path("envelopes").glob("*.json"))
    assert rendered == sorted(name for name in members if load_json(f"task/{name}.json")["template_uri"].split("/")[2] in TEMPLATES[stack.stack])
    for name in rendered:
        template_uri = load_json(f"task/{name}.json")["template_uri"]
        envelope = stack.read_json(f"envelopes/{name}.json")
        assert list(envelope) == [TASK, TEMPLATE_URI_KEY]
        assert envelope[TEMPLATE_URI_KEY] == template_uri
        assert "{" not in envelope[TASK]
    checked = ok(stack.check("--headings-against", "sdk:templates", "--actual", "envelopes/", "--language", "en-US"))
    assert checked.output.strip().startswith("PASS"), checked.output
    # 2-3. peer validation answers 200 / success and returns the fixture data field by field
    ok(stack.client("validate", "--agent", stack.card_url, "--envelopes", "envelopes/", "--out", "validated.json"))
    results = stack.read_json("validated.json")
    assert sorted(results) == rendered
    for name in rendered:
        assert results[name]["status"] == 200 and results[name]["body"]["success"] is True, f"{name}: {results[name]}"
        data = load_json(f"task/{name}.json")["data"]
        assert {key: value for key, value in results[name]["body"]["data"].items() if value is not None} == {key: value for key, value in data.items() if value is not None}
    ok(stack.check("--json-equal", "task/expected.json", "validated.json"))
    assert not failed(stack.agent_evidence())
    assert methods(stack.agent_evidence()) == ["validate_task_prompt_and_data_filling"] * len(rendered)
    # 4. nothing is left
    assert stack.clean() == []

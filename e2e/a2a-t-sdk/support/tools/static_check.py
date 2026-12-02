"""Static checks of the a2a-t-sdk package: collection, marker audit against the case table and unit checks of the pure
helpers. Runnable anywhere pytest runs; nothing is started and no SDK is needed.

Usage: cd e2e && python a2a-t-sdk/support/tools/static_check.py
Exit 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import csv
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]
E2E = PACKAGE.parent
CASE_TABLE = E2E.parent / "docs" / "plans" / "26-winter" / "testcases-a2a-t-sdk.csv"
PRIORITIES = ("P0", "P1", "P2")
EXECUTIONS = ("smoke", "full", "slow")

sys.path.insert(0, str(PACKAGE / "support"))

import pytest  # noqa: E402

from a2at import bootstrap, env, inspect, paths, samples, stack, stubllm, testing  # noqa: E402

problems: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        problems.append(message)


class Collector:
    def __init__(self) -> None:
        self.items = []

    def pytest_collection_finish(self, session) -> None:
        self.items.extend(session.items)


def case_rows() -> dict[str, dict]:
    with CASE_TABLE.open(encoding="utf-8", newline="") as stream:
        return {row["Case ID"].strip("[]"): row for row in csv.DictReader(stream)}


def strategy(row: dict) -> str:
    for note in row["Notes"].split(";"):
        key, _, value = note.strip().partition(":")
        if key == "execution_strategy":
            return value.strip()
    return ""


def audit_markers() -> dict:
    collector = Collector()
    code = pytest.main([str(PACKAGE), "--collect-only", "-qq", "-p", "no:cacheprovider", "-o", "addopts=", "--no-header"], plugins=[collector])
    check(code == 0, f"collection exited with {code}")
    rows = case_rows()
    functions: dict[str, set] = defaultdict(set)
    automated = set()
    for item in collector.items:
        nodeid = item.nodeid
        markers = [marker.name for marker in item.iter_markers()]
        ids = [name for name in markers if name.startswith(("FIT-", "DFX-"))]
        check(len(ids) == 1, f"{nodeid}: case id markers {ids}")
        if len(ids) != 1:
            continue
        case_id = ids[0]
        check(case_id in rows, f"{nodeid}: {case_id} is not in the case table")
        if case_id not in rows:
            continue
        row = rows[case_id]
        check("a2a-t-sdk" in markers and "26-winter" in markers, f"{nodeid}: feature or milestone marker missing")
        check([name for name in markers if name in PRIORITIES] == [row["Priority"]], f"{nodeid}: priority markers != {row['Priority']}")
        check([name for name in EXECUTIONS if name in markers] == [strategy(row)], f"{nodeid}: execution markers != {strategy(row)}")
        stack_name = item.callspec.params.get("stack_name") if item.callspec is not None else None
        check(stack_name in ("python", "java"), f"{nodeid}: not parametrized over stack_name ({stack_name})")
        check(stack_name in markers, f"{nodeid}: stack marker {stack_name} missing")
        expected_entry = f"{item.path.relative_to(PACKAGE).as_posix()}::{item.originalname}"
        entry = row["Automated Test"].strip()
        if entry:
            check(entry == expected_entry, f"{case_id}: Automated Test {entry!r} != {expected_entry!r}")
        elif f"{case_id}: Automated Test" not in " ".join(problems):
            problems.append(f"{case_id}: Automated Test column is empty for {expected_entry}")
        automated.add(case_id)
        functions[expected_entry].add(stack_name)
    # every function is parametrized exactly over the stacks its case row names
    for item in collector.items:
        entry = f"{item.path.relative_to(PACKAGE).as_posix()}::{item.originalname}"
        case_id = next(name for name in (marker.name for marker in item.iter_markers()) if name.startswith(("FIT-", "DFX-")))
        profile = set(row_profile(rows[case_id]))
        check(functions[entry] == profile, f"{entry}: stacks {sorted(functions[entry])} != language_profile {sorted(profile)}")
    # rows marked automated must all be collected
    for case_id, row in rows.items():
        if row["Automated Test"].strip() and case_id not in automated:
            problems.append(f"{case_id}: Automated Test {row['Automated Test']!r} is not collected")
    return {"items": len(collector.items), "functions": len(functions), "automated_rows": len(automated), "rows": len(rows)}


def row_profile(row: dict) -> list:
    for note in row["Notes"].split(";"):
        key, _, value = note.strip().partition(":")
        if key == "language_profile":
            return value.strip().split("|")
    return []


def check_helpers() -> None:
    events = [{"kind": "request", "metadata": {}}, {"kind": "message", "metadata": {}}, {"kind": "task", "state": "submitted"},
              {"kind": "status", "state": "working"}, {"kind": "artifact", "name": "a"}, {"kind": "status", "state": "completed"}]
    check(inspect.sequence(events) == ["message", "task:submitted", "status:working", "artifact", "status:completed"], "inspect.sequence")
    check(inspect.states(events) == ["submitted", "working", "completed"], "inspect.states")
    check(len(inspect.agent_events(events)) == 5 and len(inspect.requests(events)) == 1, "inspect.agent_events / requests")
    check(inspect.is_uuid("11111111-1111-4111-8111-111111111111") and not inspect.is_uuid("not-a-uuid"), "inspect.is_uuid")
    check(inspect.is_subsequence(["a", "x", "b", "y", "c"], ["a", "b", "c"]) and not inspect.is_subsequence(["c", "b", "a"], ["a", "b", "c"]), "inspect.is_subsequence")
    check(inspect.headings("## A\n1\n\n## B\n2") == ["A", "B"], "inspect.headings")
    log = '[client] a2a-event: {"message": {"messageId": "m"}}\n[client] a2a-event: {"task": {"status": {"state": "TASK_STATE_SUBMITTED"}}}\n' \
          '[client] a2a-event: {"statusUpdate": {"status": {"state": "TASK_STATE_WORKING"}}}\n[client] webhook-rpc-reply: {"task": {"status": {"state": "TASK_STATE_SUBMITTED"}}}\n' \
          '[client] webhook-event: {"artifactUpdate": {"artifact": {"name": "report"}}}\n[client] stream-completed: events=4 artifacts=1\n'
    check(samples.event_sequence(log) == ["message", "submitted", "working", "artifact"], "samples.event_sequence")
    check(samples.artifact_names(log) == ["report"], "samples.artifact_names")
    sample_env = samples.sample_env_text("sample-py-registry", "sample-py-server")
    check(sample_env.count("\n") == 14 and "A2AT_LLM_API_KEY=\n" in sample_env and "REGISTRY_CENTER_HOST=sample-py-registry\n" in sample_env, "samples.sample_env_text")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "e.env").write_text("# c\nA=1\nB='two x'\n\n", encoding="utf-8")
        check(env.parse_env_file(root / "e.env") == {"A": "1", "B": "two x"}, "env.parse_env_file")
        case = root / "case"
        case.mkdir()
        (case / "x.json").write_text("{}", encoding="utf-8")
        (root / "cwd").mkdir()
        check(paths.locate("x.json", case) == case / "x.json" and paths.output("out/y.json", case) == case / "out" / "y.json", "paths.locate / output")
    check(not stack.port_open(1, timeout=0.2), "stack.port_open on a closed port")
    check(stack.http("GET", "http://127.0.0.1:1/health", timeout=1)[0] == 0, "stack.http on an unreachable service")
    template = "## Task Object\n{{task_object}} (required)\n\nRequirement:\n1. x\n\n## Task Context\n{{task_context}} (optional)\n"
    prompt = "## Task Object\nArea: Region A\n\n## Task Context\n"
    schema = {"type": "object", "properties": {"task_object": {}, "task_context": {}, "task_target": {}}}
    check(stubllm.family_params(prompt, template, schema) == {"task_object": "Area: Region A", "task_context": None, "task_target": None}, "stubllm.family_params")
    negotiation_template = "## Information Negotiation Result\n{{information_negotiation_result}} (required)\n\n## Information Negotiation Result Content\n{{information_negotiation_result_content}} (required)\n"
    negotiation_prompt = "## Information Negotiation Result\nReject\n\n## Information Negotiation Result Content\n1. Reason：Region A is not managed by this client\n"
    negotiation_schema = {"type": "object", "properties": {"conclusion": {}, "items": {}}}
    check(stubllm.negotiation_params(negotiation_prompt, negotiation_template, negotiation_schema)
          == {"conclusion": "Reject", "items": [{"name": "Reason", "value": "Region A is not managed by this client"}]}, "stubllm.negotiation_params")
    check(testing.case("FIT-x", "P0", "smoke").__name__ == "decorate", "testing.case returns a decorator")
    check(testing.PARAMETRIZATIONS["both"][1].values[0] == "java", "testing.BOTH_STACKS")


def check_bootstrap() -> None:
    """The prerequisite builder and the lock file it installs from (nothing is downloaded or built here)."""
    check(bootstrap.version_of("Python 3.13.7") == (3, 13, 7) and bootstrap.version_of('openjdk version "17.0.9"') == (17, 0, 9), "bootstrap.version_of")
    check(bootstrap.version_of("Apache Maven 3.9.6") == (3, 9, 6) and bootstrap.version_of("nothing") is None, "bootstrap.version_of of Maven / garbage")
    with tempfile.TemporaryDirectory() as tmp:
        store = bootstrap.Cache(Path(tmp) / "cache")
        built = store.path("python", "k")
        check(not store.marked(built, "k"), "bootstrap.Cache: unbuilt directory")
        store.mark(built, "k")
        check(store.marked(built, "k") and not store.marked(built, "other"), "bootstrap.Cache: marks the key a directory was built for")
        store.drop(built)
        check(not built.exists(), "bootstrap.Cache.drop")
    git = bootstrap.tool_output(["git", "--version"])
    check(bool(git) and "git version" in git, "git on PATH (the suite clones the SDK repositories)")
    check(bootstrap.CACHE_DIR.name == ".a2at-cache" or os.getenv("A2AT_CACHE_DIR"), "bootstrap.CACHE_DIR default")
    check(bootstrap.MINIMUM_PYTHON == (3, 12) and bootstrap.PYTHON_LOCK.is_file(), "bootstrap.MINIMUM_PYTHON / lock file present")
    lines = [line.strip() for line in bootstrap.PYTHON_LOCK.read_text(encoding="utf-8").splitlines()]
    pins = [line for line in lines if line and not line.startswith("#") and "==" in line and not line.startswith("--hash")]
    check(pins and all(lines[index + 1].startswith("--hash=sha256:") for index, line in enumerate(lines) if line in pins), "python-stack.lock: every pin carries a sha256")
    locked = {line.split("==")[0].split("[")[0] for line in pins}
    direct = [line.strip().split(">")[0].split("<")[0].split("=")[0] for line in (bootstrap.REQUIREMENTS / "python-stack.in").read_text(encoding="utf-8").splitlines()
              if line.strip() and not line.startswith("#")]
    check(all(name in locked for name in direct), f"python-stack.lock covers python-stack.in ({[name for name in direct if name not in locked]})")
    check("a2a-t-sdk" not in locked, "python-stack.lock leaves a2a-t-sdk to its checkout")


def main() -> int:
    stats = audit_markers()
    check_helpers()
    check_bootstrap()
    for problem in problems:
        print("FAIL", problem)
    print(f"{'PASS' if not problems else 'FAIL'}: {stats['items']} items, {stats['functions']} test functions, {stats['automated_rows']} automated rows "
          f"of {stats['rows']} in the case table, helper and bootstrap checks included")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

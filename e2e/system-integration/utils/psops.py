"""PSOP fixtures for the SIT scenarios: templates from ``fixtures/psops/`` shaped per case.

Every PSOP a case saves goes through :func:`unique_name` so that two runs (or two cases) never
share a workflow; the Mock LLM's generation and retrieval tables key on the same marker.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PSOP_FIXTURES = FIXTURES / "psops"

HOST_AGENT = "Host Agent"
HOST_SKILL = "result-aggregation"
CITY1 = "SPN Domain Agent City1"
CITY1_SKILL = "SPN-private-line-service-complain-diagnosis"
CITY2 = "SPN Domain Agent City2"
CITY2_SKILL = "SPN-private-line-service-complain-diagnosis-city2"
MOCKAGENT_SKILL = "stub-responder"

# The catalog prompt exposes the A2A skill *name*, not its id; generation
# templates must therefore carry display names so the Mock LLM can resolve
# them to the catalog's s<N> tokens.
SKILL_DISPLAY_NAMES = {
    MOCKAGENT_SKILL: "Stub responder",
    "result-aggregation": "Result Aggregation",
    "SPN-private-line-service-complain-diagnosis": "SPN专线业务投诉诊断",
    "SPN-private-line-service-complain-diagnosis-city2": "SPN专线业务投诉诊断-City2",
}

# The Host Agent has complaint data only for these two step names.
STEP_CITY1 = "diagnosis_city1"
STEP_CITY2 = "diagnosis_city2"
STEP_MERGE = "merge_analysis"
STEP_CLOSURE = "autonomous_closure"
STEP_HANDOFF = "expert_handoff"

CLOSURE_ALLOW = "The diagnosis resolved the complaint and it can be closed autonomously (route=allow)."
CLOSURE_DENY = "The diagnosis resolved the complaint and it can be closed autonomously (route=deny)."
HANDOFF_ALLOW = "The diagnosis could not resolve the complaint; hand it to a NOC expert (route=allow)."
HANDOFF_DENY = "The diagnosis could not resolve the complaint; hand it to a NOC expert (route=deny)."

# Complaint data the sample Host Agent holds per step (samples/spn_host_agent/content.py).
CITY1_PORT = "P781-珠江新城-PTN7900-23-TPA1EG24-17(cvlan=100)"
CITY2_PORT = "P882-珠江新城-PTN7900-23-TPA1EG24-11(cvlan=200)"
DECLARED_OTHER_HOST = "Transport Workbench Agent"
UNREACHABLE_URL = "http://127.0.0.1:9/"

# Branch PSOP task descriptions (the Host Agent's SelfLoop prompt carries the description, not the step name).
HANDOFF_TASK = "升级至NOC专家：携带全部诊断上下文"
CLOSURE_TASK = "自主闭环：向客户反馈诊断结论与处理建议"
# mockagent workers (openan-demo/mockagent instances) and the S4 branch worker sets.
WORKER_CUSTOMER_CARE = "mockagent_service-assurance-stub"
WORKER_BILLING = "mockagent_fault-diagnosis-stub"
WORKER_CDN = "mockagent_livestream-stub"
WORKER_FAN = "mockagent_wireless-domain-stub"
WORKER_UNREACHABLE = "mockagent_unreachable-stub"
WORKER_UNREGISTERED = "mockagent_not-registered"
BRANCH_A = [WORKER_CUSTOMER_CARE, WORKER_BILLING, WORKER_FAN]
BRANCH_B = [WORKER_CUSTOMER_CARE, WORKER_CDN, WORKER_FAN]
GATEWAY_INSTANCES = ["service-assurance-stub", "fault-diagnosis-stub", "livestream-stub", "wireless-domain-stub"]


def load(fixture: str) -> dict:
    with (PSOP_FIXTURES / f"{fixture}.json").open(encoding="utf-8") as handle:
        return json.load(handle)


def unique_name(psf: str, run_id: str, label: str) -> str:
    return f"sit-{run_id}-{psf}-{label}"[:120]


def with_name(psop: dict, name: str) -> dict:
    psop = copy.deepcopy(psop)
    psop["name"] = name
    return psop


def single_city(step: str, run_id: str, label: str) -> dict:
    """One Task-T step on the city's SPN worker."""
    fixture = "single_city_city1" if step == STEP_CITY1 else "single_city_city2"
    return with_name(load(fixture), unique_name(fixture, run_id, label))


def two_city(run_id: str, label: str, *, city2_agent: str = CITY2, city2_skill: str = CITY2_SKILL) -> dict:
    psop = with_name(load("two_city"), unique_name("two_city", run_id, label))
    city2_step = _step(psop, STEP_CITY2)
    city2_step["subtasks"][0]["agent"] = city2_agent
    city2_step["subtasks"][0]["skill"] = city2_skill
    return psop


def replace_worker(psop: dict, step: str, agent: str, skill: str) -> dict:
    psop = copy.deepcopy(psop)
    task = _step(psop, step)["subtasks"][0]
    task["agent"] = agent
    task["skill"] = skill
    return psop


def declared_host(psop: dict, host: str) -> dict:
    psop = copy.deepcopy(psop)
    psop["workflow_host"] = host
    return psop


def branch(workers: list[str], run_id: str, label: str, *, route: str = "closure") -> dict:
    """The broadband branch PSOP: one subtask per worker, aggregation, closure vs. handoff edges.

    ``route`` picks the edge whose condition carries the Mock LLM's ``route=allow`` marker.
    """
    psop = with_name(load("branch"), unique_name("branch", run_id, label))
    _step(psop, STEP_CITY2)["subtasks"] = [
        {"description": f"{worker} diagnosis", "agent": worker, "skill": MOCKAGENT_SKILL, "status": "pending"}
        for worker in workers
    ]
    edges = {edge["step"]: edge for edge in _step(psop, STEP_MERGE)["next"]}
    if route == "closure":
        edges[STEP_CLOSURE]["condition"], edges[STEP_HANDOFF]["condition"] = CLOSURE_ALLOW, HANDOFF_DENY
    else:
        edges[STEP_CLOSURE]["condition"], edges[STEP_HANDOFF]["condition"] = CLOSURE_DENY, HANDOFF_ALLOW
    return psop


def replace_branch_worker(psop: dict, old: str, new: str) -> dict:
    psop = copy.deepcopy(psop)
    for task in _step(psop, STEP_CITY2)["subtasks"]:
        if task["agent"] == old:
            task["agent"] = new
    return psop


def generation_template(psop: dict, name: str | None = None) -> dict:
    """The PSOP as the Mock LLM's generation table stores it: agent and skill names, no ids/status."""
    template = {"name": name or psop["name"], "description": psop.get("description", ""), "steps": []}
    for step in psop["steps"]:
        template["steps"].append({
            "name": step["name"],
            "type": step["type"],
            "subtasks": [{"description": t.get("description", ""), "agent": t["agent"],
                          "skill": SKILL_DISPLAY_NAMES.get(t["skill"], t["skill"])}
                         for t in step["subtasks"]],
            "next": step.get("next") or [],
            **({"layer": step["layer"]} if step.get("layer") is not None else {}),
            **({"context_from": step["context_from"]} if step.get("context_from") is not None else {}),
        })
    return template


def step_names(psop: dict) -> list[str]:
    return [step["name"] for step in psop["steps"]]


def skills_of(psop: dict, step: str) -> list[str]:
    """Skills of the subtasks of ``step``, in order."""
    return [task.get("skill") for task in _step(psop, step)["subtasks"]]


def agents_of(psop: dict) -> set[str]:
    return {task["agent"] for step in psop["steps"] for task in step["subtasks"]}


def _step(psop: dict, name: str) -> dict:
    for step in psop["steps"]:
        if step["name"] == name:
            return step
    raise KeyError(name)

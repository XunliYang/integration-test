# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Source: docs/plans/26-winter/testcases-orchestration-center.csv
# Covers: [FIT-orchestration-center-sandbox-verify-001 .. 014]
#
# Language profile: python (pytest + httpx). protocol_primitive: none.

from __future__ import annotations

import pytest

from conftest import (
    SandboxHarness,
    cyclic_psop,
    isolated_step_psop,
    linear_psop,
    missing_agent_psop,
    new_id,
    parallel_merge_psop,
    single_step_two_subtasks_psop,
)


# --------------------------------------------------------------------------- #
# Shared helpers (read-only, no cross-case state)
# --------------------------------------------------------------------------- #

def _register_two_agents(h: SandboxHarness, skill_a: str = "skill-a", skill_b: str = "skill-b"):
    """Register agent-a / agent-b and return a cleanup closure."""
    registered = ["agent-a", "agent-b"]
    for name in registered:
        h.deregister_card(name)
    r = h.register_cards([h.card("agent-a", h.org, skill_a), h.card("agent-b", h.org, skill_b)])
    assert r.status_code == 201, r.text

    def cleanup():
        for name in registered:
            h.deregister_card(name)
    return cleanup


def _static_checks(report: dict) -> dict:
    return {c["check_id"]: c for c in report.get("static_checks", [])}


# --------------------------------------------------------------------------- #
# sandbox-verify-001  (P0, smoke)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-001")
@pytest.mark.milestone("26-winter")
def test_run_valid_psop_returns_pass_report(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-001: dry-run a valid PSOP with generated stub agents"""
    wfid = new_id("fit-001")
    cleanup = _register_two_agents(h)
    vid = None
    try:
        # result 1
        assert h.create_workflow(linear_psop(wfid)) == wfid
        # result 2
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 202, r.text
        data = r.json()["data"]
        assert data["status"] == "queued"
        vid = data["verification_id"]
        assert vid
        # result 3
        data = h.poll(vid)
        report = data["report"]
        assert data["status"] == "completed"
        assert report["verdict"] == "pass"
        assert report["mode"] == "sandbox"
        assert report["verification_scope"] == "structure_and_stub_execution"
        assert report["route_policy"] == "always_allow_stub"
        checks = _static_checks(report)
        for check in checks.values():
            assert check["status"] == "pass", f"{check['check_id']}: {check['status']}"
        for required in ("structure.cycle", "structure.reachability", "agents.missing",
                         "agents.task_t_extension"):
            assert required in checks
        assert report["execution_path"] == ["step_1", "step_2"]
        interactions = report["stub_interactions"]
        assert len(interactions) == 2
        for it in interactions:
            assert it["task_state"] == "TASK_STATE_COMPLETED"
            assert it["template_id"] == "generated-card-default"
        assert report["risks"] == []
        assert report["error"] is None
        # result 4
        ev = h.events(vid).json()["data"]
        types = [e["type"] for e in ev]
        for required in ("step_start", "agent_request", "agent_response", "complete"):
            assert required in types
        assert h.delete_verification(vid).json()["data"]["deleted"] == vid
        vid = None
        # result 5
        assert h.delete_workflow(wfid).status_code == 200
        cleanup()
        assert h.list_cards(name="agent-a").json()["agentCards"] == []
        assert h.list_cards(name="agent-b").json()["agentCards"] == []
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-002  (P0, smoke)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P0")
@pytest.mark.execution("smoke")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-002")
@pytest.mark.milestone("26-winter")
def test_parallel_merge_receives_both_upstream_contexts(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-002: dry-run verifies context passed to the merge step"""
    wfid = new_id("fit-002")
    vid = None
    h.deregister_card("agent-a")
    r = h.register_cards([h.card("agent-a", h.org, "skill-a")])
    assert r.status_code == 201, r.text
    try:
        assert h.create_workflow(parallel_merge_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        # result 3
        assert report["verdict"] == "pass"
        path = report["execution_path"]
        assert len(path) == 3
        assert set(path[:2]) == {"diagnose_city1", "diagnose_city2"}
        assert path[2] == "merge"
        merge_trace = [t for t in report["context_trace"] if t["step"] == "merge"]
        assert len(merge_trace) == 1
        assert set(merge_trace[0]["upstream_steps"]) == {"diagnose_city1", "diagnose_city2"}
        assert merge_trace[0]["upstream_result_count"] == 2
        assert len(report["stub_interactions"]) == 2  # SelfLoop merge adds no stub interaction
        # result 4
        assert h.delete_verification(vid).status_code == 200
        vid = None
        assert h.delete_workflow(wfid).status_code == 200
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        h.deregister_card("agent-a")


# --------------------------------------------------------------------------- #
# sandbox-verify-003  (P1, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-003")
@pytest.mark.milestone("26-winter")
def test_cyclic_psop_fails_static_validation(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-003: block the dry-run when the PSOP has a cycle"""
    wfid = new_id("fit-003")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(cyclic_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "fail"
        assert report["error"] is None
        assert report["execution_path"] == []
        assert report["context_trace"] == []
        assert report["stub_interactions"] == []
        assert report["risks"] == ["Static validation failed; Stub execution was not started."]
        cycle = _static_checks(report)["structure.cycle"]
        assert cycle["status"] == "fail"
        assert cycle["affected"]
        assert "Cycle detected" in cycle["detail"]
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-004  (P1, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-004")
@pytest.mark.milestone("26-winter")
def test_stub_error_scenario_reports_failure(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-004: report the stub error scenario as a failed dry-run"""
    wfid = new_id("fit-004")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(linear_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "error")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "fail"
        assert report["scenario"] == "error"
        assert report["execution_path"] == ["step_1"]
        assert report["stub_interactions"][0]["scenario"] == "error"
        assert report["stub_interactions"][0]["task_state"] == "TASK_STATE_FAILED"
        assert report["stub_interactions"][0]["error_code"] == "stub.task_failed"
        assert any("intentional Stub error scenario" in r for r in report["risks"]) or \
            any(r.startswith("Step step_1 failed:") for r in report["risks"])
        assert any("Inspect the first workflow error event" in s for s in report["suggestions"])
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-005  (P1, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-005")
@pytest.mark.milestone("26-winter")
def test_unregistered_task_agent_fails_dry_run(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-005: fail the dry-run when a task agent is unregistered"""
    wfid = new_id("fit-005")
    vid = None
    h.deregister_card("agent-a")
    h.deregister_card("missing-agent")
    r = h.register_cards([h.card("agent-a", h.org, "skill-a")])
    assert r.status_code == 201, r.text
    try:
        assert h.create_workflow(missing_agent_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "fail"
        missing = _static_checks(report)["agents.missing"]
        assert missing["status"] == "fail"
        assert "step_2.subtasks[0].missing-agent" in missing["affected"]
        assert report["execution_path"] == []
        assert report["stub_interactions"] == []
        assert report["risks"] == ["Static validation failed; Stub execution was not started."]
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        h.deregister_card("agent-a")
        h.deregister_card("missing-agent")


# --------------------------------------------------------------------------- #
# sandbox-verify-006  (P1, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-006")
@pytest.mark.milestone("26-winter")
def test_step_scoped_stub_template_applies_to_dry_run(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-006: apply a step-scoped stub template to the dry-run"""
    wfid = new_id("fit-006")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(linear_psop(wfid)) == wfid
        t1 = {"template_id": "T1", "step": "step_1", "subtask_index": 0,
              "response_text": "stub {{step_name}}/{{skill}}"}
        t2 = {"template_id": "T2", "agent": "agent-b", "response_text": "agent-b default"}
        # result 1
        r = h.save_templates(wfid, [t1, t2])
        assert r.status_code == 200, r.text
        assert r.json()["data"]["template_count"] == 2
        # result 2
        saved = h.load_templates(wfid).json()["data"]
        assert len(saved) == 2
        by_id = {t["template_id"]: t for t in saved}
        assert by_id["T1"]["step"] == "step_1"
        assert by_id["T1"]["response_text"] == "stub {{step_name}}/{{skill}}"
        assert by_id["T2"]["agent"] == "agent-b"
        # result 3
        r = h.run_sandbox(wfid, "success", templates=[t1, t2])
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        # result 4
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "pass"
        by_step = {it["step"]: it for it in report["stub_interactions"]}
        assert by_step["step_1"]["template_id"] == "T1"
        assert by_step["step_1"]["response_text"] == "stub step_1/skill-a"
        assert by_step["step_2"]["template_id"] == "T2"
        assert by_step["step_2"]["response_text"] == "agent-b default"
        # result 5
        assert h.delete_verification(vid).status_code == 200
        vid = None
        assert h.save_templates(wfid, []).json()["data"]["template_count"] == 0
        assert h.delete_workflow(wfid).status_code == 200
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.save_templates(wfid, [])
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-007  (P2, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-007")
@pytest.mark.milestone("26-winter")
def test_invalid_stub_template_payloads_rejected(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-007: reject invalid stub template payloads with 400"""
    wfid = new_id("fit-007")
    h.deregister_card("agent-a")
    r = h.register_cards([h.card("agent-a", h.org, "skill-a")])
    assert r.status_code == 201, r.text
    try:
        assert h.create_workflow(single_step_two_subtasks_psop(wfid)) == wfid
        # result 1: extra field forbidden
        r = h.save_templates(wfid, [{"response_text": "ok", "unknown_field": 1}])
        assert r.status_code == 400, r.text
        # result 2: delay_ms out of range
        r = h.save_templates(wfid, [{"response_text": "ok", "delay_ms": 10001}])
        assert r.status_code == 400, r.text
        # result 3: 201 entries rejected
        r = h.save_templates(wfid, [{"response_text": "ok"} for _ in range(201)])
        assert r.status_code == 400, r.text
        # result 4: 200 entries accepted
        r = h.save_templates(wfid, [{"response_text": "ok"} for _ in range(200)])
        assert r.status_code == 200, r.text
        assert r.json()["data"]["template_count"] == 200
        assert len(h.load_templates(wfid).json()["data"]) == 200
    finally:
        h.save_templates(wfid, [])
        h.delete_workflow(wfid)
        h.deregister_card("agent-a")


# --------------------------------------------------------------------------- #
# sandbox-verify-008  (P2, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-008")
@pytest.mark.milestone("26-winter")
def test_unsaved_editor_snapshot_dry_run(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-008: dry-run an unsaved editor PSOP snapshot"""
    wfid = "draft-workflow-001"
    vid = None
    h.deregister_card("agent-a")
    r = h.register_cards([h.card("agent-a", h.org, "skill-a")])
    assert r.status_code == 201, r.text
    try:
        snapshot = {
            "id": wfid, "name": "draft snapshot",
            "steps": [{"name": "step_1",
                       "subtasks": [{"description": "a", "agent": "agent-a", "skill": "skill-a"}],
                       "next": [{"step": "endNode", "condition": ""}]}],
        }
        # result 1
        r = h.run_sandbox(wfid, "success", psop=snapshot)
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        # result 2
        data = h.poll(vid)
        assert data["status"] == "completed"
        assert data["report"]["workflow_id"] == wfid
        assert data["report"]["execution_path"] == ["step_1"]
        # result 3: malformed snapshot (missing name)
        bad = {"id": wfid, "steps": snapshot["steps"]}
        r = h.run_sandbox(wfid, "success", psop=bad)
        assert r.status_code == 400, r.text
        assert "Invalid workflow snapshot" in r.text
        # result 4
        assert h.delete_verification(vid).status_code == 200
        vid = None
        assert h.client.get(f"{h.oc}/rest/v1/orchestrate/workflows/{wfid}",
                            headers=h.oc_headers).status_code == 404
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        h.deregister_card("agent-a")


# --------------------------------------------------------------------------- #
# sandbox-verify-009  (P1, full)  — empty registry (dependency layer)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-009")
@pytest.mark.milestone("26-winter")
def test_empty_registry_lists_empty_collection(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-009: list AgentCards from an empty Registry Center"""
    # result 1
    r = h.list_cards()
    assert r.status_code == 200, r.text
    assert r.json()["agentCards"] == []
    # result 2
    r = h.list_cards(name="it-empty-probe", org="it-org")
    assert r.status_code == 200, r.text
    assert r.json()["agentCards"] == []
    # result 3
    r = h.get_card("it-org", "it-empty-probe")
    assert r.status_code == 200, r.text
    assert r.json()["agentCards"] == []
    # result 4 (no state created)
    assert h.list_cards().json()["agentCards"] == []
    assert h.list_cards(name="it-empty-probe", org="it-org").json()["agentCards"] == []


# --------------------------------------------------------------------------- #
# sandbox-verify-010  (P1, full)  — empty registry (orchestration layer)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-010")
@pytest.mark.milestone("26-winter")
def test_empty_registry_dry_run_rejected_deterministically(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-010: reject a dry-run when no AgentCard is registered"""
    wfid = new_id("fit-010")
    # result 1
    r = h.list_cards()
    assert r.status_code == 200
    assert r.json()["agentCards"] == []
    baseline = h.list_verifications().json().get("data", [])
    baseline_ids = {v.get("verification_id") for v in baseline}
    try:
        assert h.create_workflow(linear_psop(wfid)) == wfid
        # result 2
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 404, r.text
        body = r.json()
        assert body["code"] == 404
        assert body["status"] == "error"
        assert "No available agents found" in body["message"]
        assert body["data"] is None
        # result 3
        after = h.list_verifications().json().get("data", [])
        after_ids = {v.get("verification_id") for v in after}
        assert after_ids == baseline_ids
        # result 4
        assert h.delete_workflow(wfid).status_code == 200
        assert h.list_cards().json()["agentCards"] == []
    finally:
        h.delete_workflow(wfid)


# --------------------------------------------------------------------------- #
# sandbox-verify-011  (P1, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P1")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-011")
@pytest.mark.milestone("26-winter")
def test_isolated_step_warns_but_still_runs(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-011: warn on an isolated PSOP step and still run"""
    wfid = new_id("fit-011")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(isolated_step_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "success")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "warning"
        assert report["error"] is None
        reach = _static_checks(report)["structure.reachability"]
        assert reach["status"] == "warning"
        assert reach["affected"] == ["step_2"]
        assert reach["evidence"] == ["isolated: step_2"]
        assert "Unreachable or isolated steps detected" in reach["detail"]
        for cid, c in _static_checks(report).items():
            if cid != "structure.reachability":
                assert c["status"] == "pass", f"{cid}: {c['status']}"
        assert set(report["execution_path"]) == {"step_1", "step_2"}
        assert len(report["stub_interactions"]) == 2
        for it in report["stub_interactions"]:
            assert it["task_state"] == "TASK_STATE_COMPLETED"
        types = [e["type"] for e in h.events(vid).json()["data"]]
        for required in ("step_start", "agent_request", "agent_response", "complete"):
            assert required in types
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-012  (P2, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-012")
@pytest.mark.milestone("26-winter")
def test_delay_stub_scenario_interaction_fields(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-012: delay scenario fields, no wall-clock assertion"""
    wfid = new_id("fit-012")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(linear_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "delay")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["scenario"] == "delay"
        assert report["verdict"] == "pass"
        assert report["error"] is None
        assert report["execution_path"] == ["step_1", "step_2"]
        assert len(report["stub_interactions"]) == 2
        for it in report["stub_interactions"]:
            assert it["scenario"] == "delay"
            assert it["template_id"] == "generated-card-default"
            assert it["task_state"] == "TASK_STATE_COMPLETED"
            assert it["error_code"] is None
            assert it["negotiation_rounds"] == 0
        types = [e["type"] for e in h.events(vid).json()["data"]]
        assert types.count("agent_request") >= 2
        assert types.count("agent_response") >= 2
        assert "complete" in types
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-013  (P2, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-013")
@pytest.mark.milestone("26-winter")
def test_negotiation_stub_scenario_evidence(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-013: negotiation scenario, deterministic evidence"""
    wfid = new_id("fit-013")
    vid = None
    cleanup = _register_two_agents(h)
    try:
        assert h.create_workflow(linear_psop(wfid)) == wfid
        r = h.run_sandbox(wfid, "negotiation")
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["scenario"] == "negotiation"
        assert report["verdict"] == "pass"
        assert report["error"] is None
        assert len(report["stub_interactions"]) == 2
        for it in report["stub_interactions"]:
            assert it["scenario"] == "negotiation"
            assert it["task_state"] == "TASK_STATE_COMPLETED"
            assert it["negotiation_rounds"] == 1
            assert it["error_code"] is None
            assert it["response_text"].startswith("[Stub Response]")
            assert "scenario: negotiation" in it["response_text"]
        # result 4: filtered event sequence per step
        types = [e["type"] for e in h.events(vid).json()["data"]]
        filtered = [t for t in types if t in ("agent_request", "negotiation_request",
                                              "negotiation_resolved", "agent_response")]
        assert filtered.count("agent_request") == 2
        assert filtered.count("negotiation_request") == 2
        assert filtered.count("negotiation_resolved") == 2
        assert filtered.count("agent_response") == 2
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        cleanup()


# --------------------------------------------------------------------------- #
# sandbox-verify-014  (P2, full)
# --------------------------------------------------------------------------- #

@pytest.mark.feature("orchestration-center")
@pytest.mark.environment("with-workload-cluster")
@pytest.mark.components("orchestration-center,registry-center")
@pytest.mark.priority("P2")
@pytest.mark.execution("full")
@pytest.mark.case_id("FIT-orchestration-center-sandbox-verify-014")
@pytest.mark.milestone("26-winter")
def test_most_specific_template_wins(h: SandboxHarness):
    """FIT-orchestration-center-sandbox-verify-014: select the most specific stub template"""
    wfid = new_id("fit-014")
    vid = None
    h.deregister_card("agent-a")
    r = h.register_cards([h.card("agent-a", h.org, "skill-a")])
    assert r.status_code == 201, r.text
    try:
        assert h.create_workflow(single_step_two_subtasks_psop(wfid)) == wfid
        templates = [
            {"template_id": "tpl-generic", "response_text": "generic"},
            {"template_id": "tpl-cardname", "card_name": "agent-a", "response_text": "cardname"},
            {"template_id": "tpl-agent", "agent": "agent-a", "response_text": "agent-only"},
            {"template_id": "tpl-agent-skill", "agent": "agent-a", "skill": "skill-a",
             "response_text": "agent-skill"},
            {"template_id": "tpl-step-index", "step": "step_1", "subtask_index": 0,
             "response_text": "step-index"},
        ]
        r = h.run_sandbox(wfid, "success", templates=templates)
        assert r.status_code == 202, r.text
        vid = r.json()["data"]["verification_id"]
        data = h.poll(vid)
        report = data["report"]
        assert report["verdict"] == "pass"
        interactions = sorted(report["stub_interactions"], key=lambda it: it["subtask_index"])
        assert len(interactions) == 2
        assert interactions[0]["subtask_index"] == 0
        assert interactions[0]["template_id"] == "tpl-step-index"
        assert interactions[0]["response_text"] == "step-index"
        assert interactions[1]["subtask_index"] == 1
        assert interactions[1]["template_id"] == "tpl-agent-skill"
        assert interactions[1]["response_text"] == "agent-skill"
    finally:
        if vid is not None:
            h.delete_verification(vid)
        h.delete_workflow(wfid)
        h.deregister_card("agent-a")

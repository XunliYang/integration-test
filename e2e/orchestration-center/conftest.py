# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Orchestration Center sandbox-verify e2e harness.
#
# Source: docs/plans/26-winter/testcases-orchestration-center.csv
# Covers: [FIT-orchestration-center-sandbox-verify-001 .. 014]

from __future__ import annotations

import os
import time
import uuid

import httpx
import pytest

TASK_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Task-T/v1"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).rstrip("/")


class SandboxHarness:
    """Thin async-free client over the running orchestration + registry services."""

    def __init__(self, client: httpx.Client, oc_base: str, registry_base: str,
                 oc_headers: dict, registry_headers: dict, org: str) -> None:
        self.client = client
        self.oc = oc_base.rstrip("/")
        self.rc = registry_base.rstrip("/")
        self.oc_headers = oc_headers
        self.registry_headers = registry_headers
        self.org = org

    # ---- registry ----
    @staticmethod
    def card(name: str, org: str, skill: str, extra_extensions: list[str] | None = None) -> dict:
        extensions = [{"uri": TASK_T_URI, "description": "Task-T"}]
        for uri in (extra_extensions or []):
            extensions.append({"uri": uri, "description": uri.rsplit("/", 1)[-1]})
        return {
            "name": name,
            "description": f"FIT fixture agent {name}",
            "version": "1.0.0",
            "defaultInputModes": ["application/json", "text/plain"],
            "defaultOutputModes": ["application/json", "text/plain"],
            "provider": {"organization": org, "url": "https://github.com/project-openan"},
            "skills": [{"id": skill, "name": skill, "description": skill}],
            "capabilities": {"streaming": True, "pushNotifications": False,
                             "extensions": extensions},
            "supportedInterfaces": [
                {"protocolBinding": "HTTP+JSON", "protocolVersion": "1.0.0",
                 "url": f"http://127.0.0.1:9999/{name}"},
            ],
        }

    def deregister_card(self, name: str) -> httpx.Response:
        return self.client.delete(
            f"{self.rc}/rest/v1/registry-center/agent-cards/{self.org}/{name}",
            headers=self.registry_headers)

    def register_cards(self, cards: list[dict]) -> httpx.Response:
        return self.client.post(
            f"{self.rc}/rest/v1/registry-center/agent-cards",
            headers=self.registry_headers, json={"agentCards": cards})

    def list_cards(self, name: str | None = None, org: str | None = None) -> httpx.Response:
        params = {}
        if name:
            params["name"] = name
        if org:
            params["organization"] = org
        return self.client.get(f"{self.rc}/rest/v1/registry-center/agent-cards",
                               headers=self.registry_headers, params=params)

    def get_card(self, org: str, name: str) -> httpx.Response:
        return self.client.get(
            f"{self.rc}/rest/v1/registry-center/agent-cards/{org}/{name}",
            headers=self.registry_headers)

    # ---- orchestration ----
    def create_workflow(self, psop: dict) -> str:
        r = self.client.post(f"{self.oc}/rest/v1/orchestrate/workflows",
                             headers=self.oc_headers, json={"psop": psop})
        r.raise_for_status()
        assert r.status_code == 201, r.text
        return r.json()["data"]["workflow_id"]

    def delete_workflow(self, workflow_id: str) -> httpx.Response:
        return self.client.delete(f"{self.oc}/rest/v1/orchestrate/workflows/{workflow_id}",
                                  headers=self.oc_headers)

    def run_sandbox(self, workflow_id: str, scenario: str = "success",
                    templates: list[dict] | None = None, psop: dict | None = None,
                    lang: str = "en") -> httpx.Response:
        body: dict = {"scenario": scenario, "lang": lang}
        if templates is not None:
            body["templates"] = templates
        if psop is not None:
            body["psop"] = psop
        return self.client.post(f"{self.oc}/rest/v1/orchestrate/sandbox/{workflow_id}/run",
                                headers=self.oc_headers, json=body)

    def verification(self, verification_id: str) -> httpx.Response:
        return self.client.get(
            f"{self.oc}/rest/v1/orchestrate/sandbox/verifications/{verification_id}",
            headers=self.oc_headers)

    def delete_verification(self, verification_id: str) -> httpx.Response:
        return self.client.delete(
            f"{self.oc}/rest/v1/orchestrate/sandbox/verifications/{verification_id}",
            headers=self.oc_headers)

    def list_verifications(self) -> httpx.Response:
        return self.client.get(f"{self.oc}/rest/v1/orchestrate/sandbox/verifications",
                               headers=self.oc_headers)

    def events(self, verification_id: str) -> httpx.Response:
        return self.client.get(
            f"{self.oc}/rest/v1/orchestrate/sandbox/verifications/{verification_id}/events",
            headers=self.oc_headers)

    def save_templates(self, workflow_id: str, templates: list[dict]) -> httpx.Response:
        return self.client.put(
            f"{self.oc}/rest/v1/orchestrate/sandbox/templates/{workflow_id}",
            headers=self.oc_headers, json=templates)

    def load_templates(self, workflow_id: str) -> httpx.Response:
        return self.client.get(
            f"{self.oc}/rest/v1/orchestrate/sandbox/templates/{workflow_id}",
            headers=self.oc_headers)

    def poll(self, verification_id: str, timeout: float = 60.0) -> dict:
        """Poll the verification until it reaches a terminal status (no wall-clock assertion)."""
        deadline = time.monotonic() + timeout
        while True:
            r = self.verification(verification_id)
            assert r.status_code == 200, r.text
            data = r.json()["data"]
            if data.get("status") in ("completed", "failed", "cancelled", "timed_out"):
                return data
            assert time.monotonic() < deadline, f"verification {verification_id} did not finish"
            time.sleep(1)


@pytest.fixture(scope="session")
def http() -> httpx.Client:
    with httpx.Client(timeout=30) as client:
        yield client


@pytest.fixture(scope="session")
def oc_headers(http: httpx.Client) -> dict:
    token = _env("OC_ACCESS_TOKEN")
    if not token:
        r = http.post(f"{_env('OC_BASE_URL', 'http://127.0.0.1:15001')}/rest/v1/orchestrate/auth/login",
                      json={"username": _env("OC_ADMIN_USER", "admin"),
                            "password": _env("OC_ADMIN_PASSWORD")})
        r.raise_for_status()
        set_cookie = r.headers.get("set-cookie", "")
        token = set_cookie.split("session_token=")[1].split(";")[0]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def h(http: httpx.Client, oc_headers: dict) -> SandboxHarness:
    registry_token = _env("REGISTRY_VENDOR_TOKEN") or _env("REGISTRY_ACCESS_TOKEN")
    assert registry_token, "REGISTRY_VENDOR_TOKEN / REGISTRY_ACCESS_TOKEN must be set"
    return SandboxHarness(
        client=http,
        oc_base=_env("OC_BASE_URL", "http://127.0.0.1:15001"),
        registry_base=_env("REGISTRY_BASE_URL", "http://127.0.0.1:15000"),
        oc_headers=oc_headers,
        registry_headers={"Authorization": f"Bearer {registry_token}"},
        org=_env("AGENT_CARD_ORG", "fit-oc-sandbox"),
    )


# ---- PSOP fixtures (shared, read-only) ----

def linear_psop(workflow_id: str, agent_a: str = "agent-a", agent_b: str = "agent-b",
                skill_a: str = "skill-a", skill_b: str = "skill-b") -> dict:
    """Valid two-step linear PSOP: step_1 -> step_2 -> endNode."""
    return {
        "id": workflow_id, "name": "fit linear",
        "steps": [
            {"name": "step_1", "subtasks": [{"description": "do task a", "agent": agent_a, "skill": skill_a}],
             "next": [{"step": "step_2", "condition": ""}]},
            {"name": "step_2", "subtasks": [{"description": "do task b", "agent": agent_b, "skill": skill_b}],
             "next": [{"step": "endNode", "condition": ""}]},
        ],
    }


def parallel_merge_psop(workflow_id: str, agent: str = "agent-a", skill: str = "skill-a") -> dict:
    """Parallel branches diagnose_city1/diagnose_city2 -> SelfLoop merge."""
    return {
        "id": workflow_id, "name": "fit parallel merge",
        "steps": [
            {"name": "diagnose_city1", "subtasks": [{"description": "diagnose city1", "agent": agent, "skill": skill}],
             "next": [{"step": "merge", "condition": ""}]},
            {"name": "diagnose_city2", "subtasks": [{"description": "diagnose city2", "agent": agent, "skill": skill}],
             "next": [{"step": "merge", "condition": ""}]},
            {"name": "merge", "type": "SelfLoop",
             "subtasks": [{"description": "merge results", "agent": agent, "skill": skill}],
             "context_from": ["diagnose_city1", "diagnose_city2"]},
        ],
    }


def cyclic_psop(workflow_id: str) -> dict:
    """step_1 -> step_2 -> step_1 (cycle)."""
    return {
        "id": workflow_id, "name": "fit cyclic",
        "steps": [
            {"name": "step_1", "subtasks": [{"description": "a", "agent": "agent-a", "skill": "skill-a"}],
             "next": [{"step": "step_2", "condition": ""}]},
            {"name": "step_2", "subtasks": [{"description": "b", "agent": "agent-b", "skill": "skill-b"}],
             "next": [{"step": "step_1", "condition": ""}]},
        ],
    }


def missing_agent_psop(workflow_id: str) -> dict:
    """step_1 (agent-a) -> step_2 (missing-agent)."""
    return {
        "id": workflow_id, "name": "fit missing agent",
        "steps": [
            {"name": "step_1", "subtasks": [{"description": "a", "agent": "agent-a", "skill": "skill-a"}],
             "next": [{"step": "step_2", "condition": ""}]},
            {"name": "step_2", "subtasks": [{"description": "b", "agent": "missing-agent", "skill": "skill-unknown"}],
             "next": [{"step": "endNode", "condition": ""}]},
        ],
    }


def isolated_step_psop(workflow_id: str) -> dict:
    """step_1 -> endNode; step_2 declares no next condition at all (isolated)."""
    return {
        "id": workflow_id, "name": "fit isolated step",
        "steps": [
            {"name": "step_1", "subtasks": [{"description": "a", "agent": "agent-a", "skill": "skill-a"}],
             "next": [{"step": "endNode", "condition": ""}]},
            {"name": "step_2", "subtasks": [{"description": "b", "agent": "agent-b", "skill": "skill-b"}],
             "next": None},
        ],
    }


def single_step_two_subtasks_psop(workflow_id: str) -> dict:
    """step_1 with two subtasks both agent-a/skill-a -> endNode."""
    return {
        "id": workflow_id, "name": "fit two subtasks",
        "steps": [
            {"name": "step_1",
             "subtasks": [
                 {"description": "first", "agent": "agent-a", "skill": "skill-a"},
                 {"description": "second", "agent": "agent-a", "skill": "skill-a"},
             ],
             "next": [{"step": "endNode", "condition": ""}]},
        ],
    }


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"
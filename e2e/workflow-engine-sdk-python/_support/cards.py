# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""AgentCard fixtures for the workflow engine SDK suite."""

from __future__ import annotations

import json
from pathlib import Path

from framework.live import required


def load_seed_cards() -> list[dict]:
    """The mockagent seed AgentCards (26 cards, provider.organization=OpenAN-Stub)."""
    data = json.loads(Path(required("MOCKAGENT_SEED_CARDS")).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["agentCards"]


def interface_url(card: dict, protocol_binding: str = "HTTP+JSON") -> str:
    """The URL the card declares for the HTTP+JSON binding."""
    for interface in card.get("supportedInterfaces") or card.get("supported_interfaces") or ():
        if interface.get("protocolBinding") == protocol_binding:
            return interface.get("url", "")
    return ""


def task_t_content(instruction: str, agent_name: str = "") -> object:
    """A deterministic A2A-T Task-T payload, as a host ControlPoint builds it.

    The mockagent instances reject a Task-T request whose metadata lacks
    ``templateUri`` plus the prompt keyed under the template protocol's
    extension URI, so the payload carries both. The default template per
    agent follows the instances' stub-variant bindings.
    """
    from a2a.types import Part
    from workflow_engine import A2ATExtension, MessageContent

    uri = A2ATExtension.TASK_T.uri
    templates = {
        "mockagent_an-l4-ran-agent": "Task-T/network-layer/ran-energy-saving/v1",
        "mockagent_an-l4-service-assurance-agent": "Task-T/network-layer/private-line-complaint/v1",
    }
    template_uri = templates.get(agent_name, "Task-T/network-layer/private-line-complaint/v1")
    return MessageContent(
        parts=(Part(text=instruction),),
        metadata={"templateUri": template_uri, uri: instruction},
        extensions=frozenset({uri}),
    )


TASK_T_URI = (
    "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Task-T/v1"
)


def make_card(name: str, url: str = "http://127.0.0.1:1", *,
              with_interfaces: bool = True,
              declare_task_t: bool = True,
              required_task_t: bool = False) -> dict:
    """A minimal AgentCard dict usable by ``A2ATransport`` and the registry client."""
    capabilities: dict = {"streaming": False}
    if declare_task_t:
        extension = {"uri": TASK_T_URI, "description": "Task-T structured prompts"}
        if required_task_t:
            extension["required"] = True
        capabilities["extensions"] = [extension]
    card: dict = {
        "name": name,
        "description": "FIT AgentCard",
        "version": "1.0.0",
        "capabilities": capabilities,
        "skills": [{
            "id": "analysis-eval",
            "name": "Analysis and Evaluation",
            "description": "FIT skill",
        }],
    }
    if with_interfaces:
        card["supportedInterfaces"] = [{
            "protocolBinding": "HTTP+JSON",
            "protocolVersion": "1.0.0",
            "url": url,
        }]
    return card

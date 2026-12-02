"""Thin wrapper over A2ATClient / A2ATServer: fixture loaders, envelope helpers and evidence logging."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from a2a_t.client.a2at_client import A2ATClient
from a2a_t.core.metadata import MetadataContent, NegotiationContext, NegotiationPerformative
from a2a_t.negotiation.content import enums as negotiation_enums
from a2a_t.negotiation.content import models as negotiation
from a2a_t.server.a2at_server import A2ATServer

from a2at.config import TEMPLATE_URI_KEY, NEGOTIATION_CONTEXT_KEY, NEGOTIATION_TEMPLATES, load_json
from a2at.evidence import EvidenceLog, plain

NEGOTIATION_TYPES = ("information", "target", "feasibility")
ENDING_PERFORMATIVES = ("ACCEPT", "REJECT")


def negotiation_type_of(template_uri: str) -> str:
    for (kind, _phase), uri in NEGOTIATION_TEMPLATES.items():
        if uri == template_uri and kind != "common":
            return kind
    raise ValueError(f"not a typed Negotiation-T template: {template_uri}")


def context_from(data: dict) -> NegotiationContext:
    return NegotiationContext(str(data["id"]), int(data.get("round", 1)), int(data.get("maxRounds", NegotiationContext.DEFAULT_MAX_ROUNDS)),
                             NegotiationPerformative[str(data.get("performative", "PROPOSE")).upper()])


def items(values) -> list[negotiation.NegotiationItem] | None:
    if values is None:
        return None
    return [negotiation.NegotiationItem(str(item["name"]), str(item["value"])) for item in values]


def conclusion_of(value: str):
    return next(member for member in negotiation_enums.NegotiationConclusion if member.value == value)


def propose_data(kind: str, payload: dict, context: NegotiationContext) -> negotiation.NegotiationProposeData:
    if kind == "information":
        body = negotiation.InformationProposeContent(items=items(payload.get("items")) or [], relationship=payload.get("relationship"))
    elif kind == "target":
        body = negotiation.TargetProposeContent(
            target_negotiation_description=payload["target_negotiation_description"],
            intent_understanding=items(payload.get("intent_understanding")),
            alignment_and_clarification=items(payload.get("alignment_and_clarification")),
            request_for_clarification=items(payload.get("request_for_clarification")),
            target_confirm_request=payload.get("target_confirm_request"))
    elif kind == "feasibility":
        body = negotiation.FeasibilityProposeContent(
            feasibility_negotiation_description=payload["feasibility_negotiation_description"],
            action=negotiation_enums.NegotiationAction[payload["action"]],
            contents_to_evaluate=items(payload.get("contents_to_evaluate")),
            infeasibility_details_and_proposal=items(payload.get("infeasibility_details_and_proposal")),
            feasibility_confirm_request=payload.get("feasibility_confirm_request"))
    else:
        raise ValueError(f"unknown negotiation type {kind!r}")
    return negotiation.NegotiationProposeData(context=context, content=body)


def ending_data(kind: str, payload: dict, context: NegotiationContext) -> negotiation.NegotiationEndingData:
    conclusion = conclusion_of(payload["conclusion"])
    if kind == "information":
        body = negotiation.InformationEndingContent(conclusion=conclusion, items=items(payload.get("items")) or [])
    elif kind == "target":
        body = negotiation.TargetEndingContent(conclusion=conclusion, confirmed_intent=payload.get("confirmed_intent"),
                                             failure_reason=payload.get("failure_reason"))
    elif kind == "feasibility":
        body = negotiation.FeasibilityEndingContent(conclusion=conclusion, feasibility_summary=payload.get("feasibility_summary"))
    else:
        raise ValueError(f"unknown negotiation type {kind!r}")
    return negotiation.NegotiationEndingData(context=context, content=body)


def abort_data(payload: dict, context: NegotiationContext) -> negotiation.NegotiationAbortData:
    body = negotiation.NegotiationAbortContent(termination_reason=payload["termination_reason"])
    return negotiation.NegotiationAbortData(context=context, content=body)


def negotiation_fixture(relative: str) -> dict:
    fixture = load_json(relative)
    fixture.setdefault("kind", negotiation_type_of(fixture["template_uri"]))
    return fixture


def envelope(metadata_content: MetadataContent) -> dict:
    return metadata_content.build_metadata_content()


def result_summary(result: Any) -> Any:
    if isinstance(result, MetadataContent):
        return {"template_uri": result.template_uri, "extension_uri": result.extension_uri, "prompt_chars": len(result.prompt_text or "")}
    if hasattr(result, "to_dict"):
        return result.to_dict()
    return plain(result)


class Sdk:
    """Call one facade method and log the call to the evidence log of this role.

    ``A2ATServer`` validates every family and generates Negotiation-T prompts; generation of the Task-T,
    Notification-T and Authorization-T families exists on ``A2ATClient`` alone, so the agent (server role) answers
    those calls through a client facade. The evidence entry names the facade that ran (``facade``).
    """

    def __init__(self, env_path: Path, role: str, log: EvidenceLog | None = None):
        if role not in ("client", "server"):
            raise ValueError("role must be client or server")
        self.role = role
        self.log = log
        self.env_path = env_path
        self.facades = {role: self._build(role)}

    @property
    def facade(self):
        return self.facades[self.role]

    def _build(self, role: str):
        return A2ATClient(env_path=self.env_path) if role == "client" else A2ATServer(env_path=self.env_path)

    def facade_for(self, method: str):
        for role in (self.role, "client" if self.role == "server" else "server"):
            if role not in self.facades:
                self.facades[role] = self._build(role)
            if hasattr(self.facades[role], method):
                return self.facades[role]
        raise AttributeError(f"neither A2ATClient nor A2ATServer has {method}")

    def call(self, method: str, *args, template_uri: str | None = None, context: Any = None, message_id: str | None = None, **kwargs):
        facade = self.facade_for(method)
        try:
            result = getattr(facade, method)(*args, **kwargs)
        except Exception as error:
            if self.log is not None:
                self.log.record(method, template_uri=template_uri, context=context, success=False, error=error, message_id=message_id, facade=type(facade).__name__)
            raise
        if self.log is not None:
            self.log.record(method, template_uri=template_uri, context=context, success=True,
                            result=result_summary(result), message_id=message_id, facade=type(facade).__name__)
        return result

    def generate_negotiation(self, performative: str, data: Any, template_uri: str, message_id: str | None = None) -> MetadataContent:
        method = f"generate_negotiation_{performative.lower()}_prompt_from_data"
        return self.call(method, data, template_uri, template_uri=template_uri, context=getattr(data, "context", None), message_id=message_id)

    def validate_negotiation(self, performative: str, prompt: str, context: NegotiationContext, schema: dict, template_uri: str,
                           message_id: str | None = None):
        method = f"validate_{performative.lower()}_prompt_and_data_filling"
        return self.call(method, prompt, context, schema, template_uri, template_uri=template_uri, context=context, message_id=message_id)


def message_envelope(metadata: dict) -> tuple[str | None, str | None, dict | None]:
    extension_uri = next((key for key in metadata if key.startswith("https://projects.tmforum.org/a2aproject/telecommunication/extensions/")), None)
    return extension_uri, metadata.get(TEMPLATE_URI_KEY), metadata.get(NEGOTIATION_CONTEXT_KEY)

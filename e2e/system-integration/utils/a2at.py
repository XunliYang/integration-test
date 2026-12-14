"""a2a-t SDK helpers for the test process: A2A-T content built the same way the sample agents build it.

The SDK reads its configuration only from a ``.env`` file passed to the constructor, so this
module writes a temporary one that points the SDK's LLM at the Mock LLM; slot extraction for
``*_from_data_with_schema`` then becomes a deterministic Mock LLM echo. Negotiation replies use the
deterministic ``*_from_data`` generators (no LLM).
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from a2a_t.client import A2ATClient
from a2a_t.core.metadata import NegotiationContext, NegotiationPerformative
from a2a_t.core.standard_templates import (
    AUTHORIZATION_POLICY_MANAGEMENT_URI,
    INFORMATION_NEGOTIATION_ACCEPT_REJECT_URI,
    PRIVATE_LINE_COMPLAINT_URI,
    SERVICE_RECOVERY_URI,
)
from a2a_t.negotiation.content import (
    InformationEndingContent,
    NegotiationConclusion,
    NegotiationEndingData,
    NegotiationItem,
)
from utils.a2a import build_request

RAN_ENERGY_SAVING_URI = "Task-T/network-layer/ran-energy-saving/v1"
INFORMATION_PROPOSE_URI = "Negotiation-T/information-negotiation/propose/v1"


class A2atError(RuntimeError):
    """A2A-T content generation failed."""


class A2atContent:
    """Content builder with one ``A2ATClient`` configured for the Mock LLM."""

    def __init__(self, mock_llm_url: str, *, language: str = "zh-CN"):
        if not mock_llm_url:
            raise A2atError("MOCK_LLM_URL is not set; the a2a-t SDK needs the Mock LLM for slot extraction")
        self.env_path = Path(tempfile.mkdtemp(prefix="sit-a2at-")) / ".env"
        self.env_path.write_text(
            "# written by e2e/system-integration/utils/a2at.py\n"
            "A2AT_LLM_PROVIDER=openai\n"
            "A2AT_LLM_MODEL=mock\n"
            "A2AT_LLM_API_KEY=mock-key\n"
            f"A2AT_LLM_BASE_URL={mock_llm_url.rstrip('/')}/v1\n"
            "A2AT_LLM_TIMEOUT_SECONDS=60\n"
            "A2AT_LLM_MAX_ATTEMPTS=1\n"
            f"A2AT_LANGUAGE={language}\n"
            "A2AT_PROMPT_SOURCE_TYPE=packaged\n",
            encoding="utf-8",
        )
        try:
            self.client = A2ATClient(env_path=self.env_path)
        except Exception as exc:  # noqa: BLE001 - configuration problem, reported to the test
            raise A2atError(f"A2ATClient construction failed: {exc}") from exc

    # ---- generation (slot extraction answered by the Mock LLM) ----------

    def task_prompt(self, data: dict, schema: dict, template_uri: str = PRIVATE_LINE_COMPLAINT_URI):
        return self.client.generate_task_prompt_from_data_with_schema(data, schema, template_uri)

    def auth_prompt(self, data: dict, schema: dict):
        return self.client.generate_auth_prompt_from_data_with_schema(data, schema, AUTHORIZATION_POLICY_MANAGEMENT_URI)

    def notification_prompt(self, data: dict, schema: dict):
        return self.client.generate_notification_prompt_from_data_with_schema(data, schema, SERVICE_RECOVERY_URI)

    # ---- negotiation replies (deterministic, no LLM) ----------------------

    def accept(self, context: dict, items: dict[str, str]):
        return self.client.generate_negotiation_accept_prompt_from_data(
            NegotiationEndingData(
                context=context_of(context).with_performative(NegotiationPerformative.ACCEPT),
                content=InformationEndingContent(conclusion=NegotiationConclusion.ACCEPT,
                                                 items=[NegotiationItem(name, value) for name, value in items.items()]),
            ),
            INFORMATION_NEGOTIATION_ACCEPT_REJECT_URI,
        )

    def reject(self, context: dict, items: dict[str, str] | None = None):
        """REJECT reply; ``items`` optionally carries the reason as named information items."""
        return self.client.generate_negotiation_reject_prompt_from_data(
            NegotiationEndingData(
                context=context_of(context).with_performative(NegotiationPerformative.REJECT),
                content=InformationEndingContent(conclusion=NegotiationConclusion.REJECT,
                                                 items=[NegotiationItem(name, value) for name, value in (items or {}).items()]),
            ),
            INFORMATION_NEGOTIATION_ACCEPT_REJECT_URI,
        )


def context_of(metadata_context: dict) -> NegotiationContext:
    """``NegotiationContext`` from the ``negotiationContext`` map of a status message."""
    return NegotiationContext(
        id=str(metadata_context["id"]),
        round=int(metadata_context["round"]),
        max_rounds=int(metadata_context["maxRounds"]),
        performative=NegotiationPerformative(str(metadata_context["performative"]).upper()),
    )


def request_for(content, *, text: str, task_id: str | None = None, context_id: str | None = None):
    """``SendMessageRequest`` carrying generated A2A-T content under its extension URI."""
    return build_request(text=text, task_id=task_id, context_id=context_id,
                         metadata=content.build_metadata_content(), extensions=[content.template_uri])


def proposal_of(status_message: dict) -> tuple[dict, str, str]:
    """``(negotiationContext, proposal prompt, templateUri)`` of a worker's PROPOSE status message."""
    metadata = dict(status_message.get("metadata") or {})
    context = metadata.get("negotiationContext")
    prompt = metadata.get("https://projects.tmforum.org/a2aproject/telecommunication/extensions/Negotiation-T/v1")
    template = metadata.get("templateUri")
    assert isinstance(context, dict), f"proposal carries no negotiationContext: {metadata!r:.300}"
    assert isinstance(prompt, str) and prompt.strip(), "proposal carries no Negotiation-T prompt"
    return context, prompt, str(template)


def cleanup_env(builder: A2atContent) -> None:
    try:
        builder.env_path.unlink(missing_ok=True)
        builder.env_path.parent.rmdir()
    except OSError:  # pragma: no cover - best effort
        pass

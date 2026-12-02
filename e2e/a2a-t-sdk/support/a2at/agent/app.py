"""Reference agent application: the A2A REST binding plus the harness control endpoints."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
from pathlib import Path

import uvicorn
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_rest_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.types import AgentCard
from dotenv import dotenv_values
from google.protobuf.json_format import ParseDict
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from a2at.agent.flow import ReferenceAgent, agent_card_payload, negotiation_template
from a2at.config import DEFAULT_TEMPLATES, EXTENSION_URIS, FAMILY_METHODS, NEGOTIATION_CONTEXT_KEY, TEMPLATE_URI_KEY
from a2at.evidence import EvidenceLog, error_payload, plain
from a2at.sdkfacade import Sdk, context_from, load_json

DEFAULTS = {"A2AT_LANGUAGE": "en-US", "A2AT_PROMPT_SOURCE_TYPE": "packaged", "A2AT_INPUT_TEXT_MAX_CHARS": "16384", "A2AT_LLM_MAX_ATTEMPTS": "3", "A2AT_LLM_SSL_VERIFY": "true", "A2AT_LLM_DETAIL_LOG_ENABLED": "false"}


class ReferenceExecutor(AgentExecutor):
    def __init__(self, agent: ReferenceAgent):
        self.agent = agent

    async def execute(self, context, event_queue) -> None:
        await self.agent.handle(context, event_queue)

    async def cancel(self, context, event_queue) -> None:
        return None


def build_app(agent: ReferenceAgent, env_path: Path, stack: str, advertise: tuple[str, int]) -> Starlette:
    card = ParseDict(agent_card_payload(stack, *advertise), AgentCard())
    handler = DefaultRequestHandler(agent_executor=ReferenceExecutor(agent), task_store=InMemoryTaskStore(), agent_card=card)

    async def body(request: Request) -> dict:
        raw = await request.body()
        return json.loads(raw) if raw else {}

    async def validate(request: Request) -> JSONResponse:
        payload = await body(request)
        envelope = payload.get("envelope") or {}
        try:
            if EXTENSION_URIS["Negotiation-T"] in envelope:
                negotiation_context = envelope.get(NEGOTIATION_CONTEXT_KEY) or payload.get("negotiationContext") or {}
                performative = str(payload.get("performative") or negotiation_context.get("performative", "PROPOSE")).upper()
                context = context_from(negotiation_context)
                template_uri = payload.get("templateUri") or envelope.get(TEMPLATE_URI_KEY) or negotiation_template(agent.scenario.get("type", "information"), performative)
                result = agent.sdk.validate_negotiation(performative, envelope[EXTENSION_URIS["Negotiation-T"]], context,
                                                       payload.get("schema") or agent.schemas.get(template_uri) or {"type": "object"}, template_uri)
            else:
                family = next(name for name, uri in EXTENSION_URIS.items() if uri in envelope)
                template_uri = payload.get("templateUri") or envelope.get(TEMPLATE_URI_KEY) or DEFAULT_TEMPLATES[family]
                schema = payload.get("schema") or agent.schemas.get(template_uri) or {"type": "object"}
                result = agent.sdk.call(FAMILY_METHODS[family], envelope[EXTENSION_URIS[family]], schema, template_uri, template_uri=template_uri)
            return JSONResponse({"success": True, "data": plain(result.data), "context": plain(result.context)})
        except Exception as error:
            return JSONResponse({"success": False, "code": getattr(error, "code_str", None) or type(error).__name__, "error": error_payload(error)}, status_code=422)

    async def check(request: Request) -> JSONResponse:
        payload = await body(request)
        result = agent.sdk.call("check_task_prompt", processed_prompt_text=payload["text"])
        return JSONResponse({"success": result.success, "failure": plain(result.failure), "result": result.to_dict() if hasattr(result, "to_dict") else plain(result)})

    async def config(request: Request) -> JSONResponse:
        values = {**DEFAULTS, **{k: v for k, v in dotenv_values(env_path).items() if k.startswith("A2AT_")}}
        try:
            sdk_version = importlib.metadata.version("a2a-t-sdk")
        except importlib.metadata.PackageNotFoundError:
            sdk_version = "unknown"
        return JSONResponse({"stack": stack, "sdk_version": sdk_version, "a2a_sdk_version": importlib.metadata.version("a2a-sdk"),
                            "python_version": platform.python_version(), "config": values})

    async def approval(request: Request) -> JSONResponse:
        payload = await body(request)
        if payload.get("decision") != "approve":
            return JSONResponse({"approved": None, "reason": "only approve is supported"}, status_code=400)
        decision = agent.approve(payload.get("context_id"))
        if decision is None:
            return JSONResponse({"approved": None, "reason": "no pending authorization"}, status_code=409)
        return JSONResponse({"approved": decision})

    async def scenario(request: Request) -> JSONResponse:
        payload = await body(request)
        name = payload["scenario"]
        agent.load_scenario(load_json(f"scenario/{name}.json"))
        agent.log.reset()
        return JSONResponse({"scenario": name, "flow": agent.scenario.get("flow", "none")})

    async def evidence(request: Request) -> JSONResponse:
        return JSONResponse({"entries": agent.log.entries()})

    async def state(request: Request) -> JSONResponse:
        return JSONResponse({"states": agent.states, "pending": agent.pending})

    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    control = [Route("/validate", validate, methods=["POST"]), Route("/check", check, methods=["POST"]),
               Route("/__config", config, methods=["GET"]), Route("/__approval", approval, methods=["POST"]),
               Route("/__scenario", scenario, methods=["POST"]), Route("/__evidence", evidence, methods=["GET"]),
               Route("/__state", state, methods=["GET"]), Route("/healthz", health, methods=["GET"])]
    app = Starlette(routes=control + list(create_agent_card_routes(card)) + list(create_rest_routes(handler)))
    app.state.agent = agent
    app.state.request_handler = handler
    return app


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="a2a-t-sdk reference agent")
    parser.add_argument("--host", default=os.getenv("A2AT_AGENT_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("A2AT_AGENT_PORT", "8080")))
    parser.add_argument("--stack", default=os.getenv("A2AT_STACK", "python"))
    parser.add_argument("--scenario", default=os.getenv("A2AT_SCENARIO", "validate-only"))
    parser.add_argument("--env-path", type=Path, default=Path(os.getenv("A2AT_SDK_ENV", "/run/a2at.env")))
    parser.add_argument("--evidence", type=Path, default=Path(os.getenv("A2AT_EVIDENCE_FILE", "/evidence/agent.jsonl")))
    parser.add_argument("--advertise-host", default=os.getenv("A2AT_AGENT_ADVERTISE_HOST"))
    args = parser.parse_args(argv)
    advertise = (args.advertise_host or (f"a2at-agent-{args.stack}" if args.host == "0.0.0.0" else "127.0.0.1"), args.port)
    evidence = EvidenceLog(args.evidence, "agent")
    evidence.reset()
    sdk = Sdk(args.env_path, "server", evidence)
    agent = ReferenceAgent(sdk, load_json(f"scenario/{args.scenario}.json"), evidence, args.stack)
    app = build_app(agent, args.env_path, args.stack, advertise)
    print(f"reference-agent stack={args.stack} scenario={args.scenario} listening on {args.host}:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

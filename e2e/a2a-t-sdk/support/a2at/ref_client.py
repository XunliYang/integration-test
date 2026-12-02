"""Reference client (a2at-ref-client): drives the SDK client facade and the A2A REST binding exactly as the case steps say.

Modes:
  stream     one negotiation / authorization / notification conversation with the reference agent
  generate   prompts and envelopes from fixture data, from text, from a matrix, or the catalogue of the SDK
  validate   peer validation of envelopes through the ``/validate`` endpoint of the agent
  check      server compliance check of a prompt text through the ``/check`` endpoint of the agent
  fetch      save the JSON body of a GET request (a registered agent card) and exit 3 on another status
  tamper     an envelope whose prompt text differs from the generated one by one replacement

The evidence of every facade call is appended to ``client.jsonl`` of the case directory.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import sys
import uuid
from pathlib import Path

import httpx
from a2a.client.client import Client, ClientCallContext, ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.types import AgentCard, Role, SendMessageRequest
from a2a.utils.constants import TransportProtocol
from google.protobuf.json_format import MessageToDict, ParseDict

from a2at.config import (DEFAULT_TEMPLATES, EXTENSION_URIS, FLOW_FAMILY, NEGOTIATION_CONTEXT_KEY, TEMPLATE_URI_KEY,
                         agent_card_url, sdk_env_text)
from a2at.evidence import EvidenceLog, plain
from a2at.paths import default_case_dir, dump, is_directory, locate, output, read_text, sdk_resources
from a2at.sdkfacade import (Sdk, abort_data, context_from, ending_data, envelope, load_json, negotiation_type_of,
                            propose_data)

MAX_ROUNDS = 8
NEGOTIATION = EXTENSION_URIS["Negotiation-T"]
TEXT_METHODS = {"Task-T": "generate_task_prompt_from_text", "Notification-T": "generate_notification_prompt_from_text",
                "Authorization-T": "generate_auth_prompt_from_text"}
DATA_METHODS = {"Task-T": "generate_task_prompt_from_data_with_schema",
                "Notification-T": "generate_notification_prompt_from_data_with_schema",
                "Authorization-T": "generate_auth_prompt_from_data_with_schema"}


class _HttpxLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return "HTTP Request:" not in record.getMessage()


def setup_logging(case_dir: Path) -> None:
    handler = logging.FileHandler(case_dir / "client.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(_HttpxLogFilter())
    for name in ("a2at", "a2a_t"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.DEBUG)
        logger.addHandler(handler)
    logging.getLogger("a2a").setLevel(logging.WARNING)


def family_of(template_uri: str) -> str:
    return next(name for name, uri in EXTENSION_URIS.items() if template_uri.startswith(name + "/"))


def load_family_fixture(relative: str) -> dict:
    fixture = load_json(relative)
    return {**fixture, "family": family_of(fixture["template_uri"])}


def prompt_from_data(sdk: Sdk, family: str, data: dict, schema: dict, template_uri: str, message_id: str | None = None) -> tuple[str, str]:
    built = envelope(sdk.call(DATA_METHODS[family], data, schema, template_uri, template_uri=template_uri, message_id=message_id))
    return built[EXTENSION_URIS[family]], built[TEMPLATE_URI_KEY]


def prompt_from_text(sdk: Sdk, family: str, text: str, template_uri: str, message_id: str | None = None) -> tuple[str, str]:
    built = envelope(sdk.call(TEXT_METHODS[family], text, template_uri, template_uri=template_uri, message_id=message_id))
    return built[EXTENSION_URIS[family]], built[TEMPLATE_URI_KEY] or template_uri


def negotiation_data(kind: str, performative: str, content: dict, context) -> object:
    if performative == "PROPOSE":
        return propose_data(kind, content, context)
    if performative == "ABORT":
        return abort_data(content, context)
    return ending_data(kind, content, context)


def render_entry(sdk: Sdk, entry: dict, message_id: str | None = None) -> dict:
    """Render one negotiation entry (type, performative, template, content, context) into its envelope.

    The performative carried in the entry context is passed to the SDK unchanged: the generator is expected to take the
    performative from the addressed template.
    """
    performative = entry["performative"].upper()
    context = context_from({**entry.get("context", {}), "performative": entry.get("context", {}).get("performative", performative)})
    content = entry["content"] if isinstance(entry["content"], dict) else load_json(entry["content"])["content"]
    return envelope(sdk.generate_negotiation(performative, negotiation_data(entry["kind"], performative, content, context),
                                             entry["template_uri"], message_id))


def load_entries(source: Path) -> list[dict]:
    if source.is_dir():
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(source.glob("*.json"))]
    document = json.loads(source.read_text(encoding="utf-8"))
    return document if isinstance(document, list) else [document]


def members(directory: Path) -> list[Path]:
    """Fixtures to render of a directory: those named by its ``expected.json`` when there is one, every other JSON file otherwise."""
    expected = directory / "expected.json"
    if expected.is_file():
        return [directory / f"{name}.json" for name in json.loads(expected.read_text(encoding="utf-8"))]
    return sorted(path for path in directory.glob("*.json") if path.name not in ("expected.json", "matrix.json"))


def normalize(response, headers: dict | None = None) -> dict:
    payload = MessageToDict(response)
    event = {"direction": "agent->client", "headers": headers or {}}
    if "message" in payload:
        message = payload["message"]
        event.update({"kind": "message", "message_id": message.get("messageId"), "context_id": message.get("contextId"),
                      "task_id": message.get("taskId"),
                      "text": "".join(part.get("text", "") for part in message.get("parts", [])) or None,
                      "metadata": message.get("metadata", {})})
    elif "task" in payload:
        task = payload["task"]
        status = task.get("status", {})
        event.update({"kind": "task", "task_id": task.get("id"), "context_id": task.get("contextId"),
                      "state": state_name(status.get("state")), "status_text": status_message(status),
                      "artifacts": [plain(artifact) for artifact in task.get("artifacts", [])]})
    elif "statusUpdate" in payload:
        update = payload["statusUpdate"]
        status = update.get("status", {})
        event.update({"kind": "status", "task_id": update.get("taskId"), "context_id": update.get("contextId"),
                      "state": state_name(status.get("state")), "status_text": status_message(status)})
    elif "artifactUpdate" in payload:
        update = payload["artifactUpdate"]
        artifact = update.get("artifact", {})
        event.update({"kind": "artifact", "task_id": update.get("taskId"), "context_id": update.get("contextId"),
                      "name": artifact.get("name"), "metadata": artifact.get("metadata", {}),
                      "text": "".join(part.get("text", "") for part in artifact.get("parts", []))})
    else:
        event.update({"kind": "other", "payload": payload})
    return event


def state_name(state: str | None) -> str | None:
    return re.sub(r"^TASK_STATE_", "", state or "").lower() or None


def status_message(status: dict) -> str | None:
    message = status.get("message", {})
    return "".join(part.get("text", "") for part in message.get("parts", [])) or None


def request_event(request: SendMessageRequest, extensions: list[str]) -> dict:
    message = MessageToDict(request.message)
    return {"kind": "request", "direction": "client->agent", "message_id": message.get("messageId"),
            "context_id": message.get("contextId"), "task_id": message.get("taskId"),
            "headers": {"A2A-Extensions": ",".join(extensions)} if extensions else {},
            "text": "".join(part.get("text", "") for part in message.get("parts", [])) or None,
            "metadata": message.get("metadata", {})}


class ReferenceClient:
    def __init__(self, card_url: str, sdk: Sdk, events_path: Path):
        self.sdk = sdk
        self.events_path = events_path
        self.events: list[dict] = []
        self.httpx = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(600.0, connect=30.0))
        self.last_headers: dict = {}
        self.httpx.event_hooks["response"] = [self._capture_headers]
        card_dict = httpx.get(card_url, trust_env=False, timeout=60).json()
        self.card = ParseDict(card_dict, AgentCard())
        config = ClientConfig(httpx_client=self.httpx, supported_protocol_bindings=[TransportProtocol.HTTP_JSON], use_client_preference=True)
        self.client: Client = ClientFactory(config).create(self.card)

    async def _capture_headers(self, response: httpx.Response) -> None:
        self.last_headers = {key.lower(): value for key, value in response.headers.items()}

    def record(self, event: dict) -> None:
        self.events.append(event)
        with self.events_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    def message(self, context_id: str | None = None, task_id: str | None = None) -> SendMessageRequest:
        request = SendMessageRequest()
        request.message.message_id = str(uuid.uuid4())
        request.message.role = Role.ROLE_USER
        request.message.parts.add().text = "run the reference task"
        if context_id:
            request.message.context_id = context_id
        if task_id:
            request.message.task_id = task_id
        return request

    def carry(self, request: SendMessageRequest, family: str, prompt: str, template_uri: str) -> None:
        request.message.metadata[EXTENSION_URIS[family]] = prompt
        request.message.metadata[TEMPLATE_URI_KEY] = template_uri

    def carry_envelope(self, request: SendMessageRequest, built: dict) -> None:
        for key, value in built.items():
            request.message.metadata[key] = value

    async def send(self, request: SendMessageRequest, extensions: list[str]) -> list[dict]:
        """Send one message with the ``A2A-Extensions`` header and return the events of its answer."""
        context = ClientCallContext(service_parameters={"A2A-Extensions": ",".join(extensions)} if extensions else {})
        self.record(request_event(request, extensions))
        self.last_headers = {}
        async for response in self.client.send_message(request, context=context):
            self.record(normalize(response, self.last_headers))
        return self.events

    async def close(self) -> None:
        await self.httpx.aclose()


# ---- stream flow -----------------------------------------------------------------

def negotiation_fixture(performative: str, relative: str) -> dict:
    fixture = load_family_fixture(relative)
    if performative == "ABORT":
        fixture["template_uri"] = "Negotiation-T/common/abort/v1"
    return fixture


def client_negotiation_envelope(sdk: Sdk, performative: str, fixture: dict, negotiation_context: dict, message_id: str) -> dict:
    kind = negotiation_type_of(fixture["template_uri"]) if performative != "ABORT" else "information"
    data = negotiation_data(kind, performative, fixture["content"], context_from(negotiation_context))
    return envelope(sdk.generate_negotiation(performative, data, fixture["template_uri"], message_id))


def latest_propose(events: list[dict]) -> dict | None:
    for event in reversed(events):
        metadata = event.get("metadata") or {}
        context = metadata.get(NEGOTIATION_CONTEXT_KEY) or {}
        if event.get("kind") == "message" and NEGOTIATION in metadata and str(context.get("performative", "")).upper() == "PROPOSE":
            return event
    return None


def agent_text_events(events: list[dict]) -> list[str]:
    return [event["text"] for event in events if event.get("kind") == "message" and event.get("text")]


def latest_task_id(events: list[dict]) -> str | None:
    return next((event.get("task_id") for event in reversed(events) if event.get("task_id") and event.get("kind") != "request"), None)


async def stream_flow(client: ReferenceClient, args) -> int:
    message_id = str(uuid.uuid4())
    request = client.message()
    extensions: set[str] = set()
    flow = args.flow or "negotiation"
    family = family_of(load_json(args.request)["template_uri"]) if args.request else FLOW_FAMILY[flow]
    # Without --request the opening prompt comes from text; it takes the template of the fixture of the second message.
    fixture = load_json(args.request) if args.request else {"template_uri": load_json(args.then_data)["template_uri"] if args.then_data else DEFAULT_TEMPLATES[family]}
    if args.request or args.from_text:
        if args.from_text:
            prompt, template_uri = prompt_from_text(client.sdk, family, read_text(locate(args.from_text, args.case_dir)),
                                                    fixture["template_uri"], message_id)
        else:
            prompt, template_uri = prompt_from_data(client.sdk, family, fixture["data"], fixture.get("schema", {"type": "object"}),
                                                    fixture["template_uri"], message_id)
        client.carry(request, family, prompt, template_uri)
        extensions.add(EXTENSION_URIS[family])
    if args.authz:
        authz = load_json(args.authz)
        client.carry(request, "Authorization-T", *prompt_from_data(client.sdk, "Authorization-T", authz["data"], authz.get("schema", {"type": "object"}),
                                                                     authz["template_uri"], message_id))
        extensions.add(EXTENSION_URIS["Authorization-T"])
    if args.with_negotiation:
        first = client_negotiation_envelope(client.sdk, "PROPOSE", load_family_fixture(args.with_negotiation),
                                            {"id": str(uuid.uuid4()), "round": 1, "maxRounds": 5, "performative": "PROPOSE"}, message_id)
        client.carry_envelope(request, first)
        extensions.add(NEGOTIATION)
    events = await client.send(request, sorted(extensions))
    follow_up_sent = second_sent = False
    rounds = 0
    while True:
        propose = latest_propose(events)
        texts = agent_text_events(events)
        if flow == "authorization":
            # The requester completes the task once the authorizer has approved; a denial ends the conversation.
            if any("approved" in text for text in texts) and not follow_up_sent:
                follow = client.message(context_id=events[-1].get("context_id"), task_id=latest_task_id(events))
                client.carry(follow, "Task-T", *prompt_from_data(client.sdk, "Task-T", fixture["data"], fixture.get("schema", {"type": "object"}),
                                                                 fixture["template_uri"], str(uuid.uuid4())))
                follow_up_sent = True
                events = await client.send(follow, [EXTENSION_URIS["Task-T"]])
                continue
            return 0
        if flow == "notification" and args.then_data and not second_sent:
            second = load_json(args.then_data)
            follow = client.message(context_id=events[-1].get("context_id"), task_id=latest_task_id(events))
            client.carry(follow, family_of(second["template_uri"]), *prompt_from_data(client.sdk, family_of(second["template_uri"]), second["data"],
                                                                                        second["schema"], second["template_uri"], str(uuid.uuid4())))
            second_sent = True
            events = await client.send(follow, [EXTENSION_URIS[family_of(second["template_uri"])]])
            continue
        if propose and rounds < MAX_ROUNDS and (args.decision or args.answer_raw):
            rounds += 1
            follow = client.message(context_id=propose.get("context_id"))
            follow_extensions = [NEGOTIATION]
            if family == "Task-T" and (args.request or args.from_text):
                follow_prompt = (prompt_from_text(client.sdk, "Task-T", read_text(locate(args.from_text, args.case_dir)), fixture["template_uri"], str(uuid.uuid4()))
                                 if args.from_text else prompt_from_data(client.sdk, "Task-T", fixture["data"], fixture.get("schema", {"type": "object"}), fixture["template_uri"], str(uuid.uuid4())))
                client.carry(follow, "Task-T", *follow_prompt)
                follow_extensions.append(EXTENSION_URIS["Task-T"])
            if args.answer_raw:
                client.carry_envelope(follow, json.loads(locate(args.answer_raw, args.case_dir).read_text(encoding="utf-8")))
                await client.send(follow, sorted(follow_extensions))
                return 0
            performative = args.performative or "ACCEPT"
            context = dict(propose["metadata"][NEGOTIATION_CONTEXT_KEY])
            answer_context = {**context, "performative": performative}
            if performative == "PROPOSE":
                answer_context["round"] = int(context.get("round", 1)) + 1
            client.carry_envelope(follow, client_negotiation_envelope(client.sdk, performative, negotiation_fixture(performative, args.decision),
                                                                      answer_context, str(uuid.uuid4())))
            events = await client.send(follow, sorted(follow_extensions))
            if performative == "PROPOSE":
                continue
        if args.until_artifacts and sum(1 for event in events if event.get("kind") == "artifact") < args.until_artifacts:
            print(f"only {sum(1 for event in events if event.get('kind') == 'artifact')} artifact updates, {args.until_artifacts} expected")
            return 3
        return 0


# ---- generate --------------------------------------------------------------------

class Output:
    """``--out`` of the generate modes: a directory takes one file per item; a file takes the items themselves (one item) or one document keyed by item."""

    def __init__(self, value: str, case_dir: Path):
        self.value = value
        self.path = output(value, case_dir)
        self.directory = is_directory(value, self.path)
        self.items: dict[str, dict] = {}

    def add(self, name: str, document: dict) -> None:
        self.items[name] = document
        if self.directory:
            dump(self.path / f"{name}.json", document)

    def finish(self) -> None:
        if self.directory:
            return
        names = list(self.items)
        dump(self.path, self.items[names[0]] if len(names) == 1 else self.items)


def generate(sdk: Sdk, args) -> None:
    result = Output(args.out, args.case_dir)
    if args.catalog:
        result.add("catalog", catalog(args.language))
        return result.finish()
    if args.recognize:
        source = locate(args.recognize, args.case_dir)
        for path in (sorted(source.glob("*.txt")) if source.is_dir() else [source]):
            outcome = sdk.call("generate_task_prompt", read_text(path))
            result.add(path.stem, {"success": outcome.success, **plain(outcome)})
        return result.finish()
    if args.matrix:
        source = locate(args.matrix, args.case_dir)
        for index, entry in enumerate(load_entries(source)):
            result.add(entry.get("name") or f"entry-{index + 1}", render_entry(sdk, entry))
        return result.finish()
    source = locate(args.from_data, args.case_dir)
    for path in ([source] if source.is_file() else members(source)):
        fixture = json.loads(path.read_text(encoding="utf-8"))
        if "performative" in fixture:
            result.add(path.stem, render_entry(sdk, fixture))
            continue
        family = family_of(fixture["template_uri"])
        template_uri = args.template or fixture["template_uri"]
        if args.from_text:
            prompt, template_uri = prompt_from_text(sdk, family, read_text(locate(args.from_text, args.case_dir)), template_uri)
        else:
            prompt, template_uri = prompt_from_data(sdk, family, fixture["data"], fixture.get("schema", {"type": "object"}), template_uri)
        result.add(path.stem, {EXTENSION_URIS[family]: prompt, TEMPLATE_URI_KEY: template_uri})
    result.finish()


def catalog(language: str) -> dict:
    templates = sorted(path.parent.relative_to(sdk_resources("templates")).as_posix() for path in sdk_resources("templates").glob("**/template.md"))
    scenarios = sorted(item["scenario_code"] for item in json.loads(sdk_resources(f"scenarios/{language}/scenarios.json").read_text(encoding="utf-8")))
    return {"sdk": "python", "language": language, "templates": templates, "scenarios": scenarios}


# ---- validate, check, tamper ------------------------------------------------------

def agent_base(agent: str) -> str:
    return agent.removesuffix("/.well-known/agent-card.json").rstrip("/")


def validate(agent: str, envelopes: dict, out: Path) -> dict:
    results = {}
    for name, metadata in envelopes.items():
        response = httpx.post(f"{agent_base(agent)}/validate", json={"envelope": metadata}, trust_env=False, timeout=120)
        results[name] = {"status": response.status_code, "body": response.json()}
    dump(out, results)
    return results


def check(agent: str, text: str) -> dict:
    return httpx.post(f"{agent_base(agent)}/check", json={"text": text}, trust_env=False, timeout=120).json()


def tamper(sdk: Sdk, fixture: dict, replace: str, out: Path) -> None:
    old, _, new = replace.partition("=")
    kind = negotiation_type_of(fixture["template_uri"])
    base = render_entry(sdk, {"kind": kind, "performative": "PROPOSE", "template_uri": fixture["template_uri"], "content": fixture["content"],
                              "context": {"id": str(uuid.uuid4()), "round": 1, "maxRounds": 5, "performative": "PROPOSE"}})
    dump(out.with_name("envelope.json"), base)
    if old not in base[NEGOTIATION]:
        raise SystemExit(f"tamper: {old!r} is not in the generated prompt text")
    dump(out, {**base, NEGOTIATION: base[NEGOTIATION].replace(old, new)})


def load_envelopes(source: Path) -> dict:
    envelopes = {}
    for file in (sorted(source.glob("*.json")) if source.is_dir() else [source]):
        data = json.loads(file.read_text(encoding="utf-8"))
        if any(uri in data for uri in EXTENSION_URIS.values()):
            envelopes[file.stem] = data
        else:
            envelopes.update({name: item for name, item in data.items() if isinstance(item, dict)})
    return envelopes


def overrides(values: list[str]) -> dict:
    result = {}
    for item in values:
        key, _, value = item.partition("=")
        result[key] = value
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stack", default="python")
    parser.add_argument("--case-dir", type=Path, default=None, help="directory of the outputs of this run (default: the working directory, or /case in compose mode)")
    parser.add_argument("--language", default=None, help="A2AT_LANGUAGE of the client facade (default en-US)")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="extra variable of the client .env (repeatable)")
    # ``--language`` and ``--set`` are also accepted after the mode, as the case steps write them.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--language", default=argparse.SUPPRESS)
    common.add_argument("--set", action="append", default=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="mode", required=True)
    stream = sub.add_parser("stream", help="run one conversation with the reference agent", parents=[common])
    stream.add_argument("--card", help="agent card URL (default: the agent of the stack on the harness network)")
    stream.add_argument("--request", help="family fixture whose prompt opens the conversation")
    stream.add_argument("--from-text", help="generate the opening prompt from this text instead")
    stream.add_argument("--authz", help="Authorization-T fixture carried in the opening message")
    stream.add_argument("--with-negotiation", help="Negotiation-T content the client proposes in the opening message")
    stream.add_argument("--decision", help="Negotiation-T content fixture the client answers a propose with")
    stream.add_argument("--performative", help="performative of the answer: ACCEPT (default), REJECT, PROPOSE or ABORT")
    stream.add_argument("--answer-raw", help="answer the propose with this stored envelope, verbatim")
    stream.add_argument("--flow", choices=sorted(FLOW_FAMILY), default="negotiation")
    stream.add_argument("--then-data", help="notification flow: fixture of the second message")
    stream.add_argument("--until-artifacts", type=int, help="exit 3 when fewer artifact updates than this arrive")
    stream.add_argument("--out", default="events.jsonl", help="name of the events file")
    gen = sub.add_parser("generate", help="render prompts and envelopes", parents=[common])
    gen.add_argument("--from-data", help="fixture file, directory of fixtures, or negotiation entry / matrix")
    gen.add_argument("--from-text", help="generate from this text with the fixture named by --from-data")
    gen.add_argument("--template", help="template URI that overrides the one of the fixtures")
    gen.add_argument("--recognize", help="file or directory of texts for generate_task_prompt")
    gen.add_argument("--matrix", help="negotiation matrix document or directory of entries")
    gen.add_argument("--catalog", action="store_true", help="list the templates and scenarios of the SDK")
    gen.add_argument("--out", required=True, help="output directory or JSON file")
    val = sub.add_parser("validate", help="peer validation through the agent")
    val.add_argument("--agent", help="agent base URL or card URL (default: the agent of the stack on the harness network)")
    val.add_argument("--envelopes", required=True, help="envelope file or directory of envelopes")
    val.add_argument("--out", required=True)
    fetch = sub.add_parser("fetch", help="save the JSON body of a GET request")
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--out", required=True)
    fetch.add_argument("--expect", type=int, default=200, help="expected status; any other status exits 3")
    chk = sub.add_parser("check", help="server compliance check through the agent")
    chk.add_argument("--agent")
    chk.add_argument("--text", required=True, help="file holding the prompt text")
    chk.add_argument("--out")
    tmp = sub.add_parser("tamper", help="envelope with one altered line of prompt text")
    tmp.add_argument("--from-data", required=True)
    tmp.add_argument("--replace", required=True, metavar="OLD=NEW")
    tmp.add_argument("--out", required=True)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.case_dir = args.case_dir or default_case_dir()
    args.case_dir.mkdir(parents=True, exist_ok=True)
    args.stack = args.stack or "python"
    args.language = args.language or "en-US"
    env_path = args.case_dir / f"sdk-{args.stack}.env"
    env_path.write_text(sdk_env_text(language=args.language, **overrides(args.set)), encoding="utf-8", newline="\n")
    setup_logging(args.case_dir)
    sdk = Sdk(env_path, "client", EvidenceLog(args.case_dir / "client.jsonl", "client"))
    if args.mode == "stream":
        client = ReferenceClient(args.card or agent_card_url(args.stack), sdk, output(args.out, args.case_dir))

        async def run() -> int:
            try:
                return await stream_flow(client, args)
            finally:
                await client.close()

        return asyncio.run(run())
    if args.mode == "generate":
        generate(sdk, args)
        return 0
    if args.mode == "validate":
        validate(args.agent or agent_card_url(args.stack), load_envelopes(locate(args.envelopes, args.case_dir)), output(args.out, args.case_dir))
        return 0
    if args.mode == "check":
        result = check(args.agent or agent_card_url(args.stack), read_text(locate(args.text, args.case_dir)))
        if args.out:
            dump(output(args.out, args.case_dir), result)
        print(json.dumps({"success": result.get("success"), "failure": result.get("failure")}, ensure_ascii=False))
        return 0 if result.get("success") else 2
    if args.mode == "fetch":
        response = httpx.get(args.url, trust_env=False, timeout=60)
        dump(output(args.out, args.case_dir), response.json())
        return 0 if response.status_code == args.expect else 3
    if args.mode == "tamper":
        fixture = json.loads(locate(args.from_data, args.case_dir).read_text(encoding="utf-8"))
        tamper(sdk, {**fixture, "template_uri": fixture["template_uri"]}, args.replace, output(args.out, args.case_dir))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

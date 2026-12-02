"""Deterministic OpenAI-compatible stub for the a2a-t-sdk LLM calls.

The SDK sends the JSON schema of every structured call as text, so the stub identifies the call by the property
signature of that schema and answers from a script. A rule answers with a canned response, with the values of the
structured ``[input]`` section, or - for the two semantic validation calls - with the parameters read from the message
under validation the way the SDK's own system prompt instructs (the parameter value lines of the template sections), so
that peer validation returns the data the generator supplied, whatever the content.

Endpoints: POST /v1/chat/completions, POST/GET /__control, GET /__log, GET /health.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCHEMA_PREFIX = "Return JSON that conforms to this JSON schema: "
KINDS = {
    ("matched", "scenario_code", "error_message"): "scenario_recognition",
    ("slots", "slot_errors"): "slot_extraction",
    ("items", "relationship"): "extract_information_propose",
    ("conclusion", "items"): "extract_information_ending",
    ("target_negotiation_description", "intent_understanding", "alignment_and_clarification",
     "request_for_clarification", "target_confirm_request"): "extract_target_propose",
    ("conclusion", "confirmed_intent", "failure_reason"): "extract_target_ending",
    ("feasibility_negotiation_description", "action", "contents_to_evaluate",
     "infeasibility_details_and_proposal", "feasibility_confirm_request"): "extract_feasibility_propose",
    ("conclusion", "feasibility_summary"): "extract_feasibility_ending",
    ("termination_reason",): "extract_abort",
    ("semantic_verdict", "negotiation_type", "errors", "params"): "negotiation_semantic",
    ("semantic_verdict", "errors", "params"): "content_semantic",
}
INPUT_SECTION = re.compile(r"\n\[input\]\n(.*?)\n\n\[[a-z_]+\]", re.S)
FACTS_KEYS = ("phase", "negotiation_type", "extension", "template_uri")
#: Labels of the request prompts in the two prompt languages, in the order they are tried.
LABELS = {"phase": ("Negotiation phase", "协商阶段"), "negotiation_type": ("Declared negotiation type", "声明的协商类型"),
          "template_uri": ("Declared template identifier", "声明的模板标识", "Template URI", "模板标识"),
          "extension": ("Extension Name", "扩展名称")}
CONTENT_LABELS = {"input": ("Input Content", "输入内容"), "template": ("Template Content", "模板正文"), "schema": ("Parameter Schema", "参数模式")}
NEGOTIATION_LABELS = {"input": ("Negotiation message to validate", "待校验的协商报文"), "template": ("Template content", "模板正文"),
                      "schema": ("Parameter schema", "参数 schema")}
HEADING = re.compile(r"^## (.+?)\s*$", re.M)
ITEM = re.compile(r"^\s*\d+\.\s+(.+)$")
PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
#: Template placeholder -> (parameter of the validation schema, how the rendered section is read).
PLACEHOLDER_PARAMS = {
    "required_information_items": ("items", "items"),
    "information_negotiation_result": ("conclusion", "conclusion"),
    "information_negotiation_result_content": ("items", "items"),
    "target_negotiation_summary": ("target_negotiation_description", "text"),
    "intent_understanding_statement": ("intent_understanding", "items"),
    "understanding_alignment_and_clarification": ("alignment_and_clarification", "items"),
    "content_to_clarify": ("request_for_clarification", "items"),
    "target_confirm_request": ("target_confirm_request", "text"),
    "target_negotiation_result": ("conclusion", "conclusion"),
    "target_negotiation_result_content": ("result_content", "text"),
    "feasibility_negotiation_summary": ("feasibility_negotiation_description", "text"),
    "under_evaluation_description": ("contents_to_evaluate", "items"),
    "infeasible_evaluation_details_and_proposal": ("infeasibility_details_and_proposal", "items"),
    "feasibility_confirm_request": ("feasibility_confirm_request", "text"),
    "feasibility_negotiation_result": ("conclusion", "conclusion"),
    "evaluation_result_confirmation": ("feasibility_summary", "text"),
    "negotiation_termination_reason": ("termination_reason", "text"),
}
#: The section that is present in a feasibility propose selects the action the message carries.
FEASIBILITY_ACTIONS = {"under_evaluation_description": "REQUEST_FEASIBILITY_EVALUATION",
                       "infeasible_evaluation_details_and_proposal": "PROPOSE_ALTERNATIVE_ON_FAILURE",
                       "feasibility_confirm_request": "REQUEST_FEASIBILITY_EVALUATION"}
CONCLUSIONS = {"accept": "Accept", "reject": "Reject", "abort": "Abort"}


class StubError(Exception):
    pass


def default_for(schema: dict):
    if not isinstance(schema, dict):
        return None
    if "default" in schema:
        return schema["default"]
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next((item for item in kind if item != "null"), kind[0] if kind else None)
    if kind == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        required = schema.get("required", list(properties))
        return {name: default_for(properties[name]) for name in required if name in properties}
    return {"string": "", "integer": 0, "number": 0, "boolean": False, "array": [], "object": {}, "null": None}.get(kind)


def field(text: str, names: tuple[str, ...]) -> str | None:
    for name in names:
        match = re.search(rf"^{re.escape(name)}[:：]\s*(.+)$", text, re.M)
        if match:
            return match.group(1).strip()
    return None


def section_after(text: str, names: tuple[str, ...], stops: tuple[str, ...]) -> str | None:
    """The text between the first of ``names`` (up to its colon) and the first of ``stops`` that follows."""
    for name in names:
        start = re.search(rf"^{re.escape(name)}[:：][ \t]*\n?", text, re.M)
        if not start:
            continue
        rest = text[start.end():]
        end = re.search(rf"^(?:{'|'.join(re.escape(stop) for stop in stops)})", rest, re.M)
        return rest[:end.start()] if end else rest
    return None


def json_block(text: str | None):
    if not text:
        return {}
    try:
        return json.JSONDecoder().raw_decode(text.lstrip())[0]
    except ValueError as error:
        raise StubError(f"no JSON document in the request: {error}") from error


def sections(text: str) -> dict[str, str]:
    """Map the ``## `` headings of a rendered prompt or of a template to the text under them."""
    result: dict[str, str] = {}
    heading, lines = None, []
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            if heading is not None:
                result[heading] = "\n".join(lines).strip()
            heading, lines = match.group(1), []
        elif heading is not None:
            lines.append(line)
    if heading is not None:
        result[heading] = "\n".join(lines).strip()
    return result


def item_of(line: str) -> dict:
    text = line.strip()
    match = re.match(r"^(.+?)\s*[:：]\s*(.*)$", text)
    if not match:
        return {"name": "", "value": text}
    return {"name": match.group(1).strip(), "value": match.group(2).strip()}


def read_items(body: str | None) -> list | None:
    """The numbered lines of a section as name / value items; the other lines are returned separately by ``relationship_of``."""
    if not body:
        return None
    items = [item_of(match.group(1)) for match in map(ITEM.match, body.splitlines()) if match]
    return items or None


def relationship_of(body: str | None) -> str | None:
    if not body:
        return None
    other = [line for line in body.splitlines() if line.strip() and not ITEM.match(line)]
    return item_of(other[-1])["value"] if other else None


def conclusion_of(body: str | None) -> str | None:
    if not body:
        return None
    return CONCLUSIONS.get(body.strip().splitlines()[0].strip().lower(), body.strip().splitlines()[0].strip())


def family_params(prompt: str, template: str, schema: dict) -> dict:
    """Parameters of a Task-T / Notification-T / Authorization-T prompt: the value lines under each parameter's template section."""
    rendered, original = sections(prompt), sections(template)
    params = {}
    for name in schema.get("properties", {}):
        heading = next((key for key, body in original.items() if re.search(rf"\{{\s*{re.escape(name)}\s*\}}", body)), None)
        params[name] = (rendered.get(heading) or None) if heading else None
    return params


def negotiation_params(prompt: str, template: str, schema: dict) -> dict:
    """Parameters of a Negotiation-T message, read from the sections the template declares for them."""
    rendered, original = sections(prompt), sections(template)
    properties = schema.get("properties", {})
    params: dict = {name: None for name in properties}
    conclusion = None
    for heading, body in original.items():
        value = rendered.get(heading) or None
        for name in PLACEHOLDER.findall(body):
            parameter, kind = PLACEHOLDER_PARAMS.get(name, (None, None))
            if kind == "items":
                if parameter in properties:
                    params[parameter] = read_items(value)
                if "relationship" in properties and params["relationship"] is None:
                    params["relationship"] = relationship_of(value)
            elif kind == "conclusion":
                conclusion = conclusion_of(value)
                if parameter in properties:
                    params[parameter] = conclusion
            elif parameter == "result_content":
                if "confirmed_intent" in properties and conclusion == "Accept":
                    params["confirmed_intent"] = value
                if "failure_reason" in properties and conclusion == "Reject":
                    params["failure_reason"] = value
            elif parameter in properties:
                params[parameter] = value
    if "action" in properties:
        present = [name for name in FEASIBILITY_ACTIONS
                   if any(name in PLACEHOLDER.findall(body) and rendered.get(heading) for heading, body in original.items())]
        params["action"] = FEASIBILITY_ACTIONS[present[0]] if present else None
    return params


class RequestView:
    def __init__(self, request: dict):
        messages = request.get("messages", [])
        self.schema_text = next((m["content"][len(SCHEMA_PREFIX):] for m in messages
                                 if m.get("role") == "system" and isinstance(m.get("content"), str)
                                 and m["content"].startswith(SCHEMA_PREFIX)), None)
        try:
            self.schema = json.loads(self.schema_text) if self.schema_text else {}
        except json.JSONDecodeError:
            self.schema = {}
        self.kind = KINDS.get(tuple(self.schema.get("properties", {}).keys())) or "other"
        user = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        self.user = user if isinstance(user, str) else json.dumps(user, ensure_ascii=False)
        self.phase = field(self.user, LABELS["phase"])
        self.negotiation_type = field(self.user, LABELS["negotiation_type"])
        self.extension = field(self.user, LABELS["extension"])
        self.template_uri = field(self.user, LABELS["template_uri"])
        self.input_section = None
        match = INPUT_SECTION.search(self.user)
        if match:
            self.input_section = match.group(1).strip()
        else:
            match = re.search(r"(?:Input text|输入文本)[:：]\n(.*?)\n\n", self.user, re.S)
            if match:
                self.input_section = match.group(1).strip()
        labels = CONTENT_LABELS if self.kind == "content_semantic" else NEGOTIATION_LABELS if self.kind == "negotiation_semantic" else None
        self.prompt = self.reference_template = None
        self.parameter_schema = {}
        if labels:
            self.prompt = section_after(self.user, labels["input"], ("Template URI", "模板标识", "Following the system prompt", "请按系统提示词"))
            self.reference_template = section_after(self.user, labels["template"], ("Parameter Schema", "Parameter schema", "参数模式", "参数 schema"))
            self.parameter_schema = json_block(section_after(self.user, labels["schema"], ("Negotiation message", "待校验", "Following the system prompt", "请按系统提示词")))

    def input_data(self):
        if self.input_section is None:
            return None
        try:
            return ast.literal_eval(self.input_section)
        except (ValueError, SyntaxError):
            return None


class StubState:
    def __init__(self, scripts_dir: Path, static_dir: Path | None):
        self.scripts_root = scripts_dir
        self.scripts_dir = scripts_dir
        self.static_dir = static_dir
        self.lock = threading.Lock()
        self.records = []
        self.script_name = "default"
        self.fault = None
        self.failures_left = 0
        self.requests = 0

    def control(self, body: dict):
        with self.lock:
            if body.get("clear"):
                self.records = []
            if body.get("stack"):
                self.scripts_dir = self.scripts_root.parent / body["stack"]
            if body.get("scripts_dir"):
                self.scripts_dir = Path(body["scripts_dir"])
            if "script" in body:
                self.script_name = body["script"]
            if body.get("static_dir"):
                self.static_dir = Path(body["static_dir"])
            fault = body.get("fault", "none") or "none"
            self.fault = None if fault == "none" else dict(body, name=fault)
            self.failures_left = int(body.get("failures", 1))

    def state(self) -> dict:
        with self.lock:
            return {"script": self.script_name, "fault": self.fault["name"] if self.fault else None, "failures_left": self.failures_left,
                    "scripts_dir": str(self.scripts_dir), "requests": self.requests}

    def rules(self):
        path = self.scripts_dir / f"{self.script_name}.json"
        if not path.is_file():
            raise StubError(f"no stub script {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def snapshot_fault(self):
        with self.lock:
            if self.fault and self.fault["name"] == "fail-then-succeed" and self.failures_left <= 0:
                return None
            return dict(self.fault) if self.fault else None

    def consume_failure(self):
        with self.lock:
            self.failures_left = max(0, self.failures_left - 1)

    def record(self, record: dict):
        with self.lock:
            self.requests += 1
            record["seq"] = self.requests
            self.records.append(record)


def completion(request: dict, content: str):
    return {
        "id": f"chatcmpl-stub-{int(time.time() * 1000)}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": request.get("model", "stub"),
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


def error_body(message: str, kind="server_error"):
    return {"error": {"message": message, "type": kind}}


def matches(rule: dict, view: RequestView):
    for key in ("kind", *FACTS_KEYS):
        if key in rule and getattr(view, key) != rule[key]:
            return False
    if rule.get("contains"):
        # The marker is looked up in the input under extraction when there is one: the request also carries the
        # whole template text, whose wording must not select a rule.
        haystack = view.input_section if view.input_section is not None else view.user
        if rule["contains"] not in haystack:
            return False
    return True


def semantic_response(rule: dict, view: RequestView, static_dir: Path | None) -> dict:
    """The answer of a semantic validation call: the extracted parameters plus the verdict and errors of the rule."""
    errors = rule.get("errors", [])
    if rule.get("params_from_prompt"):
        if view.kind == "content_semantic":
            params = family_params(view.prompt or "", view.reference_template or "", view.parameter_schema)
        else:
            params = negotiation_params(view.prompt or "", view.reference_template or "", view.parameter_schema)
    elif rule.get("params_file") or rule.get("params_fixture"):
        if static_dir is None:
            raise StubError("params_file needs a static dir")
        path = static_dir / (rule.get("params_file") or rule["params_fixture"])
        params = json.loads(path.read_text(encoding="utf-8"))
        if rule.get("params_fixture"):
            params = params["data"] if "data" in params else params.get("content", params)
    else:
        params = {}
    response = {"semantic_verdict": rule.get("verdict", True), "errors": errors, "params": params}
    if view.kind == "negotiation_semantic":
        declared = view.negotiation_type
        response = {"semantic_verdict": rule.get("verdict", True), "negotiation_type": None if declared in (None, "common") else declared,
                    "errors": errors, "params": params}
    return response


def build(rule: dict, view: RequestView, static_dir: Path | None):
    if "response" in rule:
        return rule["response"]
    if view.kind in ("content_semantic", "negotiation_semantic"):
        return semantic_response(rule, view, static_dir)
    if rule.get("slots_from_input"):
        data = view.input_data()
        if not isinstance(data, dict):
            raise StubError("slots_from_input: no structured [input] section in the request")
        required = view.schema.get("properties", {}).get("slots", {}).get("required", [])
        slots = {name: None if data.get(name) is None else str(data[name]) for name in required}
        for name in data:
            if name not in slots:
                slots[name] = str(data[name])
        return {"slots": slots, "slot_errors": []}
    if rule.get("default_from_schema"):
        return default_for(view.schema)
    raise StubError("rule has no response generator")


def answer(state: StubState, request: dict):
    view = RequestView(request)
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z", "kind": view.kind,
              "phase": view.phase, "negotiation_type": view.negotiation_type, "extension": view.extension,
              "template_uri": view.template_uri, "fault": None, "status": 200, "response": None,
              "user": view.user, "schema": view.schema}
    fault = state.snapshot_fault()
    record["fault"] = fault["name"] if fault else None
    if fault and fault["name"] in ("down", "fail-then-succeed"):
        state.consume_failure()
        record["status"] = int(fault.get("status", 503))
        return record, error_body(f"injected fault {fault['name']}"), record["status"]
    if fault and fault["name"] == "echo-auth":
        record["status"] = 401
        key = request.get("_authorization", "")
        return record, error_body(f"invalid api key: {key}", "invalid_request_error"), 401
    if fault and fault["name"] == "slow":
        time.sleep(float(fault.get("delay", 5)))
    if fault and fault["name"] == "malformed":
        content = str(fault.get("body", "not-json"))
        record["response"] = content
        return record, completion(request, content), 200
    try:
        rule = next((rule for rule in state.rules() if matches(rule, view)), None)
        if rule is None:
            raise StubError(f"no rule matches kind={view.kind} phase={view.phase} type={view.negotiation_type} "
                            f"extension={view.extension} template={view.template_uri}")
        response = build(rule, view, state.static_dir)
    except (StubError, OSError, ValueError) as error:
        record["status"] = 500
        record["response"] = str(error)
        return record, error_body(str(error), "stub_error"), 500
    record["response"] = response
    return record, completion(request, json.dumps(response, ensure_ascii=False)), 200


def serve(state: StubState, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def _send(self, status: int, body):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self):
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length else b""

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/health":
                return self._send(200, {"status": "ok"})
            if url.path == "/__log":
                since = (parse_qs(url.query).get("since") or [""])[0]
                with state.lock:
                    records = list(state.records)
                if since:
                    records = [r for r in records if str(r["seq"]) > since or r["ts"] > since]
                return self._send(200, {"records": records})
            if url.path == "/__control":
                return self._send(200, state.state())
            self._send(404, error_body("not found"))

        def do_POST(self):
            url = urlparse(self.path)
            try:
                body = json.loads(self._body() or b"{}")
            except json.JSONDecodeError:
                return self._send(400, error_body("invalid JSON", "invalid_request_error"))
            if url.path == "/__control":
                state.control(body)
                return self._send(200, state.state())
            if url.path == "/v1/chat/completions":
                body["_authorization"] = self.headers.get("Authorization", "")
                try:
                    record, payload, status = answer(state, body)
                except Exception as error:
                    record, payload, status = {"ts": "-", "kind": "stub-error", "fault": None, "status": 500, "response": repr(error),
                                               "user": "", "schema": {}}, error_body(repr(error), "stub_error"), 500
                state.record(record)
                return self._send(status, payload)
            self._send(404, error_body("not found"))

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--scripts-dir", type=Path, required=True)
    parser.add_argument("--static-dir", type=Path)
    args = parser.parse_args(argv)
    state = StubState(args.scripts_dir, args.static_dir)
    server = serve(state, args.host, args.port)
    print(f"stub-llm listening on {args.host}:{args.port} scripts={args.scripts_dir} static={args.static_dir}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

"""Mock LLM: a test-owned OpenAI-compatible service with scripted responses.

No OpenAN component ships a mock LLM mode; the center (``etc/config/models.yaml``), the A2A-T SDK
(``A2AT_LLM_BASE_URL``) and openan-demo mockagent all speak the OpenAI chat-completions API, so
this service makes their LLM-dependent paths deterministic. It routes every request by its
content and answers with a fixed body; anything it cannot classify is refused with HTTP 424 so an
unmocked call fails loudly instead of silently.

Start it BEFORE the components (they read their LLM configuration at start-up):

    cd e2e/system-integration && python -m utils.mock_llm --host 127.0.0.1 --port 9100

Control API (test-facing):

    GET    /_control/health          {"ok": true, "requests": <captured>}
    GET    /_control/overrides       current rules
    PUT    /_control/overrides       replace every rule:
                                    {"overrides": [{"match": ["substr", ...], "status": 200, "body": <obj>|<str>}],
                                     "retrieval": {"<intent substring>": ["<PSOP name>", ...]},
                                     "generation": {"<intent substring>": <PSOP template with agent/skill names>}}
    DELETE /_control/overrides       clear every rule
    GET    /_control/requests?limit= captured requests ({"method", "path", "body"}) in arrival order
    DELETE /_control/requests        clear the capture

Routing (first match wins):
  1. overrides - first rule whose substrings all occur in the serialized request body;
  2. A2A-T structured calls (two leading system messages, ``response_format=json_object``) by the
     output schema in ``messages[1]``:
       scenario recognition (``matched``)  -> the scenario matching the input keywords
       slot extraction (``slots``)         -> echoes the input data
       semantic validation (``passed``)    -> passes
       negotiation validation (``negotiation_type``) -> the items listed in the message
       content validation (``semantic_verdict``, ``errors``, ``params``) -> the prompt sections;
           a blank *required* section is reported as ``content.param_missing`` (the worker proposes)
  3. center chat calls (single ``user`` message) by prompt markers:
       workflow retrieval   -> JSON array of PSOP names from the case's retrieval table (default ``[]``)
       PSOP generation      -> the case's PSOP template with skill tokens resolved from the catalog
       edge routing         -> ``true`` only when the condition carries ``route=allow``
       SelfLoop aggregation / worker diagnosis / recovery -> fixed strings (request captured)
        mockagent simulator call -> HTTP 500 (the stub data path is used instead); recognised by
            the frame of mockagent ``build_simulator_prompt`` (``# Role`` ... ``# Output
            Requirements``), not by the word "simulator" alone: the sample agents also describe
            themselves as simulators and are routed as center chat calls
  4. anything else -> HTTP 424.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UNMOCKED_STATUS = 424
MAX_CAPTURE = 500

FIXED_SELF_LOOP_REPORT = "[mock] Aggregated analysis report: diagnosis collected from every worker."
FIXED_DIAGNOSIS_REPORT = "[mock] SPN diagnosis report: 远端光模块发送功率异常，本地发送功率正常。"
FIXED_RECOVERY_REPORT = "[mock] Recovery report: 粤东OMC端口光模块已更换，端口恢复Up，专线业务恢复正常。"

SCENARIO_KEYWORDS = (
    (("节能", "energy", "ran-energy", "省电"), "ran-energy-saving"),
    (("直播", "live stream", "livestream"), "subscribe-incident"),
    (("抢通", "recovery", "service-recovery"), "service-recovery"),
    (("专线", "private line", "private-line", "光", "port", "投诉"), "private-line-complaint"),
)
DEFAULT_SCENARIO = "private-line-complaint"

# Fixed frame of the mockagent simulator prompt (openan-demo ``mockagent_engine/llm_client.py``,
# ``build_simulator_prompt``). The orchestration-center sample agents also call themselves
# "simulators" (``You are an SPN Domain Agent simulator for City2 ...``), so the word alone does
# not identify the caller; a request is the mockagent simulator call only when it has every marker.
MOCKAGENT_SIMULATOR_MARKERS = ("# role", "simulator in the telecommunications field.", "# output requirements")

# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

RULES: dict = {"overrides": [], "retrieval": {}, "generation": {}}
REQUESTS: list[dict] = []
LOCK = threading.Lock()


def with_lock(fn):
    def wrapped(*args, **kwargs):
        with LOCK:
            return fn(*args, **kwargs)
    return wrapped


@with_lock
def capture(method: str, path: str, body) -> None:
    REQUESTS.append({"method": method, "path": path, "body": body, "ts": time.time()})
    if len(REQUESTS) > MAX_CAPTURE:
        del REQUESTS[: len(REQUESTS) - MAX_CAPTURE]


# ---------------------------------------------------------------------------
# request classification and routing
# ---------------------------------------------------------------------------


def _messages(body: dict) -> list[dict]:
    messages = body.get("messages") if isinstance(body, dict) else None
    return [m for m in messages if isinstance(m, dict)] if isinstance(messages, list) else []


def _content(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, list):
        return "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in content)
    return "" if content is None else str(content)


def is_mockagent_simulator(messages: list[dict]) -> bool:
    """Whether the messages carry the frame of the mockagent ``build_simulator_prompt``."""
    text = "\n".join(_content(m) for m in messages).lower().lstrip()
    return text.startswith(MOCKAGENT_SIMULATOR_MARKERS[0]) and all(m in text for m in MOCKAGENT_SIMULATOR_MARKERS[1:])


def classify(body: dict) -> str:
    messages = _messages(body)
    if not messages:
        return "unknown"
    if (len(messages) >= 2 and messages[0].get("role") == "system" and messages[1].get("role") == "system"
            and "conforms to this JSON schema" in _content(messages[1])):
        return "a2at"
    if is_mockagent_simulator(messages):
        return "simulator"
    if len(messages) == 1 and messages[0].get("role") == "user":
        return "center"
    return "unknown"


def _schema(messages: list[dict]) -> dict:
    text = _content(messages[1])
    start = text.find("{")
    try:
        return json.loads(text[start:])
    except ValueError:
        return {}


def _section(text: str, label: str) -> str:
    """Value of a ``[label]`` section of an A2A-T user prompt (up to the next ``[...]`` label)."""
    match = re.search(r"\[" + re.escape(label) + r"\]\n(.*?)(?=\n\[[^\]\n]+\]\n|\Z)", text, re.S)
    return match.group(1).strip() if match else ""


def _prompt_sections(prompt: str) -> list[tuple[str, str]]:
    """``## <label>`` sections of a Task-T / Authorization-T / Notification-T prompt, in order."""
    sections = []
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", prompt, re.M))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(prompt)
        sections.append((match.group(1).strip(), prompt[match.end():end].strip()))
    return sections


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) | set(re.findall(r"[\u4e00-\u9fff]+", text))


def _between(text: str, start_pattern: str, end_pattern: str) -> str:
    """Text between a line-anchored start label and the first end marker (``^``/``$`` match per line)."""
    match = re.search(start_pattern + r"(.*?)(?=" + end_pattern + r"|\Z)", text, re.S | re.M)
    return match.group(1).strip() if match else ""


# English slot key -> the section headings used by the packaged zh-CN / en-US templates.
SECTION_ALIASES = {
    "task_object": ("任务对象", "task object"),
    "task_context": ("任务上下文", "task context"),
    "operation_type": ("操作类型", "operation type"),
    "task_description": ("任务描述", "task description"),
    "task_target": ("任务目标", "task target"),
    "expected_output": ("预期输出", "expected output"),
    "authorization_policy_operation_type": ("授权策略的操作类型", "authorization policy operation type"),
    "network_operation_authorization_policy_list": ("动网操作的授权策略列表", "network operation authorization policy list"),
    "subscribe_condition": ("订阅条件", "subscribe condition"),
    "notification_data_format": ("上报通知数据格式", "notification data format"),
    "notification_topic": ("通知主题", "notification topic"),
}


def _aliases(key: str) -> list[str]:
    """Headings that hold slot ``key``: its own entry, plus the entry whose zh-CN heading is the key.

    The packaged zh-CN / en-US templates render the same slot under a translated heading, while a
    schema may name the slot in either language (the sample workers name theirs in zh-CN).
    """
    aliases = list(SECTION_ALIASES.get(key, ()))
    for values in SECTION_ALIASES.values():
        if key in values:
            aliases.extend(values)
    return aliases


def _match_key(key: str, sections: list[tuple[str, str]], used: set[int]) -> tuple[str, str] | None:
    """The prompt section that holds slot ``key``: by alias heading, then by token subset."""
    aliases = [a.lower() for a in _aliases(key)]
    lowered = [label.lower() for label, _ in sections]
    for i, label in enumerate(lowered):
        if i in used:
            continue
        if any(alias in label for alias in aliases):
            used.add(i)
            return sections[i]
    key_tokens = _tokens(key)
    for i, label in enumerate(lowered):
        if i in used:
            continue
        if key_tokens and key_tokens <= _tokens(label):
            used.add(i)
            return sections[i]
    return None


LABEL_ONLY = re.compile(r"^[^：:\n]+[：:]\s*$")


def _is_blank(value) -> bool:
    """``None``, empty, or a bare label such as ``接入端口名称：`` (the Host Agent's blanked slot)."""
    return value is None or not str(value).strip() or bool(LABEL_ONLY.match(str(value).strip()))


def _content_validation(user_prompt: str) -> dict:
    """Content validation of a prompt: ``params`` from its sections, blank required ones reported missing."""
    prompt = _between(user_prompt, r"^(?:输入内容|Input Content)\s*[:：]", r"^(?:模板标识|Template URI)\s*[:：]")
    schema_text = _between(user_prompt, r"^(?:参数模式|Parameter Schema)\s*[:：]", r"\n\s*\n")
    try:
        schema = json.loads(schema_text) if schema_text else {}
    except ValueError:
        schema = {}
    properties = list((schema.get("properties") or {}).keys())
    required = set(schema.get("required") or properties)

    sections = _prompt_sections(prompt)
    used: set[int] = set()
    params: dict = {}
    missing = []
    for key in properties:
        found = _match_key(key, sections, used)
        value = found[1] if found else None
        params[key] = value
        if key in required and _is_blank(value):
            missing.append({"slot_name": key, "code": "content.param_missing",
                            "facts": {"section_label": found[0] if found else ""}})
    if missing:
        return {"semantic_verdict": False, "errors": missing, "params": params}
    return {"semantic_verdict": True, "errors": [], "params": params}


def _negotiation_params(user_prompt: str) -> dict:
    """Parameters of a negotiation message: the items of a proposal, or the name/value pairs of an answer."""
    message = _between(user_prompt, r"^(?:待校验的协商报文|Negotiation message to validate)\s*[:：]",
                       r"\n\s*\n(?=请按|Following)")
    items: list[str] = []
    pairs: dict[str, str] = {}
    for raw in re.findall(r"^\s*\d+\.\s*(.+?)\s*$", message, re.M):
        pair = re.match(r"^(.+?)\s*[：:]\s*(.+)$", raw)
        if pair:
            pairs[pair.group(1).strip()] = pair.group(2).strip()
        else:
            items.append(raw.strip())
    conclusion = "Reject" if re.search(r"^##\s*.*\bReject\b", message, re.M) else "Accept"
    params: dict = {"items": items or list(pairs.keys()), "relationship": None}
    params.update(pairs)
    if conclusion == "Reject":
        params["conclusion"] = conclusion
    return params


def route(body: dict, rules: dict) -> tuple[int, object, str]:
    """Return ``(status, body, note)`` for one chat request."""
    text = json.dumps(body, ensure_ascii=False)
    for rule in rules.get("overrides", []):
        if all(substring in text for substring in rule.get("match", [])):
            return int(rule.get("status", 200)), rule.get("body"), "override"
    kind = classify(body)
    if kind == "a2at":
        return route_a2at(body)
    if kind == "center":
        return route_center(body, rules)
    if kind == "simulator":
        return 500, {"error": "mockagent simulator call refused by the Mock LLM; use the stub data path"}, "simulator"
    return UNMOCKED_STATUS, {"error": "unmocked request", "kind": kind}, "unmocked"


def route_a2at(body: dict) -> tuple[int, object, str]:
    messages = _messages(body)
    schema = _schema(messages)
    properties = set((schema.get("properties") or {}).keys())
    user_prompt = _content(messages[-1])

    if {"matched", "scenario_code", "error_message"} <= properties:
        lowered = user_prompt.lower()
        scenario = DEFAULT_SCENARIO
        for keywords, code in SCENARIO_KEYWORDS:
            if any(k.lower() in lowered for k in keywords):
                scenario = code
                break
        return 200, {"matched": True, "scenario_code": scenario, "error_message": None}, "a2at/scenario_recognition"

    if {"slots", "slot_errors"} <= properties:
        slot_names = list(((schema.get("properties") or {}).get("slots") or {}).get("properties", {}).keys())
        values = _input_values(user_prompt, slot_names)
        slots = {name: values.get(name) for name in slot_names}
        return 200, {"slots": slots, "slot_errors": []}, "a2at/slot_extraction"

    if {"passed", "errors"} <= properties and "semantic_verdict" not in properties:
        return 200, {"passed": True, "errors": []}, "a2at/semantic_validation"

    if "negotiation_type" in properties:
        params = _negotiation_params(user_prompt)
        return 200, {"semantic_verdict": True, "negotiation_type": "information", "errors": [], "params": params}, \
            "a2at/negotiation_validation"

    if {"semantic_verdict", "errors", "params"} <= properties:
        return 200, _content_validation(user_prompt), "a2at/content_validation"

    return UNMOCKED_STATUS, {"error": "unmocked A2A-T schema", "properties": sorted(properties)}, "unmocked"


def _input_values(user_prompt: str, slot_names: list[str]) -> dict:
    """Slot values from a slot-extraction prompt.

    ``[input]`` holds the normalized input: a JSON object (or a Python-repr dict) for data-driven
    generation, or the rendered prompt for compliance checks, whose ``## <heading>`` sections are
    matched to the slot names.
    """
    raw = _section(user_prompt, "input")
    if raw.startswith("{"):
        for loader in (json.loads, ast.literal_eval):
            try:
                parsed = loader(raw)
                if isinstance(parsed, dict):
                    return {str(k): (None if v is None else str(v)) for k, v in parsed.items()}
            except (ValueError, SyntaxError):
                continue
    sections = _prompt_sections(raw)
    used: set[int] = set()
    values: dict = {}
    for name in slot_names:
        found = _match_key(name, sections, used)
        values[name] = found[1] if found else None
    return values


def route_center(body: dict, rules: dict) -> tuple[int, object, str]:
    prompt = _content(_messages(body)[0])

    if "select the top" in prompt and "## Available PSOP Workflows" in prompt:
        names = _table_lookup(rules.get("retrieval", {}), _intent_of(prompt))
        return 200, "```json\n" + json.dumps(list(names), ensure_ascii=False) + "\n```", "center/retrieval"

    if "Generate a PSOP workflow from the supplied user intent" in prompt:
        template = _table_lookup(rules.get("generation", {}), _intent_of(prompt))
        if not isinstance(template, dict):
            return UNMOCKED_STATUS, {"error": "no generation rule for the intent", "intent": _intent_of(prompt)}, "unmocked"
        catalog = _catalog(prompt)
        psop = _render_psop(template, catalog)
        return 200, "```json\n" + json.dumps(psop, ensure_ascii=False) + "\n```", "center/generation"

    if "workflow edge-condition evaluator" in prompt:
        match = re.search(r"# Condition To Evaluate\s*\n(.*?)(?:\n\s*\n|\n#|\Z)", prompt, re.S)
        condition = match.group(1).strip() if match else ""
        decision = "true" if "route=allow" in condition else "false"
        return 200, decision, f"center/routing({decision})"

    if "performing a self-loop" in prompt:
        return 200, FIXED_SELF_LOOP_REPORT, "center/self_loop"

    lowered = prompt.lower()
    if "task content" in lowered or "故障诊断" in prompt or ("诊断" in prompt and "任务对象" in prompt):
        return 200, FIXED_DIAGNOSIS_REPORT, "center/diagnosis"

    if "抢通" in prompt and ("更换" in prompt or "恢复" in prompt):
        return 200, FIXED_RECOVERY_REPORT, "center/recovery"

    return UNMOCKED_STATUS, {"error": "unmocked center prompt", "head": prompt[:200]}, "unmocked"


def _intent_of(prompt: str) -> str:
    match = re.search(r"## User Intent\s*\n(.*?)(?=\n## )", prompt, re.S)
    return match.group(1).strip() if match else ""


def _table_lookup(table: dict, intent: str):
    """First table entry whose key occurs in the intent (keys are the case's Intent markers)."""
    for substring, value in (table or {}).items():
        if substring and substring in intent:
            return value
    return None


def _catalog(prompt: str) -> dict:
    """``(agent name, skill name) -> token`` from the ``## Available capabilities`` JSON."""
    match = re.search(r"## Available capabilities\s*\n(.*?)\n## PSOP Format Specification", prompt, re.S)
    if not match:
        return {}
    try:
        entries = json.loads(match.group(1).strip().strip("`").replace("json\n", "", 1))
    except ValueError:
        return {}
    tokens = {}
    for entry in entries if isinstance(entries, list) else []:
        for skill in entry.get("skills") or []:
            tokens[(entry.get("name"), skill.get("name"))] = skill.get("skill")
    return tokens


def _render_psop(template: dict, catalog: dict) -> dict:
    """The PSOP the generator expects: catalog tokens instead of agent and skill names, no ids."""
    steps = []
    for step in template.get("steps", []):
        subtasks = []
        for task in step.get("subtasks", []):
            token = catalog.get((task.get("agent"), task.get("skill")), task.get("skill"))
            subtasks.append({"description": task.get("description", ""), "agent": "catalog", "skill": token})
        rendered = {"name": step["name"], "type": step.get("type", "AllSuccess"), "subtasks": subtasks,
                    "next": step.get("next") or []}
        if step.get("layer") is not None:
            rendered["layer"] = step["layer"]
        if step.get("context_from") is not None:
            rendered["context_from"] = step["context_from"]
        steps.append(rendered)
    return {"name": template["name"], "description": template.get("description", ""), "steps": steps}


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def chat_completion(content) -> bytes:
    body = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return json.dumps({
        "id": f"chatcmpl-mock-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": 0,
        "model": "mock",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": body}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }, ensure_ascii=False).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "MockLLM/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # concise one-line log
        sys.stdout.write("[mock-llm] " + (fmt % args) + "\n")
        sys.stdout.flush()

    # ---- helpers --------------------------------------------------------

    def _send(self, status: int, payload, content_type: str = "application/json") -> None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            return raw.decode("utf-8", errors="replace")

    # ---- routing --------------------------------------------------------

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/_control/health":
            with LOCK:
                self._send(200, {"ok": True, "requests": len(REQUESTS)})
        elif path == "/_control/overrides":
            with LOCK:
                self._send(200, {k: v for k, v in RULES.items()})
        elif path == "/_control/requests":
            limit = 200
            if "?" in self.path:
                for pair in self.path.split("?", 1)[1].split("&"):
                    if pair.startswith("limit="):
                        limit = int(pair.split("=", 1)[1])
            with LOCK:
                self._send(200, {"requests": list(REQUESTS[-limit:])})
        else:
            self._send(404, {"error": "not found", "path": path})

    def do_PUT(self):
        if self.path.split("?", 1)[0] != "/_control/overrides":
            return self._send(404, {"error": "not found"})
        body = self._read_body()
        if not isinstance(body, dict):
            return self._send(400, {"error": "body must be a JSON object"})
        with LOCK:
            RULES["overrides"] = list(body.get("overrides") or [])
            RULES["retrieval"] = dict(body.get("retrieval") or {})
            RULES["generation"] = dict(body.get("generation") or {})
            snapshot = {k: v for k, v in RULES.items()}
        self._send(200, snapshot)

    def do_DELETE(self):
        path = self.path.split("?", 1)[0]
        with LOCK:
            if path == "/_control/overrides":
                RULES.update({"overrides": [], "retrieval": {}, "generation": {}})
            elif path == "/_control/requests":
                REQUESTS.clear()
            else:
                return self._send(404, {"error": "not found"})
        self._send(200, {"ok": True})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._read_body()
        capture("POST", path, body)
        if not path.rstrip("/").endswith("/chat/completions"):
            if path.endswith("/embeddings"):
                return self._send(501, {"error": {"message": "embeddings are not mocked", "type": "invalid_request_error"}})
            return self._send(404, {"error": "not found", "path": path})
        if not isinstance(body, dict):
            return self._send(400, {"error": {"message": "body must be a JSON object"}})
        with LOCK:
            rules = {k: (list(v) if isinstance(v, list) else dict(v)) for k, v in RULES.items()}
        status, content, note = route(body, rules)
        self.log_message("chat.completions -> %s (%s)", status, note)
        if status >= 400:
            return self._send(status, {"error": {"message": content if isinstance(content, str) else "mock refused the request",
                                                 "type": "invalid_request_error", "detail": content}})
        self._send(200, chat_completion(content), "application/json")


def serve(host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    sys.stdout.write(f"[mock-llm] listening on http://{host}:{port} (OpenAI-compatible, scripted)\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover - operator stop
        pass
    finally:
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenAI-compatible Mock LLM for OpenAN integration tests")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9100)
    args = parser.parse_args(argv)
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":  # pragma: no cover - manual start
    sys.exit(main())

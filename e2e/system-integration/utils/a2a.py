"""A2A client helpers (a2a-sdk, HTTP+JSON) for talking to the sample Host Agent, the SPN workers
and the mockagent instances from a synchronous test.

Every call runs its own ``asyncio`` loop on a private ``httpx.AsyncClient``; the card dict is the
registry's camelCase AgentCard JSON. Results are plain dicts (``MessageToDict``), so assertions
read ``state``, ``parts[0].text`` / ``parts[0].data`` and ``metadata`` directly.
"""
from __future__ import annotations

import asyncio
import json
import queue
import threading
import uuid
import httpx
from a2a.client import ClientConfig, ClientFactory
from a2a.types import AgentCard, Message, Role, SendMessageRequest
from google.protobuf.json_format import MessageToDict, Parse

TASK_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Task-T/v1"
NEGOTIATION_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Negotiation-T/v1"
AUTHORIZATION_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Authorization-T/v1"
NOTIFICATION_T_URI = "https://projects.tmforum.org/a2aproject/telecommunication/extensions/Notification-T/v1"
TEMPLATE_URI_KEY = "templateUri"
NEGOTIATION_CONTEXT_KEY = "negotiationContext"
SDK_EVENT_KEY = "__sdk_event__"

READ_TIMEOUT_SECONDS = 600.0


class A2AError(RuntimeError):
    """The A2A exchange could not be completed."""


def parse_card(card: dict) -> AgentCard:
    try:
        return Parse(json.dumps(card), AgentCard())
    except Exception as exc:  # noqa: BLE001 - surface the card problem to the test
        raise A2AError(f"cannot parse AgentCard {card.get('name')!r}: {exc}") from exc


def build_request(*, text: str | None = None, metadata: dict | None = None,
                  context_id: str | None = None, task_id: str | None = None,
                  extensions: list[str] | None = None) -> SendMessageRequest:
    """A ``SendMessageRequest`` with one text part and A2A-T metadata (None values are dropped)."""
    message = Message(
        message_id=str(uuid.uuid4()),
        context_id=context_id or "",
        task_id=task_id or "",
        role=Role.ROLE_USER,
    )
    if text is not None:
        message.parts.add(text=text)
    if metadata:
        flat = {k: v for k, v in metadata.items() if v is not None}
        if flat:
            message.metadata.update(flat)
    for uri in extensions or []:
        message.extensions.append(uri)
    return SendMessageRequest(message=message)


def _proto_dict(proto) -> dict:
    return MessageToDict(proto, preserving_proto_field_name=False)


class A2AResult:
    """Everything one ``message:stream`` exchange produced, as plain data."""

    def __init__(self) -> None:
        self.events: list[dict] = []  # {"kind": task|message|status_update|artifact_update, "data": {...}}
        self.tasks: list[dict] = []
        self.artifact_updates: list[dict] = []
        self.messages: list[dict] = []
        self.status_updates: list[dict] = []

    def record(self, event) -> None:
        kind = event.WhichOneof("payload")
        data = _proto_dict(getattr(event, kind))
        self.events.append({"kind": kind, "data": data})
        if kind == "task":
            self.tasks.append(data)
        elif kind == "artifact_update":
            self.artifact_updates.append(data)
        elif kind == "message":
            self.messages.append(data)
        elif kind == "status_update":
            self.status_updates.append(data)

    # ---- derived views ----------------------------------------------------

    def states(self) -> list[str]:
        """Task states in arrival order (task snapshots and status updates)."""
        ordered = []
        for event in self.events:
            state = (event["data"].get("status") or {}).get("state")
            if state:
                ordered.append(state)
        return ordered

    def final_state(self) -> str:
        states = self.states()
        if not states:
            raise AssertionError("no task state was received")
        return states[-1]

    def status_messages(self) -> list[dict]:
        """``{"state": ..., "message": {...}}`` for every status update that carries a message."""
        found = []
        for event in self.events:
            if event["kind"] not in ("task", "status_update"):
                continue
            status = event["data"].get("status") or {}
            if status.get("message"):
                found.append({"state": status.get("state"), "message": status["message"]})
        return found

    def artifacts(self) -> list[dict]:
        """Artifacts merged by ``artifactId`` (latest snapshot wins), in first-seen order."""
        merged: dict[str, dict] = {}
        for event in self.events:
            if event["kind"] == "artifact_update":
                artifact = dict(event["data"].get("artifact") or {})
                key = artifact.get("artifactId") or artifact.get("name") or str(len(merged))
                merged.setdefault(key, {}).update(artifact)
            elif event["kind"] == "task":
                for artifact in event["data"].get("artifacts") or []:
                    artifact = dict(artifact)
                    key = artifact.get("artifactId") or artifact.get("name") or str(len(merged))
                    merged.setdefault(key, {}).update(artifact)
        return list(merged.values())

    def artifact(self, name: str) -> dict | None:
        for artifact in self.artifacts():
            if artifact.get("name") == name:
                return artifact
        return None

    @staticmethod
    def artifact_text(artifact: dict) -> str:
        return "".join(str(p.get("text", "")) for p in artifact.get("parts") or [])

    @staticmethod
    def artifact_data(artifact: dict) -> dict | None:
        """The artifact's structured payload: a ``data`` part, or JSON in a text part."""
        parts = artifact.get("parts") or []
        for part in parts:
            if isinstance(part, dict) and "data" in part and isinstance(part["data"], dict):
                return part["data"]
        for part in parts:
            text = part.get("text") if isinstance(part, dict) else None
            if not isinstance(text, str) or not text.strip():
                continue
            try:
                parsed = json.loads(text)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                return parsed
        return None

    @staticmethod
    def _metadata(obj: dict) -> dict:
        return dict(obj.get("metadata") or {})

    def sdk_events(self) -> list[dict]:
        """The Host Agent's ``__sdk_event__`` payloads, in order.

        The Host Agent wraps every SDK event as a task status update whose *event-level*
        ``metadata`` holds the payload (``host_agent/runtime.py`` ``_event_to_task_update``);
        the status message's metadata is read as a fallback.
        """
        events = []
        for event in self.events:
            if event["kind"] not in ("task", "status_update"):
                continue
            data = event["data"]
            message = (data.get("status") or {}).get("message")
            for holder in (data, message):
                if not isinstance(holder, dict):
                    continue
                raw = self._metadata(holder).get(SDK_EVENT_KEY)
                if not isinstance(raw, str):
                    continue
                try:
                    events.append(json.loads(raw))
                except ValueError:
                    events.append({"type": "<unparseable>", "raw": raw})
                break
        return events

    def sdk_types(self) -> list[str]:
        return [str(e.get("type")) for e in self.sdk_events()]

    def dataset_match(self) -> dict | None:
        """``openan.datasetMatch`` of the first artifact that carries it (mockagent instances)."""
        for artifact in self.artifacts():
            raw = self._metadata(artifact).get("openan.datasetMatch")
            if isinstance(raw, str):
                try:
                    return json.loads(raw)
                except ValueError:
                    return {"raw": raw}
        return None


async def _exchange(card: dict, request: SendMessageRequest, *, verify_tls: bool,
                    read_timeout: float, result: A2AResult, on_event=None) -> None:
    agent_card = parse_card(card)
    interfaces = [i.protocol_binding for i in agent_card.supported_interfaces if i.protocol_binding] or ["HTTP+JSON"]
    streaming = bool(agent_card.capabilities and agent_card.capabilities.streaming)
    async with httpx.AsyncClient(verify=verify_tls, timeout=httpx.Timeout(30.0, read=read_timeout)) as http_client:
        config = ClientConfig(httpx_client=http_client, supported_protocol_bindings=interfaces, streaming=streaming)
        client = ClientFactory(config).create(agent_card)
        async with client:
            async for event in client.send_message(request):
                result.record(event)
                if on_event is not None:
                    on_event(result.events[-1])


def send_message(card: dict, request: SendMessageRequest, *, verify_tls: bool = False,
                 read_timeout: float = READ_TIMEOUT_SECONDS) -> A2AResult:
    """Send one message and consume the stream to its end."""
    result = A2AResult()
    try:
        asyncio.run(_exchange(card, request, verify_tls=verify_tls, read_timeout=read_timeout, result=result))
    except (httpx.HTTPError, A2AError) as exc:
        raise A2AError(f"{card.get('name')}: {exc}") from exc
    return result


class Subscription:
    """A long-lived ``message:stream`` exchange read from a background thread.

    Used for Notification-T subscriptions on the SPN workers: the stream stays open until the
    subscriber disconnects, so the test collects pushed artifacts while it runs other calls and
    closes the subscription in teardown.
    """

    def __init__(self, card: dict, request: SendMessageRequest, *, verify_tls: bool = False,
                 read_timeout: float = READ_TIMEOUT_SECONDS):
        self.card = card
        self.request = request
        self.verify_tls = verify_tls
        self.read_timeout = read_timeout
        self.queue: queue.Queue = queue.Queue()
        self.result = A2AResult()
        self._thread = threading.Thread(target=self._run, name="a2a-subscription", daemon=True)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._started = threading.Event()

    def _run(self) -> None:
        async def main():
            self._task = asyncio.current_task()
            try:
                await _exchange(self.card, self.request, verify_tls=self.verify_tls,
                                read_timeout=self.read_timeout, result=self.result,
                                on_event=lambda event: self.queue.put(("event", event)))
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reported to the waiting test
                self.queue.put(("error", exc))
            finally:
                self.queue.put(("done", None))

        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._started.set()
        try:
            self._loop.run_until_complete(main())
        except asyncio.CancelledError:
            pass
        finally:
            self._loop.close()

    def __enter__(self) -> "Subscription":
        self._thread.start()
        self._started.wait(10)
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        if self._loop is not None and self._task is not None:
            self._loop.call_soon_threadsafe(self._task.cancel)
        self._thread.join(15)

    def wait_artifact(self, name: str, *, timeout: float = 120.0) -> dict:
        """Block until an artifact with this name was pushed (bounded); returns the latest snapshot."""
        found: dict = {}
        while True:
            try:
                kind, payload = self.queue.get(timeout=timeout)
            except queue.Empty:
                raise TimeoutError(f"no {name!r} artifact within {timeout:g}s; artifacts so far: "
                                   f"{[a.get('name') for a in self.result.artifacts()]}") from None
            if kind == "error":
                raise A2AError(f"subscription failed: {payload}")
            # The artifact may arrive as a Task snapshot rather than an
            # artifact_update event; the merged result already covers both.
            found = self.result.artifact(name) or found
            if found:
                return found
            if kind == "done":
                raise A2AError(f"subscription ended before the {name!r} artifact; states: {self.result.states()}")
            artifact = (payload.get("data") or {}).get("artifact") or {}
            if artifact.get("name") == name:
                found = artifact
                return found

    def wait_state(self, state: str, *, timeout: float = 60.0) -> None:
        deadline_events = 0
        while True:
            try:
                kind, payload = self.queue.get(timeout=timeout)
            except queue.Empty:
                raise TimeoutError(f"state {state} not reached within {timeout:g}s") from None
            if kind == "error":
                raise A2AError(f"subscription failed: {payload}")
            if kind == "done":
                raise A2AError(f"subscription ended before state {state}")
            if ((payload.get("data") or {}).get("status") or {}).get("state") == state:
                return
            deadline_events += 1
            if deadline_events > 5000:  # pragma: no cover - runaway guard
                raise AssertionError("subscription produced more than 5000 events")

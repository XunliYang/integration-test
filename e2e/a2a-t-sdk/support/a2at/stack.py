"""Stack controller: the stub LLM and the reference agent of one SDK stack, plus the harness CLI that drives them.

``A2AT_STACK_MODE`` selects where the pieces run:

- ``process``: the stub LLM, the Python reference agent and the harness CLI are local processes of the interpreter that
  runs pytest (it needs a2a-t-sdk, a2a-sdk, httpx, python-dotenv and uvicorn) - for development machines.
- ``compose``: they are services of the Compose project ``a2at-sdk``; this host only needs Docker and Compose v2.

The case directory is the only exchange area in both modes: the CLI writes ``events.jsonl`` and the requested outputs
there, the agent appends ``agent.jsonl`` there and the assertions read them from there. This module is the test runner's
side of the harness and uses nothing beyond the standard library.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from a2at import bootstrap
from a2at.bootstrap import BootstrapError
from a2at.config import (AGENT_PORTS, CASE_MOUNT, COMPOSE_FILE, COMPOSE_PROJECT, MOCK_LLM_PORT, SAMPLE_MOUNT, STACK_MODE,
                         STATIC_DIR, SUPPORT_DIR, agent_card_url, agent_port, agent_url, load_json, sdk_env_text,
                         stub_url)
from a2at.fsutil import remove_tree
from a2at.samples import (FAULT_MANAGEMENT, FAULT_MANAGEMENT_SERVICES, RAN_ENERGY_SAVING, RAN_ENERGY_SAVING_SERVICE,
                          copy_sample_tree, sample_env_text, sample_ports)

COMMAND_MODULES = {"a2at-ref-client": "a2at.ref_client", "a2at-ref-check": "a2at.ref_check", "a2at-wait": "a2at.wait",
                   "a2at-ref-bench": "a2at.ref_bench"}
DEFAULT_SCRIPT = "default"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class StackError(RuntimeError):
    """A service did not start, or a harness command could not run."""


@dataclass
class Command:
    argv: list[str]
    code: int
    output: str
    seconds: float

    def __str__(self) -> str:
        return f"$ {' '.join(self.argv)}\nexit={self.code} ({self.seconds:.1f}s)\n{self.output}"


def http(method: str, url: str, body: dict | None = None, timeout: float = 60.0) -> tuple[int, object]:
    """Send one JSON request to a service of the harness; returns the status and the decoded body (HTTP errors included)."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw or b"null")
        except ValueError:
            return error.code, raw.decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        return 0, f"{type(error).__name__}: {error}"


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    # A closed loopback port answers "refused" late on some platforms (Windows retries the SYN for about 2 s), so the
    # leftovers check keeps the timeout short.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def wait_until(predicate, timeout: float, what: str, process: "Process | None" = None) -> None:
    deadline = time.monotonic() + timeout
    last = "no answer"
    while time.monotonic() < deadline:
        if process is not None and process.ended():
            raise StackError(f"{what}: the process exited with code {process.code()}\n{process.tail()}")
        status, payload = predicate()
        if status == 200:
            return
        last = f"status {status} {payload}" if status else str(payload)
        time.sleep(0.25)
    raise StackError(f"{what}: not ready after {timeout:.0f}s ({last})\n{process.tail() if process else ''}")


def python() -> str:
    """The interpreter of every harness process: the virtual environment the session bootstrapped, else this one."""
    return os.environ.get("A2AT_VENV_PYTHON") or sys.executable


def child_env() -> dict[str, str]:
    """Environment of the local processes: this process plus ``support/`` on the module search path."""
    paths = [item for item in (str(SUPPORT_DIR), os.environ.get("PYTHONPATH")) if item]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(paths), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}


def compose_prefix() -> list[str]:
    return ["docker", "compose", "-p", COMPOSE_PROJECT, "-f", str(COMPOSE_FILE)]


def run(argv: list[str], env: dict[str, str] | None = None, timeout: float = 300.0, cwd: Path | None = None) -> Command:
    started = time.monotonic()
    try:
        proc = subprocess.run(argv, cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        code, output = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired as error:
        def text(value) -> str:
            return "" if value is None else value if isinstance(value, str) else value.decode("utf-8", "replace")
        code, output = 124, f"timeout after {timeout:.0f}s\n{text(error.stdout)}{text(error.stderr)}"
    except OSError as error:
        raise StackError(f"cannot run {argv[0]}: {error}") from error
    return Command(argv, code, output, time.monotonic() - started)


class Process:
    """One background service of process mode; its output goes to a log file."""

    def __init__(self, name: str, argv: list[str], log: Path, env: dict[str, str], cwd: Path | None = None):
        self.name = name
        self.argv = argv
        self.log = log
        log.parent.mkdir(parents=True, exist_ok=True)
        self._handle = log.open("w", encoding="utf-8")
        try:
            self.proc = subprocess.Popen(argv, cwd=str(cwd) if cwd else None, env=env, stdout=self._handle, stderr=subprocess.STDOUT)
        except OSError as error:
            self._handle.close()
            raise StackError(f"{name}: cannot start {argv[0]}: {error}") from error

    def ended(self) -> bool:
        return self.proc.poll() is not None

    def code(self) -> int | None:
        return self.proc.returncode

    def tail(self, lines: int = 30) -> str:
        try:
            lines_of_text = self.log.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        return "\n".join(lines_of_text[-lines:])

    def stop(self) -> None:
        if not self.ended():
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        self._handle.close()


class StubLlm:
    """The OpenAI-compatible stub LLM: a process of its own in process mode, the shared ``mock-llm`` service in compose mode."""

    def __init__(self, stack: str = "python", log_dir: Path | None = None):
        self.stack = stack
        self.log_dir = log_dir
        self.process: Process | None = None

    @property
    def url(self) -> str:
        return stub_url(view="host")

    def start(self) -> None:
        if STACK_MODE != "process":
            return
        if port_open(MOCK_LLM_PORT):
            raise StackError(f"port {MOCK_LLM_PORT} is already in use: another stub LLM is running")
        argv = [python(), "-m", "a2at.stubllm", "--host", "127.0.0.1", "--port", str(MOCK_LLM_PORT),
                "--scripts-dir", str(STATIC_DIR / "stub" / self.stack), "--static-dir", str(STATIC_DIR)]
        self.process = Process("mock-llm", argv, (self.log_dir or Path(os.getcwd())) / "stub.log", child_env())
        wait_until(lambda: http("GET", f"{self.url}/health"), 60, "stub LLM", self.process)

    def control(self, **body) -> dict:
        status, payload = http("POST", f"{self.url}/__control", body)
        if status != 200:
            raise StackError(f"stub control {body} answered {status}: {payload}")
        return payload

    def state(self) -> dict:
        return http("GET", f"{self.url}/__control")[1]

    def records(self) -> list[dict]:
        status, payload = http("GET", f"{self.url}/__log")
        if status != 200:
            raise StackError(f"stub log answered {status}: {payload}")
        return payload["records"]

    def reset(self) -> dict:
        """Drop the script and fault overrides and the request log, as every case expects at its end."""
        return self.control(clear=True, stack=self.stack, script=DEFAULT_SCRIPT, fault="none")

    def overridden(self) -> str | None:
        """Description of the override left on the stub, ``None`` when it is in its default state or is not running."""
        state = self.state()
        if not isinstance(state, dict):
            return None
        if state.get("fault") not in (None, "none"):
            return f"stub fault {state['fault']}"
        if state.get("script") != DEFAULT_SCRIPT:
            return f"stub script {state.get('script')}"
        return None

    def stop(self) -> None:
        if self.process is not None:
            self.process.stop()
            self.process = None


class Stack:
    """The reference agent of one stack under test and the harness commands run against it."""

    def __init__(self, stack: str, case_dir: Path, scenario: str = "validate-only", language: str = "en-US",
                 stub: StubLlm | None = None, agent_env: dict[str, str] | None = None):
        if stack not in AGENT_PORTS:
            raise StackError(f"unknown stack {stack!r}")
        self.stack = stack
        self.case_dir = Path(case_dir)
        self.scenario = scenario
        self.language = language
        self.agent_env = dict(agent_env or {})
        self.stub = stub if stub is not None else StubLlm(stack, self.case_dir / "logs")
        self.owns_stub = stub is None
        self.process: Process | None = None
        self.sample_processes: list[Process] = []
        self.sample_services: list[str] = []
        self.samples_used = False
        self.commands: list[Command] = []

    def __enter__(self) -> "Stack":
        return self.start()

    def __exit__(self, *exc_info) -> None:
        self.shutdown()

    # ---- addresses -----------------------------------------------------------------
    @property
    def service(self) -> str:
        return f"a2at-agent-{self.stack}"

    @property
    def url(self) -> str:
        return agent_url(self.stack, "host")

    @property
    def card_url(self) -> str:
        return agent_card_url(self.stack, "host")

    # ---- lifecycle -----------------------------------------------------------------
    def start(self, scenario: str | None = None) -> "Stack":
        """Start the stub LLM and the agent with the scenario of the case; the stub starts in its default state."""
        if scenario is not None:
            self.scenario = scenario
        (self.case_dir / "logs").mkdir(parents=True, exist_ok=True)
        self.stub.start()
        self.stub.reset()
        return self._start_agent()

    def restart(self, scenario: str | None = None) -> "Stack":
        """Stop the agent and start it again, with another scenario when one is given; its evidence log starts empty."""
        self.stop()
        if scenario is not None:
            self.scenario = scenario
        return self._start_agent()

    def load_scenario(self, name: str) -> dict:
        """Switch the scenario of the running agent without a restart."""
        status, payload = http("POST", f"{self.url}/__scenario", {"scenario": name})
        if status != 200:
            raise StackError(f"cannot load scenario {name}: {status} {payload}")
        self.scenario = name
        return payload

    def _start_agent(self) -> "Stack":
        if not (STATIC_DIR / "scenario" / f"{self.scenario}.json").is_file():
            raise StackError(f"no scenario script scenario/{self.scenario}.json")
        overrides = {**load_json(f"scenario/{self.scenario}.json").get("env", {}), **self.agent_env}
        env_path = self.case_dir / "agent.env"
        env_path.write_text(sdk_env_text(language=self.language, **overrides), encoding="utf-8", newline="\n")
        if STACK_MODE == "process":
            if self.stack != "python":
                raise StackError("process mode runs the Python reference agent only; use compose mode for the Java stack")
            argv = [python(), "-m", "a2at.agent.app", "--host", "127.0.0.1", "--port", str(agent_port(self.stack)),
                    "--stack", self.stack, "--scenario", self.scenario, "--env-path", str(env_path),
                    "--evidence", str(self.case_dir / "agent.jsonl"), "--advertise-host", "127.0.0.1"]
            self.process = Process(self.service, argv, self.case_dir / "logs" / "agent.log", child_env())
        else:
            self.compose("up", "-d", "--force-recreate", "--wait", self.service, timeout=900)
        wait_until(lambda: http("GET", f"{self.url}/healthz"), 120, self.service, self.process)
        return self

    def stop(self) -> None:
        """Stop the agent only; the stub LLM keeps running (it is shared in compose mode and owned by the case otherwise)."""
        if self.process is not None:
            self.process.stop()
            self.process = None
        elif STACK_MODE != "process":
            self.compose("rm", "-sf", "--stop", self.service)

    def shutdown(self) -> None:
        """Stop the agent, the sample services and the stub LLM when this stack owns it; the case directory is left in place."""
        self.stop()
        self.stop_samples()
        if self.owns_stub:
            self.stub.stop()

    def get(self, path: str) -> tuple[int, object]:
        return http("GET", f"{self.url}{path}")

    def post(self, path: str, body: dict) -> tuple[int, object]:
        return http("POST", f"{self.url}{path}", body)

    def config(self) -> dict:
        status, payload = self.get("/__config")
        if status != 200:
            raise StackError(f"cannot read the configuration of {self.service}: {status} {payload}")
        return payload

    # ---- harness commands ----------------------------------------------------------
    def client(self, *args: str, timeout: float | None = None) -> Command:
        """Run ``a2at-ref-client`` of this stack; see ``a2at.ref_client`` for the modes."""
        return self.harness("a2at-ref-client", "--stack", self.stack, "--case-dir", self._case_dir, *args, timeout=timeout)

    def check(self, *args: str, timeout: float | None = None) -> Command:
        """Run ``a2at-ref-check``; exit code 0 means that every check passed."""
        return self.harness("a2at-ref-check", "--case-dir", self._case_dir, *args, timeout=timeout)

    @property
    def _case_dir(self) -> str:
        """The case directory as the harness command sees it: a mount in compose mode, the path itself otherwise."""
        return CASE_MOUNT if STACK_MODE != "process" else str(self.case_dir)

    def harness(self, name: str, *args: str, timeout: float | None = None) -> Command:
        """Run one harness command where the case steps say it runs: locally in process mode, in the ``a2at-harness`` container otherwise."""
        timeout = timeout or float(os.getenv("A2AT_COMMAND_TIMEOUT", "600"))
        if STACK_MODE == "process":
            argv = [python(), "-m", COMMAND_MODULES[name], *args]
            command = run(argv, child_env(), timeout)
        else:
            argv = [*compose_prefix(), "run", "--rm", "-T", "-e", f"A2AT_CASE_DIR={CASE_MOUNT}", "a2at-harness", name, *args]
            command = run(argv, self._compose_env(), timeout)
        self.commands.append(command)
        self.append_log("harness.log", f"\n{command}\n")
        return command

    def compose(self, *args: str, timeout: float = 300.0) -> Command:
        """Run ``docker compose`` against the harness project on this host (compose mode)."""
        command = run([*compose_prefix(), *args], self._compose_env(), timeout)
        self.append_log("harness.log", f"\n{command}\n")
        return command

    def _compose_env(self) -> dict[str, str]:
        return {**os.environ, "A2AT_CASE_DIR": str(self.case_dir), "A2AT_SCENARIO": self.scenario, "A2AT_STACK_MODE": "compose"}

    def fetch(self, url: str, expect: int = 200, timeout: float = 120.0, name: str = "fetched.json") -> tuple[int, object]:
        """GET a URL of the harness network until it answers ``expect``; the poll runs on this host in process mode and in the harness container otherwise."""
        if STACK_MODE == "process":
            deadline = time.monotonic() + timeout
            while True:
                status, payload = http("GET", url)
                if status == expect or time.monotonic() > deadline:
                    return status, payload
                time.sleep(0.5)
        waited = self.harness("a2at-wait", "--url", url, "--expect", str(expect), "--timeout", str(int(timeout)))
        if waited.code:
            raise StackError(f"{url} did not answer {expect}: {waited.output.strip()}")
        fetched = self.client("fetch", "--url", url, "--out", name, "--expect", str(expect))
        if fetched.code:
            raise StackError(f"cannot fetch {url}: {fetched.output.strip()}")
        return expect, self.read_json(name)

    # ---- files of the case directory -----------------------------------------------
    def path(self, name: str) -> Path:
        return self.case_dir / name

    def exists(self, name: str) -> bool:
        return self.path(name).exists()

    def read_text(self, name: str) -> str:
        return self.path(name).read_text(encoding="utf-8", errors="replace")

    def read_json(self, name: str):
        return json.loads(self.read_text(name))

    def read_jsonl(self, name: str) -> list[dict]:
        path = self.path(name)
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def events(self, name: str = "events.jsonl") -> list[dict]:
        """The conversation as the client saw it: its own requests (``kind == "request"``) and the agent's events."""
        return self.read_jsonl(name)

    def agent_evidence(self, name: str = "agent.jsonl") -> list[dict]:
        return self.read_jsonl(name)

    def client_evidence(self, name: str = "client.jsonl") -> list[dict]:
        return self.read_jsonl(name)

    def keep(self, source: str, target: str) -> Path:
        """Copy a file of the case directory under a name that survives the next agent restart or client run."""
        copied = shutil.copyfile(self.path(source), self.path(target))
        return Path(copied)

    def append_log(self, name: str, text: str) -> None:
        self.case_dir.mkdir(parents=True, exist_ok=True)
        with self.path(name).open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(text)

    # ---- samples of the Python SDK repository ---------------------------------------
    def sample_tree(self) -> Path:
        """``a2a-t-sample`` as the samples see it: a copy with its own ``.env`` under the case directory in process mode, the directory of the sample image otherwise."""
        if STACK_MODE != "process":
            return Path(SAMPLE_MOUNT)
        tree = self.case_dir / "sample"
        if not (tree / ".env").is_file():
            try:
                copy_sample_tree(bootstrap.source("python") / "a2a-t-sample", tree, sample_env_text())
            except (BootstrapError, FileNotFoundError, OSError) as error:
                raise StackError(f"cannot prepare the samples: {error}") from error
        return tree

    def sample_url(self, role: str) -> str:
        """Base URL of a fault-management sample service on the harness network."""
        port = sample_ports()["registry" if role == "registry" else "server"]
        return f"http://{'127.0.0.1' if STACK_MODE == 'process' else FAULT_MANAGEMENT_SERVICES[role][0]}:{port}"

    def sample_start(self, role: str) -> None:
        """Start one fault-management sample service that runs until stopped (``registry``, ``server``)."""
        service, module = FAULT_MANAGEMENT_SERVICES[role]
        self.samples_used = True
        if STACK_MODE == "process":
            tree = self.sample_tree()
            self.sample_processes.append(Process(service, [python(), "-m", module], self.case_dir / "logs" / f"{service}.log",
                                                  {**child_env(), "PYTHONPATH": str(tree / FAULT_MANAGEMENT / "src")}, cwd=tree))
        else:
            self.compose("up", "-d", "--wait", service, timeout=300)
            self.sample_services.append(service)

    def sample_run(self, service: str, *args: str, env: dict[str, str] | None = None, timeout: float | None = None) -> Command:
        """Run a sample that ends by itself (the fault-management client, the ran-energy-saving demo); its output is kept as ``<service>.log``."""
        self.samples_used = True
        timeout = timeout or float(os.getenv("A2AT_SAMPLE_TIMEOUT", "900"))
        if STACK_MODE == "process":
            tree = self.sample_tree()
            if service == RAN_ENERGY_SAVING_SERVICE:
                command = run([python(), "run_demo.py", *args], {**child_env(), **(env or {})}, timeout, cwd=tree / RAN_ENERGY_SAVING)
            else:
                command = run([python(), "-m", FAULT_MANAGEMENT_SERVICES["client"][1], *args],
                              {**child_env(), "PYTHONPATH": str(tree / FAULT_MANAGEMENT / "src"), **(env or {})}, timeout, cwd=tree)
        else:
            extra = [item for key, value in (env or {}).items() for item in ("-e", f"{key}={value}")]
            command = run([*compose_prefix(), "run", "--rm", "-T", *extra, service, *args], self._compose_env(), timeout)
        self.commands.append(command)
        self.append_log("harness.log", f"\n{command}\n")
        self.path(f"{service}.log").write_text(command.output, encoding="utf-8", newline="\n")
        return command

    def sample_log(self, role: str) -> str:
        """What a running sample service has printed so far."""
        service = FAULT_MANAGEMENT_SERVICES[role][0]
        if STACK_MODE == "process":
            return self.read_text(f"logs/{service}.log")
        return self.compose("logs", "--no-log-prefix", "--tail", "2000", service).output

    def stop_samples(self) -> None:
        for process in self.sample_processes:
            process.stop()
        self.sample_processes = []
        if self.sample_services and STACK_MODE != "process":
            self.compose("rm", "-sf", "--stop", *self.sample_services)
            self.sample_services = []

    # ---- failure scene, cleanup ----------------------------------------------------
    def capture_scene(self, destination: Path) -> list[Path]:
        """Save what a failed case leaves behind: the case directory without the SDK env files, the stub request log and the Compose state."""
        destination.mkdir(parents=True, exist_ok=True)
        saved = []
        if self.case_dir.is_dir():
            # The SDK env files hold the LLM key; the sample tree is a copy of the SDK repository.
            shutil.copytree(self.case_dir, destination / "case", ignore=shutil.ignore_patterns("*.env", "sample"), dirs_exist_ok=True)
            saved.append(destination / "case")
        try:
            (destination / "stub-log.json").write_text(json.dumps(self.stub.records(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            saved.append(destination / "stub-log.json")
        except (StackError, OSError, TypeError, ValueError) as error:
            self.append_log("harness.log", f"\ncapture_scene: stub log unavailable: {error}\n")
        if STACK_MODE != "process":
            for label, args in (("compose-ps", ("ps", "-a")), ("compose-logs", ("logs", "--no-log-prefix", "--tail", "400", self.service, "mock-llm"))):
                command = self.compose(*args)
                (destination / f"{label}.log").write_text(command.output, encoding="utf-8", newline="\n")
                saved.append(destination / f"{label}.log")
        return saved

    def leftovers(self) -> list[str]:
        """What the case still occupies: its directory, the agent, the sample services, and the stub LLM when the case owns it."""
        found = []
        if self.case_dir.exists():
            found.append(f"case directory {self.case_dir}")
        if STACK_MODE == "process":
            if port_open(agent_port(self.stack)):
                found.append(f"{self.service} still listening on port {agent_port(self.stack)}")
            if self.owns_stub and port_open(MOCK_LLM_PORT):
                found.append(f"stub LLM still listening on port {MOCK_LLM_PORT}")
            if self.samples_used:
                for role, port in sample_ports().items():
                    if port_open(port):
                        found.append(f"sample {role} service still listening on port {port}")
        else:
            names = ",".join(sorted({self.service, *self.sample_services}))
            command = self.compose("ps", "-a", "-q", names)
            if command.code != 0:
                found.append(f"cannot list the containers of {names}: {command.output.strip()[-300:]}")
            elif command.output.strip():
                found.append(f"containers {names}")
        override = self.stub.overridden()
        if override:
            found.append(override)
        return found

    def clean(self) -> list[str]:
        """Remove everything the case started and wrote; returns what is left, which a passing case asserts to be nothing."""
        try:
            self.shutdown()
        except StackError as error:
            self.append_log("harness.log", f"\nclean: {error}\n")
        try:
            self.stop_samples()
        except StackError as error:
            self.append_log("harness.log", f"\nclean: {error}\n")
        if not self.owns_stub:
            # The shared service of compose mode must return to its default state; a stub this case owned is already stopped.
            try:
                self.stub.reset()
            except StackError as error:
                self.append_log("harness.log", f"\nclean: {error}\n")
        try:
            remove_tree(self.case_dir)
        except OSError as error:
            self.append_log("harness.log", f"\nclean: cannot delete {self.case_dir}: {error}\n")
        return self.leftovers()

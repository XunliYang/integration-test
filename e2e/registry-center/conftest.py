"""Process-level registry-center instances for the 26-winter case table.

The case table is written against a deployed registry-center. This harness
brings the service up as a local process instead, one instance per
configuration, so cases that differ only in persistence mode or broadcast
switches run against isolated working directories and ports.

The environment-variable recipe is the one the repository's own
tests/test_isolated_service_startup.py uses: REGISTRY_* overrides the
matching configuration key and the static Bearer credential is provisioned as
an HMAC-SHA256 digest, never as a plaintext token.
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import requests

# Where prepare.py puts the source, Neo4j, the Java runtime and the browsers.
# Everything below defaults relative to it; each piece can still be set alone.
E2E_HOME = Path(os.environ.get("RC_E2E_HOME") or Path.home() / ".cache" / "rc-e2e")
# Playwright looks the browsers up through this variable. Without it the
# management app cases skip silently, so it is filled in from the default.
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(E2E_HOME / "pw-browsers"))
SRC = Path(os.environ.get("RC_SRC", E2E_HOME / "src"))
# The service runs on the interpreter that runs pytest, i.e. the suite's own venv.
PY = Path(os.environ.get("RC_PYTHON", sys.executable))
PG_PORT = int(os.environ.get("RC_PG_PORT", "15432"))
PG_HOME = Path(os.environ.get("RC_PG_HOME", "/opt/rc-pg"))
MYSQL_HOME = Path(os.environ.get("RC_MYSQL_HOME", "/opt/rc-mysql"))
MYSQL_BASEDIR = MYSQL_HOME / "mysql-8.0.44-linux-glibc2.17-x86_64-minimal"
MYSQL_DATADIR = MYSQL_HOME / "data"
MYSQL_PORT = int(os.environ.get("RC_MYSQL_PORT", "13306"))
# Set by the fixture on the loopback-only test server it starts; override through RC_MYSQL_PASSWORD.
MYSQL_PASSWORD = os.environ.get("RC_MYSQL_PASSWORD", "e2e-mysql-secret")
TOKEN = "e2e-process-vendor-token"
HMAC_SECRET = "e2e-process-hmac-secret"
ORG = "test-org"
OPERATOR = "e2e-operations"  # identity of the static Bearer credential the harness provisions
NEO4J_PASSWORD = "e2e-graph-secret"
NEO4J_HOME = Path(os.environ.get("RC_NEO4J_HOME", E2E_HOME / "neo4j" / "neo4j-community-5.26.14"))
NEO4J_JAVA = Path(os.environ.get("RC_JAVA_HOME", E2E_HOME / "jre" / "jdk-21.0.13.1+2-jre"))
NEO4J_BOLT = "bolt://127.0.0.1:17687"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _token_digest(token: str = TOKEN, secret: str = HMAC_SECRET) -> str:
    return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()


@dataclass
class Registry:
    """One registry-center process bound to its own working directory."""

    persistence: str = "file"
    port: int = field(default_factory=free_port)
    heartbeat: dict[str, Any] = field(default_factory=dict)
    broadcast: dict[str, Any] = field(default_factory=dict)
    agent_approval: bool = False
    # token (the repository's compose default) requires a Bearer credential on
    # every registry route; certificate is the management app's own contract
    # (api.js: "Auth is mTLS handled by the browser; no bearer token").
    identity_mode: str = "token"
    use_vectordb: bool = False
    db_profile: dict[str, Any] | None = None
    knowledge_graph: bool = False
    signing: bool = False
    embed_url: str | None = None
    extra_env: dict[str, str] = field(default_factory=dict)
    extra_conf: dict[str, str] = field(default_factory=dict)
    neo4j_uri: str | None = None
    launcher: Path | None = None
    _launcher_args: list[str] = field(default_factory=list)
    env_overrides: dict[str, str] = field(default_factory=dict)
    drop_env: tuple[str, ...] = ()
    proc: subprocess.Popen | None = None
    workdir: Path | None = None
    log_path: Path | None = None

    # ---- lifecycle -------------------------------------------------------
    def start(self, workroot: Path, *, name: str, expect_up: bool = True, timeout: float = 90.0) -> "Registry":
        self.workdir = workroot / name
        self.workdir.mkdir(parents=True)
        self._copy_tree()
        self._write_db_profile()
        self.provision_token()
        if self.signing:
            self._provision_signing()
        return self._launch(name, expect_up=expect_up, timeout=timeout)

    def _launch(self, name: str, *, expect_up: bool = True, timeout: float = 90.0) -> "Registry":
        self.log_path = self.workdir / "registry.log"
        env = self._build_env()
        log = open(self.log_path, "w", encoding="utf-8")
        cmd = [str(PY), "-m", "agent_registry.start"]
        if self.launcher:
            # An extension entry point registers in-process handlers through the
            # documented HandlerRegistry API and then runs the normal start module.
            cmd = [str(PY), str(self.launcher), *self._launcher_args]
        self.proc = subprocess.Popen(cmd, cwd=self.workdir, env=env,
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )
        if expect_up:
            deadline = time.time() + timeout
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    break
                try:
                    if requests.get(self.url("/health"), timeout=2, verify=False).status_code == 200:
                        return self
                except requests.RequestException:
                    pass
                time.sleep(0.5)
            tail = self.log_tail(40)
            self.stop()
            raise RuntimeError(f"registry {name} did not become healthy; log tail:\n{tail}")
        return self

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            pgid = os.getpgid(self.proc.pid)
            try:
                os.killpg(pgid, signal.SIGTERM)
                self.proc.wait(timeout=15)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.proc.wait(timeout=5)
        self.proc = None

    def restart(self, *, expect_up: bool = True) -> "Registry":
        """Restart the process on the same working directory.

        State under the working directory (records in file mode, the Milvus
        database, logs) survives, the way it does across a service restart on
        a host; only the launcher is swapped, which is how a case moves between
        a custom handler set and the default one.
        """
        if self.workdir is None:
            raise RuntimeError("instance was never started")
        self.stop()
        self.launcher = None
        # Configuration edited by the case is what the relaunched process reads,
        # so the connection profile is rendered again for the current mode.
        self._write_db_profile()
        return self._launch(self.workdir.name, expect_up=expect_up)

    # ---- transport -------------------------------------------------------
    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def url(self, path: str) -> str:
        return self.base + path

    def headers(self, **extra: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {TOKEN}", **extra}

    def request(self, method: str, path: str, *, expect: int | None = None, **kw: Any) -> requests.Response:
        kw.setdefault("headers", self.headers())
        kw.setdefault("timeout", 15)
        r = requests.request(method, self.url(path), **kw)
        if expect is not None and r.status_code != expect:
            raise AssertionError(f"{method} {path} -> {r.status_code}, expected {expect}: {r.text[:400]}")
        return r

    get = lambda self, path, **kw: self.request("GET", path, **kw)  # noqa: E731
    post = lambda self, path, **kw: self.request("POST", path, **kw)  # noqa: E731
    put = lambda self, path, **kw: self.request("PUT", path, **kw)  # noqa: E731
    delete = lambda self, path, **kw: self.request("DELETE", path, **kw)  # noqa: E731

    def sql(self, query: str) -> list[tuple]:
        """Run a read-only query against the SQL backend the instance uses."""
        if self.persistence == "sqlite":
            import sqlite3
            db = self.workdir / self.db_profile["path"]
            with sqlite3.connect(db) as con:
                return con.execute(query).fetchall()
        if self.persistence == "mysql":
            import pymysql
            p = self.db_profile
            con = pymysql.connect(host=p["host"], port=p["port"], database=p["database"], user=p["user"],
                                  password=p.get("password", ""), charset="utf8mb4", connect_timeout=5)
            try:
                with con.cursor() as cur:
                    cur.execute(query)
                    return [tuple(r) for r in cur.fetchall()]
            finally:
                con.close()
        if self.persistence in ("postgresql", "gauss"):
            import psycopg2
            p = self.db_profile
            con = psycopg2.connect(host=p["host"], port=p["port"], dbname=p["database"], user=p["user"], password=p.get("password", ""))
            try:
                with con.cursor() as cur:
                    cur.execute(query)
                    return cur.fetchall()
            finally:
                con.close()
        raise NotImplementedError(self.persistence)

    def log_text(self) -> str:
        return self.log_path.read_text(encoding="utf-8", errors="replace") if self.log_path and self.log_path.exists() else ""

    def log_tail(self, n: int = 30) -> str:
        return "\n".join(self.log_text().splitlines()[-n:])

    # ---- internals -------------------------------------------------------
    def _copy_tree(self) -> None:
        for item in ("agent_registry", "common", "samples"):
            shutil.copytree(SRC / item, self.workdir / item, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for item in ("etc", "data", "log"):
            (self.workdir / item).mkdir(exist_ok=True)
        conf = self.workdir / "etc" / "conf"
        # Deploy from the public template: server.conf.example declares every
        # overridable key (app_config reads it for the REGISTRY_* override allow-list)
        # and carries the ${INTEGRATION_*} placeholders the shipped server.conf lacks.
        shutil.copytree(SRC / "etc" / "conf", conf, dirs_exist_ok=True)
        shutil.copy2(conf / "server.conf.example", conf / "server.conf")
        self._apply_extra_conf(conf)
        # The template references certificate paths for HTTPS deployments; the
        # harness runs plain HTTP, so point them at placeholders that do not exist
        # only where the service tolerates their absence.
        cfg = self.workdir / "etc" / "config"
        cfg.mkdir(exist_ok=True)
        if self.embed_url:
            # The model file is required: chat/embed have no environment-only fallback.
            (cfg / "models.yaml").write_text(
                "models:\n  chat:\n    provider: openai_compatible\n    model: e2e-mock\n"
                f"    url: {self.embed_url}/chat/completions\n    api_key_env: LLM_CHAT_API_KEY\n    timeout: 60\n    verify_ssl: false\n"
                "  embed:\n    provider: openai_compatible\n    model: e2e-mock\n"
                f"    url: {self.embed_url}/embeddings\n    api_key_env: LLM_EMBED_API_KEY\n    timeout: 60\n    verify_ssl: false\n",
                encoding="utf-8")
        # The signing material referenced by the shipped server.conf.
        for sub in ("ssl", "sign_cert"):
            if (SRC / "etc" / sub).exists():
                shutil.copytree(SRC / "etc" / sub, self.workdir / "etc" / sub, dirs_exist_ok=True)

    def _apply_extra_conf(self, conf: Path) -> None:
        """Write explicit configuration lines the way an operator would.

        Keys the public template does not declare cannot be overridden through
        REGISTRY_* (the override allow-list is read from the template), so a
        case that needs one appends it to the deployed configuration file.
        server.conf holds switches and deployment settings; server.properties
        holds operating parameters and business policies (the graph operator
        list and rate limit live there); persistence.conf holds storage policy.
        """
        files = {"server": conf / "server.conf", "persistence": conf / "persistence.conf",
                 "properties": conf / "server.properties"}
        for key, value in self.extra_conf.items():
            target = files["persistence" if key.startswith("persistence.") else
                           "properties" if key.startswith(("knowledge_graph.allowed", "knowledge_graph.ratelimit")) else "server"]
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(f"{key}={value}\n")

    def _write_db_profile(self) -> None:
        dbdir = self.workdir / "etc" / "conf" / "db"
        if self.knowledge_graph:
            # neo4j.json carries no secret: the password only travels through the
            # environment variable named by the connection profile.
            dbdir.mkdir(parents=True, exist_ok=True)
            (dbdir / "neo4j.json").write_text(json.dumps({"uri": self.neo4j_uri, "user": "neo4j"}), encoding="utf-8")
            self.extra_env.setdefault("REGISTRY_NEO4J_PASSWORD", NEO4J_PASSWORD)
        if not self.db_profile and not (self.persistence == "milvus" or self.use_vectordb):
            return
        if self.persistence == "milvus" or self.use_vectordb:
            (self.workdir / "etc" / "conf" / "db").mkdir(parents=True, exist_ok=True)
            (self.workdir / "etc" / "conf" / "db" / "milvus.json").write_text(
                json.dumps({"uri": str(self.workdir / "data" / "milvus_demo.db"), "description": "Milvus DB Service", "version": "milvus-lite"}),
                encoding="utf-8")
            if self.persistence == "milvus":
                return
        if self.persistence not in {"postgresql", "gauss", "mysql", "sqlite"}:
            return
        brand = {"postgresql": "postgresql", "gauss": "gaussdb", "mysql": "mysql", "sqlite": "sqlite"}[self.persistence]
        allowed = {"host", "port", "database", "user", "password_env", "pool_min", "pool_max", "connect_timeout", "path"}
        body = {k: v for k, v in self.db_profile.items() if k in allowed}
        (self.workdir / "etc" / "conf" / "db").mkdir(parents=True, exist_ok=True)
        (self.workdir / "etc" / "conf" / "db" / f"{brand}.json").write_text(json.dumps(body), encoding="utf-8")

    def _provision_signing(self) -> None:
        """Self-signed RSA material for the AgentCard signer.

        Mirrors tests/test_transport_identity_contract._materials: PEM cert and
        PKCS8 key, empty password file. The repository ships no etc/sign_cert.
        """
        import datetime
        import ipaddress
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
        d = self.workdir / "etc" / "sign_cert"
        d.mkdir(parents=True, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(minutes=1)).not_valid_after(now + datetime.timedelta(days=1))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
                .sign(key, hashes.SHA256()))
        (d / "sign.cer").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (d / "sign_key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        (d / "cert_pwd").write_text("")

    def _build_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("REGISTRY_", "DB_", "MYSQL_", "INTEGRATION_", "PERSISTENCE_", "GAUSS_"))}
        env.update(
            PYTHONPATH=str(self.workdir), PYTHON_DOTENV_DISABLED="1",
            REGISTRY_IP="127.0.0.1", REGISTRY_PORT=str(self.port),
            REGISTRY_ENABLE_HTTPS="false", REGISTRY_VERIFY_CLIENT="false",
            REGISTRY_OWNER_IDENTITY_MODE=self.identity_mode,
            REGISTRY_INTEGRATION_AUTH_MODE="static_bearer" if self.identity_mode == "token" else "mtls",
            INTEGRATION_FINGERPRINT_KEY="e2e-fingerprint-key", INTEGRATION_TOKEN_HMAC_KEY=HMAC_SECRET,
            REGISTRY_AGENT_APPROVAL_ENABLED=str(self.agent_approval).lower(),
            REGISTRY_SIGNATURE_VALIDATION_ENABLED="false", REGISTRY_OWNER_ISOLATION_ENABLED="false",
            PERSISTENCE_MODE=self.persistence, REGISTRY_USE_VECTORDB=str(self.use_vectordb).lower(),
            REGISTRY_JWK_CERT_PATH="", REGISTRY_JWK_PRIVATE_KEY_PATH="", REGISTRY_JWK_PRIVATE_KEY_PASSWORD="",
            REGISTRY_REGISTRY_SIGN_ENABLED=str(self.signing).lower(),
        )
        if self.embed_url:
            env.update(LLM_CHAT_API_KEY="e2e-mock-key", LLM_EMBED_API_KEY="e2e-mock-key")
        if self.signing:
            env.update(
                REGISTRY_JWK_CERT_PATH="etc/sign_cert/sign.cer",
                REGISTRY_JWK_PRIVATE_KEY_PATH="etc/sign_cert/sign_key.pem",
                REGISTRY_JWK_PRIVATE_KEY_PASSWORD="etc/sign_cert/cert_pwd",
            )
        hb = {"enabled": True, **self.heartbeat}
        env["REGISTRY_HEARTBEAT_ENABLED"] = str(hb.pop("enabled")).lower()
        for k, v in hb.items():
            env[f"REGISTRY_HEARTBEAT_{k.upper().replace('.', '_')}"] = str(v)
        bc = {"enabled": True, **self.broadcast}
        env["REGISTRY_BROADCAST_ENABLED"] = str(bc.pop("enabled")).lower()
        for k, v in bc.items():
            env[f"REGISTRY_BROADCAST_{k.upper().replace('.', '_')}"] = str(v)
        env["REGISTRY_KNOWLEDGE_GRAPH_ENABLED"] = str(self.knowledge_graph).lower()
        if self.db_profile and self.db_profile.get("password_env"):
            # database_config.py rejects literal secrets in db/<profile>.json; the
            # password is supplied through the environment variable it names.
            env[self.db_profile["password_env"]] = self.db_profile.get("password", "e2e-db-secret")
        env.update(self.extra_env)
        for k in self.drop_env:
            env.pop(k, None)
        return env

    def provision_token(self) -> None:
        """Write the credential file the static Bearer provider reads."""
        cred = self.workdir / "etc" / "conf" / "integration_credentials.conf"
        cred.write_text(
            # nms_oss is the operations role the public template provisions for
            # registry administration; vendor_agent cannot read health or cards.
            "credential.e2eops.identity=e2e-operations\ncredential.e2eops.role=nms_oss\n"
            f"credential.e2eops.token_hash={_token_digest()}\n", encoding="utf-8",
        )


# ---------------------------------------------------------------------------
# Pytest fixtures
# ---------------------------------------------------------------------------
class _EmbedHandler(BaseHTTPRequestHandler):
    """Deterministic OpenAI-compatible /v1/embeddings.

    The vector is a fixed 1024-dim function of the input text, so the same
    description always yields the same vector and a case can assert on the
    entity rather than on a model. Also answers /v1/chat/completions with a
    fixed JSON body for the semantic-query path.
    """

    dim = 1024

    def log_message(self, *a):  # keep the test output clean
        pass

    def _vector(self, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [((h[i % len(h)] ^ (i * 31)) & 0xFF) / 255.0 - 0.5 for i in range(self.dim)]
        norm = sum(x * x for x in raw) ** 0.5 or 1.0
        return [x / norm for x in raw]

    def _select(self, prompt: str) -> str:
        """Answer the agent-selection prompt by selecting every candidate offered.

        The server places the candidate list between "Available Agents:" and
        "Analyze the user's task"; echoing it as the requested name/organization
        array keeps the model deterministic, so the only thing a case observes
        is the server-side filter that runs after the selection.
        """
        start = prompt.find("Available Agents:")
        end = prompt.find("Analyze the user's task")
        if start == -1:
            return "[]"
        raw = prompt[start + len("Available Agents:"): end if end != -1 else None]
        try:
            agents = json.loads(raw)
        except ValueError:
            return "[]"
        return json.dumps([{"name": a["name"], "organization": a.get("organization", "")} for a in agents])

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path.endswith("/embeddings"):
            inp = body.get("input", "")
            texts = inp if isinstance(inp, list) else [inp]
            payload = {"object": "list", "model": body.get("model", "mock"), "usage": {"total_tokens": 0},
                       "data": [{"object": "embedding", "index": i, "embedding": self._vector(str(t))} for i, t in enumerate(texts)]}
        elif self.path.endswith("/chat/completions"):
            msg = str((body.get("messages") or [{}])[-1].get("content", ""))
            payload = {"id": "mock", "object": "chat.completion", "model": body.get("model", "mock"),
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": self._select(msg)},
                                    "finish_reason": "stop"}]}
        else:
            payload = {"error": "unknown path"}
        out = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class _ChatHandler(_EmbedHandler):
    """Alias kept for readability at call sites that only need chat."""


# ---- progress on the terminal and a run log under evidence/ ------------------
LOG_DIR = Path(__file__).resolve().parent.parent / "evidence" / "registry-center"
LOG_FILE = LOG_DIR / "test-run.log"


def _setup_logging():
    """File logging so a detached run still leaves a readable trace. The
    terminal is written through pytest's terminalreporter instead (see _say),
    which is the same stream -v uses and is not captured by the fixtures."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("rc-e2e")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    fh = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


log = _setup_logging()

_session_start = None
_total_items = 0
# one list per registry_factory fixture instance, in creation order
_started_instances: list[list["Registry"]] = []
_outcomes = {"passed": 0, "failed": 0, "errored": 0, "skipped": 0}


def _say(session, line: str) -> None:
    """One progress line on the terminal and one in the run log."""
    log.info("%s", line)
    reporter = session.config.pluginmanager.getplugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(line)


def _stamp() -> str:
    return time.strftime("%H:%M:%S")


def pytest_sessionstart(session):
    global _session_start
    _session_start = time.time()
    log.info("=" * 60)
    log.info("TEST SESSION START")
    reporter = session.config.pluginmanager.getplugin("terminalreporter")
    if reporter is not None:
        reporter.write_sep("=", "TEST SESSION START", bold=True)


def pytest_collection_finish(session):
    global _total_items
    _total_items = len(session.items)
    log.info("collected %d items", _total_items)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    idx = item.session.items.index(item) + 1 if item in item.session.items else 0
    pct = (idx / _total_items * 100) if _total_items else 0
    _say(item.session, "[%s] [%3d%%] START %s" % (_stamp(), pct, item.nodeid))


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item):
    _say(item.session, "[%s] END   %s" % (_stamp(), item.nodeid))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
    if report.when == "call" and report.failed:
        _keep_service_log(item)
    elif report.when == "teardown":
        _started_instances.clear()


def _keep_service_log(item) -> None:
    """Copy the service log of a failed case into evidence/, with secrets masked."""
    started = [reg for instances in _started_instances for reg in instances if reg.proc is not None]
    if not started:
        return
    out = LOG_DIR / (item.nodeid.replace("::", "-").replace("/", "-") + "-registry.log")
    try:
        out.write_text("\n".join(f"--- port {reg.port} ---\n{reg.log_text()}" for reg in started),
                       encoding="utf-8")
    except OSError as exc:
        log.warning("could not keep the service log of %s: %s", item.nodeid, exc)
        return
    _say(item.session, "service log kept: %s" % out)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logreport(report):
    if report.when == "call":
        outcome = "passed" if report.passed else "failed" if report.failed else "skipped"
        line = "%-7s %s (%.1fs)" % (outcome.upper(), report.nodeid, report.duration)
    elif report.when == "setup" and report.skipped:
        outcome = "skipped"
        reason = report.longreprtext.splitlines()[-1] if hasattr(report, "longreprtext") else ""
        # pytest renders a skip as a tuple repr; the message is the last quoted string
        if reason.startswith("('"):
            reason = reason.split("'", 4)[-2] if reason.count("'") >= 4 else reason
        line = "SKIPPED %s: %s" % (report.nodeid, reason[:120])
    elif report.when == "setup" and report.failed:
        outcome = "errored"
        line = "ERROR %s at setup" % report.nodeid
    elif report.when == "teardown" and report.failed:
        log.error("ERROR %s at teardown", report.nodeid)
        return
    else:
        return
    _outcomes[outcome] += 1
    log.info("%s", line)


def pytest_sessionfinish(session):
    elapsed = time.time() - _session_start if _session_start else 0
    _say(session, "TEST SESSION END  elapsed=%.1fs  collected=%d  passed=%d failed=%d errored=%d skipped=%d"
         % (elapsed, _total_items, _outcomes["passed"], _outcomes["failed"],
            _outcomes["errored"], _outcomes["skipped"]))


@pytest.fixture(scope="session")
def embed_server():
    """Session-scoped local embedding/chat endpoint."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _EmbedHandler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield {"base": f"http://127.0.0.1:{srv.server_address[1]}/v1", "dim": 1024}
    srv.shutdown()


@pytest.fixture(scope="session")
def workroot(tmp_path_factory):
    root = tmp_path_factory.mktemp("rc")
    yield root
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def registry_factory(workroot, request, embed_server):
    """Start registry-center instances; every instance is stopped on teardown."""
    if not (SRC / "agent_registry" / "start.py").exists():
        pytest.skip(f"registry-center source is not at {SRC}; run e2e/registry-center/prepare.py")
    started: list[Registry] = []
    _started_instances.append(started)  # for _keep_service_log

    def _make(name: str, **kw: Any) -> Registry:
        reg = Registry(**kw)
        reg.workdir = workroot / f"{request.node.name[:40]}-{name}"
        reg.workdir.mkdir(parents=True)
        if (reg.use_vectordb or request.node.get_closest_marker("needs_model")) and not reg.embed_url:
            reg.embed_url = embed_server["base"]  # must precede _copy_tree: it renders models.yaml
        reg._copy_tree()
        reg._write_db_profile()
        reg.provision_token()
        if reg.signing:
            reg._provision_signing()
        reg._launch(name)
        started.append(reg)
        return reg

    yield _make
    for reg in started:
        reg.stop()



@pytest.fixture(scope="session")
def pg_server():
    """A process-level PostgreSQL 14 server for the SQL-backed persistence cases.

    The binaries are the zonky embedded-postgres build (no container runtime),
    installed under /opt/rc-pg. PostgreSQL refuses to run as root, so the data
    directory is owned by `nobody` and the server is started through sudo.
    The server is session-scoped: one initdb, every case gets its own database.
    """
    bindir = PG_HOME / "bin"
    data = PG_HOME / "data"
    if not (bindir / "postgres").exists():
        pytest.skip(f"PostgreSQL server binaries are not installed under {PG_HOME}")
    pg_ctl = ["sudo", "-u", "nobody", str(bindir / "pg_ctl"), "-D", str(data)]
    opts = f"-p {PG_PORT} -k {PG_HOME}/run -c listen_addresses=127.0.0.1"
    if not (data / "PG_VERSION").exists():
        data.mkdir(parents=True, exist_ok=True)
        subprocess.run(["chown", "nobody:nobody", str(data)], check=True)
        subprocess.run(["sudo", "-u", "nobody", str(bindir / "initdb"), "-D", str(data), "-A", "trust",
                        "-U", "postgres", "--no-locale", "-E", "UTF8"], check=True, capture_output=True)
    subprocess.run(pg_ctl + ["-o", opts, "-l", str(data / "server.log"), "-w", "start"], check=True, capture_output=True)
    import psycopg2
    deadline = time.time() + 30
    while True:
        try:
            con = psycopg2.connect(host="127.0.0.1", port=PG_PORT, user="postgres", dbname="postgres", connect_timeout=3)
            con.close()
            break
        except psycopg2.Error:
            if time.time() > deadline:
                raise
            time.sleep(0.5)
    yield {"host": "127.0.0.1", "port": PG_PORT, "user": "postgres", "password": "", "password_env": "RC_PG_PASSWORD", "bindir": str(bindir)}
    subprocess.run(pg_ctl + ["-w", "stop", "-m", "fast"], check=False, capture_output=True)


@pytest.fixture
def pg_db(pg_server, request):
    """A fresh database name for one case; created by the service on startup."""
    name = f"rc_{request.node.name[:30]}".replace("-", "_").replace("[", "").replace("]", "")
    name = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in name).lower()
    yield {**pg_server, "database": name}
    import psycopg2
    con = psycopg2.connect(host="127.0.0.1", port=PG_PORT, user="postgres", dbname="postgres", connect_timeout=5)
    con.autocommit = True  # DROP DATABASE is not allowed inside a transaction block
    try:
        with con.cursor() as cur:
            # The service holds a connection pool; terminate it before dropping.
            cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()", (name,))
            cur.execute(f'DROP DATABASE IF EXISTS "{name}"')
    finally:
        con.close()


@pytest.fixture(scope="session")
def mysql_server():
    """A process-level MySQL 8 server for the MySQL persistence cases.

    The binaries are MySQL's generic Linux build (no container runtime),
    installed under /opt/rc-mysql. mysqld refuses to run as root, so the data
    directory is owned by `nobody` and the server is started through sudo.
    One data directory for the session; every case gets its own database.
    """
    mysqld = MYSQL_BASEDIR / "bin" / "mysqld"
    if not mysqld.exists():
        pytest.skip(f"MySQL server binaries are not installed under {MYSQL_HOME}")
    import pymysql

    def admin(sql, user="root", password=""):
        con = pymysql.connect(host="127.0.0.1", port=MYSQL_PORT, user=user, password=password,
                              autocommit=True, charset="utf8mb4", connect_timeout=3)
        try:
            with con.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()
        finally:
            con.close()

    def listening():
        try:
            admin("SELECT 1")
            return True
        except pymysql.err.Error:
            return False

    run = MYSQL_DATADIR.parent / "run"
    started = False
    if not listening():
        if not (MYSQL_DATADIR / "mysql").exists():
            MYSQL_DATADIR.mkdir(parents=True, exist_ok=True)
            run.mkdir(parents=True, exist_ok=True)
            subprocess.run(["chown", "-R", "nobody:nobody", str(MYSQL_DATADIR), str(run)], check=True)
            subprocess.run(["sudo", "-u", "nobody", str(mysqld), "--no-defaults", "--initialize-insecure",
                            f"--basedir={MYSQL_BASEDIR}", f"--datadir={MYSQL_DATADIR}",
                            f"--log-error={run}/init.log"], check=True, capture_output=True)
        subprocess.run(["sudo", "-u", "nobody", str(mysqld), "--no-defaults", f"--basedir={MYSQL_BASEDIR}",
                        f"--datadir={MYSQL_DATADIR}", f"--port={MYSQL_PORT}", "--bind-address=127.0.0.1",
                        f"--socket={run}/mysqld.sock", f"--pid-file={run}/mysqld.pid", "--mysqlx=OFF",
                        f"--log-error={run}/error.log", "--skip-log-bin", "--daemonize"],
                       check=True, capture_output=True)
        started = True
        deadline = time.time() + 30
        while not listening():
            if time.time() > deadline:
                raise RuntimeError(f"mysqld did not come up; see {run}/error.log")
            time.sleep(0.5)
    # The service's profile names this user; it needs CREATE on the registry schema.
    admin(f"CREATE USER IF NOT EXISTS 'a2a_user'@'127.0.0.1' IDENTIFIED BY '{MYSQL_PASSWORD}'")
    admin("GRANT ALL ON *.* TO 'a2a_user'@'127.0.0.1'")
    yield {"host": "127.0.0.1", "port": MYSQL_PORT, "user": "a2a_user", "password": MYSQL_PASSWORD,
           "password_env": "MYSQL_PASSWORD", "bindir": str(MYSQL_BASEDIR / "bin")}
    if started:
        admin(f"DROP USER IF EXISTS 'a2a_user'@'127.0.0.1'")
        pid = int((run / "mysqld.pid").read_text())
        os.kill(pid, 15)
        deadline = time.time() + 30
        while listening() and time.time() < deadline:
            time.sleep(0.5)


@pytest.fixture
def mysql_db(mysql_server, request):
    """A fresh database name for one case; created by the service on startup."""
    name = f"rc_{request.node.name[:30]}".replace("-", "_").replace("[", "").replace("]", "")
    name = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in name).lower()
    yield {**mysql_server, "database": name}
    import pymysql
    con = pymysql.connect(host="127.0.0.1", port=MYSQL_PORT, user="root", password="", autocommit=True)
    try:
        with con.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{name}`")
    finally:
        con.close()


# Source of the launcher written by graph_operator_launcher.
# The main-port default AUTHENTICATE handler is anonymous, so the knowledge-graph
# guard has no operator to authorise unless an authentication plugin supplies a
# principal (the alternative in a deployment is a verified client certificate).
# The plugin resolves the harness Bearer credential through the same HMAC digest
# the static provider uses and hands the guard its identity.
GRAPH_OPERATOR_LAUNCHER = """\
import hashlib
import hmac

from common.util.authenticate_util import Principal
from common.custom.custom_handle import BaseHandler, HandlerRegistry
from common.custom.interface_type import InterfaceType

DIGEST = {DIGEST!r}
HMAC_KEY = {HMAC_KEY!r}
IDENTITY = {IDENTITY!r}


class BearerOperatorHandler(BaseHandler):
    async def handle(self, client_ip, request, *args, **kwargs):
        header = request.headers.get("authorization", "") if request is not None else ""
        if header.startswith("Bearer "):
            digest = hmac.new(HMAC_KEY.encode(), header[7:].encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(digest, DIGEST):
                return Principal(client_ip, identity=IDENTITY, owner=IDENTITY, subject=IDENTITY)
        return Principal(client_ip)


HandlerRegistry.register(InterfaceType.AUTHENTICATE, BearerOperatorHandler)

from agent_registry import start  # noqa: E402
start.main()
"""


@pytest.fixture(scope="session")
def graph_operator_launcher(workroot) -> Path:
    path = workroot / "graph_operator_launcher.py"
    path.write_text(GRAPH_OPERATOR_LAUNCHER.format(DIGEST=_token_digest(), HMAC_KEY=HMAC_SECRET, IDENTITY=OPERATOR),
                    encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def neo4j_server():
    """A process-level Neo4j 5.26 Community server for the knowledge-graph cases.

    The tarball distribution runs from its own directory with the bundled
    configuration (loopback only, bolt on 17687); authentication is disabled on
    the loopback port. The registry-side profile still names a password, because
    the service refuses to open a driver without one. Started once per session.
    """
    conf = NEO4J_HOME / "conf" / "neo4j.conf"
    java = NEO4J_JAVA / "bin" / "java"
    if not (NEO4J_HOME / "bin" / "neo4j").exists() or not java.exists():
        pytest.skip(f"Neo4j server or a Java runtime is not installed (looked under {NEO4J_HOME} and {NEO4J_JAVA})")
    want = ("server.bolt.listen_address=127.0.0.1:17687", "dbms.security.auth_enabled=false")
    if not all(line in conf.read_text(encoding="utf-8") for line in want):
        pytest.skip("Neo4j configuration is not prepared for the loopback test port")
    # /bulk/nodes and /bulk/relationships call apoc.create.addLabels. The APOC
    # core jar is kept beside the server and linked into plugins/ on demand, so
    # a case can run against a server with or without the plugin the bulk
    # routes depend on; the shipped server and the deployment files never
    # mention that dependency.
    plugins = NEO4J_HOME / "plugins"
    apoc_jar = plugins / "apoc-5.26.14-core.jar"
    apoc_src = NEO4J_HOME.parent / "apoc-core.jar"
    env = {**os.environ, "JAVA_HOME": str(NEO4J_JAVA), "PATH": f"{NEO4J_JAVA / 'bin'}:{os.environ.get('PATH', '')}"}
    subprocess.run([str(NEO4J_HOME / "bin" / "neo4j"), "start"], env=env, check=True, capture_output=True)
    from neo4j import GraphDatabase
    deadline = time.time() + 90
    driver = None
    while driver is None:
        try:
            driver = GraphDatabase.driver(NEO4J_BOLT, auth=("neo4j", NEO4J_PASSWORD))
            driver.verify_connectivity()
        except Exception:
            if driver is not None:
                driver.close()
                driver = None
            if time.time() > deadline:
                raise
            time.sleep(1)
    def reload(with_apoc: bool):
        subprocess.run([str(NEO4J_HOME / "bin" / "neo4j"), "stop"], env=env, check=False, capture_output=True)
        if with_apoc and apoc_src.exists():
            plugins.mkdir(exist_ok=True)
            if not apoc_jar.exists():
                apoc_jar.symlink_to(apoc_src)
        elif apoc_jar.is_symlink():
            apoc_jar.unlink()
        subprocess.run([str(NEO4J_HOME / "bin" / "neo4j"), "start"], env=env, check=True, capture_output=True)
        deadline = time.time() + 90
        while True:
            try:
                driver.verify_connectivity()
                return
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(1)

    yield {"uri": NEO4J_BOLT, "driver": driver, "reload": reload, "apoc_available": apoc_src.exists()}
    driver.close()
    subprocess.run([str(NEO4J_HOME / "bin" / "neo4j"), "stop"], env=env, check=False, capture_output=True)


@pytest.fixture
def neo4j(neo4j_server):
    """Per-case handle: every element created by a case is removed on teardown."""
    driver = neo4j_server["driver"]
    def cypher(query: str, **params):
        with driver.session() as s:
            return list(s.run(query, **params))
    yield {"uri": neo4j_server["uri"], "run": cypher, "reload": neo4j_server["reload"],
           "apoc_available": neo4j_server["apoc_available"]}
    with driver.session() as s:
        # Nothing in the shared database belongs to the service outside a case.
        s.run("MATCH (n) DETACH DELETE n")


# ---------------------------------------------------------------------------
# Management frontend
# ---------------------------------------------------------------------------
WEB_DIST = Path(os.environ.get("RC_WEB_DIST", SRC / "registry-center-web" / "dist"))
WEB_STORAGE_KEY = "server_config"  # api.js: the backend location lives in this localStorage key


class _SpaHandler(BaseHTTPRequestHandler):
    """Serve the production bundle behind the documented same-origin proxy.

    The repository's README for the management app states the deployment
    contract: same-origin ``/rest/v1/registry-center/*`` is proxied to the
    backend, which is also what the dev server does. The registry port is a
    class attribute so one static server can be retargeted per case.
    """

    backend_port = None  # plain class attribute; the page fixture sets it per case

    def log_message(self, *a):
        pass

    def do_OPTIONS(self):  # noqa: N802  (kept for completeness; same-origin needs no preflight)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    def _proxy(self) -> None:
        n = int(self.headers.get("Content-Length") or 0)
        payload = self.rfile.read(n) if n else None
        conn = http.client.HTTPConnection("127.0.0.1", self.backend_port, timeout=120)
        conn.request(self.command, self.path, body=payload,
                     headers={k: v for k, v in self.headers.items() if k.lower() != "host"})
        upstream = conn.getresponse()
        self.send_response(upstream.status)
        headers = dict((k.lower(), v) for k, v in upstream.getheaders())
        for k, v in upstream.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        if headers.get("content-type", "").startswith("text/event-stream"):
            # Server-sent events never end on their own: stream chunks through
            # until the browser closes the connection.
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                while True:
                    chunk = upstream.read1(65536) if hasattr(upstream, "read1") else upstream.readline()
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                conn.close()
            return
        body = upstream.read()
        self.send_header("Content-Length", str(len(body)))
        conn.close()
        self.end_headers()
        self.wfile.write(body)

    def _send(self, path: Path, ctype: str) -> None:
        out = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_POST = do_PUT = do_DELETE = _proxy

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/rest/v1/registry-center/"):
            return self._proxy()
        rel = self.path.split("?", 1)[0].lstrip("/")
        target = WEB_DIST / rel
        if rel and target.is_file():
            self._send(target, "text/javascript" if target.suffix == ".js" else
                       "text/css" if target.suffix == ".css" else "application/octet-stream")
        else:
            self._send(WEB_DIST / "index.html", "text/html")


@pytest.fixture(scope="session")
def web_server():
    """The management app's production bundle on a loopback port.

    A production build is required for the Settings semantics: in the dev
    server every request stays relative to the Vite proxy and the Direct IP
    configuration never reaches the network, while the cases exercise exactly
    that configuration. The bundle is built from the repository's own
    registry-center-web sources.
    """
    if not (WEB_DIST / "index.html").exists():
        pytest.skip("registry-center-web production bundle is not built")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _SpaHandler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield {"url": f"http://127.0.0.1:{srv.server_address[1]}/"}
    srv.shutdown()


@pytest.fixture(scope="session")
def browser():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            inst = pw.chromium.launch(headless=True)
        except Exception as exc:  # browser binary missing
            pytest.skip(f"Chromium is not installed for Playwright: {exc}")
        yield inst
        inst.close()


@pytest.fixture
def page(browser, web_server):
    """A fresh browser context; `page.config(port)` points it at a registry."""
    context = browser.new_context()
    pg = context.new_page()
    pg.set_default_timeout(15000)
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    requests_seen: list[str] = []
    pg.on("request", lambda r: requests_seen.append(r.url))

    def configure(port: int, *, lang: str = "en", mode: str = "gateway") -> None:
        # The backend location and the UI language are read from localStorage
        # before the first request, so they are seeded on the app origin. The
        # default is the documented same-origin gateway; Direct IP is what the
        # unreachable-backend case switches to.
        _SpaHandler.backend_port = port
        cfg = {"mode": "nginx", "nginxUrl": ""} if mode == "gateway" else {"mode": "ip", "ip": "127.0.0.1", "port": str(port)}
        pg.add_init_script(
            f"if (!localStorage.getItem({WEB_STORAGE_KEY!r})) localStorage.setItem({WEB_STORAGE_KEY!r}, JSON.stringify({json.dumps(cfg)}));"
            f"localStorage.setItem('lang', {lang!r});localStorage.setItem('theme', 'light');")

    pg.config = configure
    pg.base_url = web_server["url"]
    pg.errors = errors
    pg.requests_seen = requests_seen
    yield pg
    context.close()


class _ReceiverHandler(BaseHTTPRequestHandler):
    """Webhook receiver: records every delivery (headers + raw body) for assertions."""

    deliveries: list[dict] = []

    def log_message(self, *a):
        pass

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        type(self).deliveries.append({"path": self.path, "headers": dict(self.headers), "body": raw, "at": time.time()})
        out = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


@pytest.fixture
def receiver():
    """A fresh webhook receiver; deliveries are per-test."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _ReceiverHandler)
    _ReceiverHandler.deliveries = []
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    port = srv.server_address[1]
    yield {"host": "127.0.0.1", "port": port, "url": f"http://127.0.0.1:{port}/hook"}
    srv.shutdown()


def deliveries() -> list[dict]:
    return list(_ReceiverHandler.deliveries)


def wait_for_delivery(count: int = 1, timeout: float = 30.0) -> list[dict]:
    return wait_until(lambda: (d := deliveries()) and len(d) >= count and d or None, timeout=timeout,
                      message=f"{count} webhook delivery(ies)")


def milvus_client(reg: "Registry"):
    """A pymilvus client on the instance's local milvus-lite database."""
    import pymilvus
    return pymilvus.MilvusClient(uri=str(reg.workdir / "data" / "milvus_demo.db"))


def card(name: str, org: str = ORG, *, description: str = "RAN energy saving optimization agent", layer: str | None = None, **extra: Any) -> dict:
    """A valid AgentCard payload.

    The field set is the one the repository's own tests use (tests/conftest.py
    make_agent): name, provider{organization,url}, description, version, skills.
    The server validates the structure strictly, so optional A2A fields are only
    added when a case needs them.
    """
    c = {
        "name": name,
        "description": description,
        "version": "1.0.0",
        "provider": {"organization": org, "url": "https://example.invalid"},
        "skills": [],
        **extra,
    }
    if layer:
        c["layer"] = layer
    return c


def register(reg: Registry, c: dict, *, expect: int = 201) -> dict:
    r = reg.post("/rest/v1/registry-center/agent-cards", json={"agentCards": [c]}, expect=expect)
    return r.json()


def cleanup_cards(reg: Registry, *names: str, org: str = ORG) -> None:
    for n in names:
        reg.delete(f"/rest/v1/registry-center/agent-cards/{org}/{n}")


def wait_until(pred, timeout: float = 30.0, interval: float = 0.5, message: str = "condition not met"):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = pred()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"{message} within {timeout}s (last={last!r})")

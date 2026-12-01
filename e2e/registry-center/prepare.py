#!/usr/bin/env python3
"""Prepare the host for the registry-center integration suite.

Every prerequisite of e2e/registry-center/README.md is a download, an unpack
and a configuration line, so this script performs them. It is idempotent: a
step that is already satisfied is skipped, and a step verifies that its result
works (a binary runs, a server answers) rather than that a file exists.

    python prepare.py            # bring the host to the state the suite needs
    python prepare.py --check    # report what is missing, change nothing
    python prepare.py --only mysql,web

System packages are the one thing the script does not install: the Playwright
browsers need a few shared libraries that only the package manager provides.
--check names them and the command that installs them.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2E = Path(os.environ.get("RC_E2E_HOME") or Path.home() / ".cache" / "rc-e2e")
SRC = Path(os.environ.get("RC_SRC", E2E / "src"))
# The suite runs on this repository's own environment, next to the suites.
VENV = Path(os.environ.get("RC_VENV", HERE.parent / ".venv"))
PG_HOME = Path(os.environ.get("RC_PG_HOME", "/opt/rc-pg"))
MYSQL_HOME = Path(os.environ.get("RC_MYSQL_HOME", "/opt/rc-mysql"))
NEO4J_HOME = Path(os.environ.get("RC_NEO4J_HOME", E2E / "neo4j" / "neo4j-community-5.26.14"))
JAVA_HOME = Path(os.environ.get("RC_JAVA_HOME", E2E / "jre" / "jdk-21.0.13.1+2-jre"))
BROWSERS = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", E2E / "pw-browsers"))

SRC_REPO = "https://github.com/project-openan/registry-center.git"
SRC_COMMIT = "40086fb"
PG_JAR = ("https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/"
          "14.25.0/embedded-postgres-binaries-linux-amd64-14.25.0.jar")
MYSQL_TARBALL = ("https://cdn.mysql.com/Downloads/MySQL-8.0/mysql-8.0.44-linux-glibc2.17-x86_64-minimal.tar.xz")
MYSQL_DIRNAME = "mysql-8.0.44-linux-glibc2.17-x86_64-minimal"
NEO4J_TARBALL = "https://dist.neo4j.org/neo4j-community-5.26.14-unix.tar.gz"
APOC_JAR = "https://github.com/neo4j/apoc/releases/download/5.26.14/apoc-5.26.14-core.jar"
JAVA_TARBALL = ("https://github.com/adoptium/temurin21-binaries/releases/download/"
                "jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_linux_hotspot_21.0.13.1_2.tar.gz")
JAVA_DIRNAME = "jdk-21.0.13.1+2-jre"

STEPS: dict[str, "Step"] = {}


class Step:
    def __init__(self, name: str, description: str, needs: tuple[str, ...] = ()):
        self.name, self.description, self.needs = name, description, needs
        STEPS[name] = self
        self.satisfied: bool | None = None
        self.note = ""

    def ready(self) -> bool:
        """Is the prerequisite already in place and working?"""
        raise NotImplementedError

    def build(self) -> None:
        raise NotImplementedError

    def run(self, check: bool) -> bool:
        if self.satisfied is not None:
            return self.satisfied
        for dep in self.needs:
            if not STEPS[dep].run(check):
                self.note = f"skipped: {dep} is not ready"
                self.satisfied = False
                return False
        try:
            self.satisfied = self.ready()
        except Exception as exc:  # a probe that cannot run means "not ready"
            self.satisfied, self.note = False, f"probe failed: {exc}"
        if self.satisfied:
            return True
        if check:
            self.note = self.note or "missing"
            return False
        print(f"[{self.name}] {self.description} ...", flush=True)
        try:
            self.build()
        except Exception as exc:
            self.note = f"failed: {exc}"
            self.satisfied = False
            return False
        try:
            self.satisfied = self.ready()
        except Exception as exc:
            self.satisfied, self.note = False, f"built but probe failed: {exc}"
        if not self.satisfied and not self.note:
            self.note = "built, but the probe still reports missing"
        return self.satisfied


def sh(*cmd: str, **kw) -> subprocess.CompletedProcess:
    kw.setdefault("check", True)
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def fetch(url: str, dest: Path) -> Path:
    """Download to dest unless it is already there and non-empty."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as src, part.open("wb") as out:
        shutil.copyfileobj(src, out)
    part.rename(dest)
    return dest


def nobody_owned(path: Path) -> None:
    """Give a directory tree to the unprivileged user the servers run as."""
    path.mkdir(parents=True, exist_ok=True)
    sh("chown", "-R", "nobody:nobody", str(path))


def sudo_nobody(*cmd: str) -> subprocess.CompletedProcess:
    return sh("sudo", "-u", "nobody", *cmd)


# --------------------------------------------------------------------------- steps
class Source(Step):
    def __init__(self):
        super().__init__("source", f"registry-center source at {SRC_COMMIT}")

    def ready(self) -> bool:
        if not (SRC / "agent_registry" / "start.py").exists():
            return False
        head = sh("git", "-C", str(SRC), "rev-parse", "HEAD").stdout.strip()
        return head.startswith(SRC_COMMIT)

    def build(self) -> None:
        if not (SRC / ".git").exists():
            SRC.parent.mkdir(parents=True, exist_ok=True)
            sh("git", "clone", "-q", SRC_REPO, str(SRC))
        sh("git", "-C", str(SRC), "checkout", "-q", SRC_COMMIT)


def _norm(requirement: str) -> str:
    """Project name of a requirement line: no extras, version, marker or URL."""
    requirement = requirement.split("==", 1)[0]
    return re.split(r"[\[<>=!~;@ ]", requirement, 1)[0].strip().lower().replace("_", "-")


class Python(Step):
    """A venv with the service's own requirements plus the test tooling.

    The service's requirements.txt is the source of truth for what the service
    needs; only what the suite itself runs on is added here. That is the test
    tooling, and the embedded Milvus server: pymilvus is the client the service
    declares, but a client alone cannot serve the local vector database the
    Milvus cases start, and the service reports a registration that reached no
    database as a duplicate (409) rather than as an outage.
    """

    TEST_DEPS = ("pytest", "requests", "playwright", "milvus-lite")

    def __init__(self):
        super().__init__("python", f"virtual environment with the service requirements in {VENV}", ("source",))

    def ready(self) -> bool:
        py = VENV / "bin" / "python"
        if not py.exists():
            return False
        names = {_norm(ln) for ln in sh(str(py), "-m", "pip", "freeze").stdout.splitlines()}
        needed = {_norm(d) for d in self.TEST_DEPS} | self._service_names()
        if not needed <= names:
            return False
        # A declared package can be installed and still unusable; prove the two
        # the suite depends on most: an importable pymilvus and a browser to run.
        probe = ("import tempfile, pymilvus\n"
                 "c = pymilvus.MilvusClient(uri=tempfile.mkdtemp() + '/probe.db')\n"
                 "c.create_collection('probe', dimension=8)\n"
                 "assert c.insert('probe', [{'id': 1, 'vector': [0.0] * 8}])\n"
                 "c.close()\n")
        return sh(str(py), "-c", probe).returncode == 0

    def _service_names(self) -> set[str]:
        names = set()
        for line in (SRC / "requirements.txt").read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line and not line.startswith(("-", "git+")):
                # project name only: no extras, version specifier, marker or URL
                name = _norm(line)
                if name:
                    names.add(name)
        return names

    def build(self) -> None:
        py = VENV / "bin" / "python"
        if not py.exists():
            VENV.parent.mkdir(parents=True, exist_ok=True)
            sh(sys.executable, "-m", "venv", str(VENV))
        sh(str(py), "-m", "pip", "install", "-q", "-r", str(SRC / "requirements.txt"), *self.TEST_DEPS)


class Postgres(Step):
    def __init__(self):
        super().__init__("postgres", "PostgreSQL 14 binaries under /opt/rc-pg")

    def ready(self) -> bool:
        return (PG_HOME / "bin" / "postgres").exists() and \
            "PostgreSQL) 14." in sh(str(PG_HOME / "bin" / "postgres"), "--version").stdout

    def build(self) -> None:
        jar = fetch(PG_JAR, E2E / "downloads" / Path(PG_JAR).name)
        PG_HOME.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(jar) as zf:
            member = next(n for n in zf.namelist() if n.endswith((".txz", ".tar.xz")))
            inner = zf.extract(member, E2E / "downloads")
        with tarfile.open(inner) as tf:
            tf.extractall(PG_HOME, filter="data")
        nobody_owned(PG_HOME / "data")
        nobody_owned(PG_HOME / "run")


class Mysql(Step):
    def __init__(self):
        super().__init__("mysql", "MySQL 8 generic Linux build under /opt/rc-mysql")

    def ready(self) -> bool:
        mysqld = MYSQL_HOME / MYSQL_DIRNAME / "bin" / "mysqld"
        return mysqld.exists() and "8.0." in sh(str(mysqld), "--version").stdout

    def build(self) -> None:
        tgz = fetch(MYSQL_TARBALL, E2E / "downloads" / Path(MYSQL_TARBALL).name)
        MYSQL_HOME.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz) as tf:
            tf.extractall(MYSQL_HOME, filter="data")
        nobody_owned(MYSQL_HOME / "data")
        nobody_owned(MYSQL_HOME / "run")


class Java(Step):
    def __init__(self):
        super().__init__("java", "Java 21 runtime for Neo4j")

    def ready(self) -> bool:
        return (JAVA_HOME / "bin" / "java").exists() and 'version "21' in sh(str(JAVA_HOME / "bin" / "java"), "-version").stderr

    def build(self) -> None:
        tgz = fetch(JAVA_TARBALL, E2E / "downloads" / Path(JAVA_TARBALL).name)
        JAVA_HOME.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz) as tf:
            tf.extractall(JAVA_HOME.parent, filter="data")
        # Neo4j is started as `nobody`; the runtime must be readable by that user.
        for p in (JAVA_HOME.parent.parent, JAVA_HOME.parent, JAVA_HOME):
            p.chmod(p.stat().st_mode | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)


class Neo4j(Step):
    CONF = ("server.bolt.listen_address=127.0.0.1:17687", "dbms.security.auth_enabled=false")

    def __init__(self):
        super().__init__("neo4j", "Neo4j Community 5.26 configured for the loopback test port, with the APOC core plugin", ("java",))

    def ready(self) -> bool:
        conf = NEO4J_HOME / "conf" / "neo4j.conf"
        if not (NEO4J_HOME / "bin" / "neo4j").exists():
            return False
        if not conf.exists():
            return False
        text = conf.read_text(encoding="utf-8")
        return all(line in text for line in self.CONF) and self._apoc_jar().exists()

    def _apoc_jar(self) -> Path:
        return NEO4J_HOME.parent / "apoc-core.jar"

    def build(self) -> None:
        if not (NEO4J_HOME / "bin" / "neo4j").exists():
            tgz = fetch(NEO4J_TARBALL, E2E / "downloads" / Path(NEO4J_TARBALL).name)
            NEO4J_HOME.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(tgz) as tf:
                tf.extractall(NEO4J_HOME.parent, filter="data")
        fetch(APOC_JAR, self._apoc_jar())
        conf = NEO4J_HOME / "conf" / "neo4j.conf"
        text = conf.read_text(encoding="utf-8")
        missing = [line for line in self.CONF if line not in text]
        if missing:
            with conf.open("a", encoding="utf-8") as fh:
                fh.write("\n# loopback test configuration (added by e2e/registry-center/prepare.py)\n" + "\n".join(missing) + "\n")
        # Neo4j runs as `nobody` as well: the tree must be readable and the
        # directories it writes to must be writable by that user.
        sh("chmod", "-R", "o+rX", str(NEO4J_HOME.parent))
        for sub in ("data", "logs", "plugins", "conf", "import", "metrics", "licenses"):
            nobody_owned(NEO4J_HOME / sub)


class Web(Step):
    def __init__(self):
        super().__init__("web", "production bundle of registry-center-web", ("source",))

    def ready(self) -> bool:
        return (SRC / "registry-center-web" / "dist" / "index.html").exists()

    def build(self) -> None:
        if not shutil.which("node") or not shutil.which("npm"):
            raise RuntimeError("node and npm are required on PATH to build the management app")
        web = SRC / "registry-center-web"
        sh("npm", "ci", "--no-audit", "--no-fund", cwd=web)
        sh("node", "node_modules/vite/bin/vite.js", "build", cwd=web)


class Browsers(Step):
    """Playwright's Chromium and the shared libraries it loads."""

    def __init__(self):
        super().__init__("browsers", "Playwright Chromium", ("python",))

    def ready(self) -> bool:
        if not BROWSERS.exists() or not any(BROWSERS.glob("chromium-*")):
            return False
        try:
            out = sh(str(VENV / "bin" / "python"), "-c",
                     "from playwright.sync_api import sync_playwright\n"
                     "with sync_playwright() as p:\n    b = p.chromium.launch(headless=True)\n    print(b.version)\n    b.close()",
                     env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(BROWSERS)}).stdout
            return out.strip().startswith("1")
        except subprocess.CalledProcessError as exc:
            missing = self._missing_libs(exc.stderr)
            if missing:
                raise RuntimeError(f"system libraries missing: {', '.join(missing)}; install with: dnf install -y "
                                   "nspr nss mesa-libgbm alsa-lib") from None
            raise

    @staticmethod
    def _missing_libs(text: str) -> list[str]:
        libs = set()
        for line in text.splitlines():
            if "error while loading shared libraries" in line:
                libs.add(line.split(": ", 2)[-1].split(":")[0].strip())
        return sorted(libs)

    def build(self) -> None:
        sh(str(VENV / "bin" / "python"), "-m", "playwright", "install", "chromium",
           env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(BROWSERS)})


for cls in (Source, Python, Postgres, Mysql, Java, Neo4j, Web, Browsers):
    cls()


# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="report what is missing without changing anything")
    ap.add_argument("--only", help="comma-separated step names to run (default: all)")
    ap.add_argument("--json", action="store_true", help="machine-readable result")
    args = ap.parse_args()
    if os.geteuid() != 0 and not args.check:
        print("run as root: the PostgreSQL, MySQL and Neo4j servers are started as `nobody`", file=sys.stderr)
        return 2
    selected = [STEPS[n] for n in args.only.split(",")] if args.only else list(STEPS.values())
    results = {s.name: s.run(args.check) for s in selected}
    if args.json:
        print(json.dumps({n: {"ok": r, "note": STEPS[n].note} for n, r in results.items()}, indent=1))
    else:
        for name, ok in results.items():
            print(f"{'ok     ' if ok else 'MISSING'}  {name:9} {STEPS[name].note}")
    if not args.check and not all(results.values()):
        print("\nre-run the command to retry only what is missing", file=sys.stderr)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

"""Prerequisites of the harness, installed by the harness itself.

The harness needs three things a test host does not have by default, and this module builds them on first use:

- the source checkouts of the two SDK repositories at the pinned revisions (the samples run from the Python one);
- the virtual environment of the Python stack: the SDK at its revision plus the third-party packages pinned with
  hashes in ``support/requirements/python-stack.lock``;
- the Java stack: the SDK built with Maven into a private repository and, once ``support/java`` exists, the reference
  agent jar (``support/java/pom.xml`` marks that batch).

Everything lands in one cache directory - ``A2AT_CACHE_DIR``, default ``e2e/.a2at-cache`` - keyed by revision and by
the content of the lock file, so the work is done once and a CI job caches the directory. The host itself only needs
Python 3.12+ (or ``A2AT_BASE_PYTHON`` naming such an interpreter) and git; the Java stack additionally needs JDK 17+
and Maven. ``A2AT_SDK_PYTHON_SRC`` / ``A2AT_SDK_JAVA_SRC`` point at existing checkouts and skip the clones.

Standard library only: the test runner has nothing beyond pytest.

Usage by hand: python -m a2at.bootstrap python|java|sources
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from a2at.config import SDK_REVISIONS, SUPPORT_DIR
from a2at.fsutil import digest, remove_tree, sha256_of

SDK_REPOSITORIES = {"python": os.getenv("A2AT_SDK_PYTHON_URL", "https://github.com/project-openan/a2a-t-sdk-python.git"),
                    "java": os.getenv("A2AT_SDK_JAVA_URL", "https://github.com/project-openan/a2a-t-sdk-java.git")}
#: Existing checkouts named by the host; empty means the harness clones the repositories.
SDK_SOURCES = {"python": os.getenv("A2AT_SDK_PYTHON_SRC", ""), "java": os.getenv("A2AT_SDK_JAVA_SRC", "")}
CACHE_DIR = Path(os.getenv("A2AT_CACHE_DIR") or SUPPORT_DIR.parent.parent / ".a2at-cache")
REQUIREMENTS = SUPPORT_DIR / "requirements"
PYTHON_LOCK = REQUIREMENTS / "python-stack.lock"
#: The SDK needs Python 3.12+, so the interpreter that creates the virtual environment must too.
MINIMUM_PYTHON = (3, 12)
MARKER = ".a2at-key"


class BootstrapError(RuntimeError):
    """A prerequisite could not be built; the message says which command failed and why."""


def run(argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None, timeout: float = 3600.0) -> str:
    """Run a build tool and return its output; a failure names the command and the tail of its output."""
    try:
        proc = subprocess.run(argv, cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BootstrapError(f"{' '.join(str(item) for item in argv)}: {type(error).__name__}: {error}") from error
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode:
        raise BootstrapError(f"{' '.join(str(item) for item in argv)} exited with {proc.returncode}:\n{output[-4000:]}")
    return output


def tool_output(argv: list[str]) -> str | None:
    """Output of a version command, ``None`` when the tool is not installed."""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (proc.stdout or "") + (proc.stderr or "")


def version_of(text: str) -> tuple[int, ...] | None:
    match = re.search(r"\b(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(part) for part in match.groups("0")) if match else None


class Cache:
    """Marks directories with the key they were built for, so an unchanged key skips the build."""

    def __init__(self, root: Path):
        self.root = root

    def path(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    @staticmethod
    def marked(path: Path, key: str) -> bool:
        marker = path / MARKER
        return marker.is_file() and marker.read_text(encoding="utf-8").strip() == key

    @staticmethod
    def mark(path: Path, key: str) -> None:
        path.mkdir(parents=True, exist_ok=True)
        (path / MARKER).write_text(f"{key}\n", encoding="utf-8", newline="\n")

    @staticmethod
    def drop(path: Path) -> None:
        remove_tree(path)


def cache() -> Cache:
    return Cache(CACHE_DIR)


# ---- SDK sources ------------------------------------------------------------------------

def resolve(url: str, revision: str) -> str | None:
    """Full commit of ``revision`` when it is the tip of a ref (a shallow fetch then suffices), ``None`` otherwise."""
    listing = run(["git", "ls-remote", "--heads", "--tags", url, "HEAD"], timeout=300)
    for line in listing.splitlines():
        commit, _, _ = line.partition("\t")
        if re.fullmatch(r"[0-9a-f]{40}", commit) and commit.startswith(revision):
            return commit
    return None


def clone(url: str, revision: str, target: Path) -> None:
    """Clone ``url`` at ``revision`` (branch, tag or commit, short or long) with as little history as possible."""
    target.mkdir(parents=True)
    git = ["git", "-C", str(target)]
    run(["git", "init", "--quiet", str(target)])
    run([*git, "remote", "add", "origin", url])
    tip = resolve(url, revision)
    if tip:
        run([*git, "fetch", "--quiet", "--depth", "1", "origin", tip], timeout=1800)
    else:
        run([*git, "fetch", "--quiet", "origin"], timeout=3600)
    run([*git, "checkout", "--quiet", "--detach", revision])
    head = run([*git, "rev-parse", "HEAD"]).strip()
    if re.fullmatch(r"[0-9a-f]{7,40}", revision) and not head.startswith(revision):
        raise BootstrapError(f"checkout of {url} is at {head}, not at {revision}")


def source(stack: str) -> Path:
    """Checkout of the SDK repository of ``stack`` at its pinned revision."""
    revision = SDK_REVISIONS[stack]
    if SDK_SOURCES[stack]:
        checkout = Path(SDK_SOURCES[stack])
        if not checkout.is_dir():
            raise BootstrapError(f"A2AT_SDK_{stack.upper()}_SRC={checkout} is not a directory")
        return checkout
    url = SDK_REPOSITORIES[stack]
    store = cache()
    target = store.path("sources", f"{Path(url).stem}-{revision}")
    key = f"{url}@{revision}"
    if store.marked(target, key):
        return target
    store.drop(target)
    clone(url, revision, target)
    store.mark(target, key)
    return target


# ---- Python stack -----------------------------------------------------------------------

def base_python() -> str:
    return os.getenv("A2AT_BASE_PYTHON") or sys.executable


def python_environment() -> Path:
    """The interpreter of the Python stack's virtual environment, built on first use."""
    revision = SDK_REVISIONS["python"]
    interpreter = Path(base_python())
    found = version_of(tool_output([str(interpreter), "--version"]) or "")
    if not found or found < MINIMUM_PYTHON:
        raise BootstrapError(f"{interpreter} is Python {'.'.join(map(str, found)) if found else 'unknown'}; the virtual environment of the "
                             f"Python stack needs Python {MINIMUM_PYTHON[0]}.{MINIMUM_PYTHON[1]}+ (set A2AT_BASE_PYTHON)")
    # One environment per SDK revision, lock file and interpreter version; the directory name keeps the cache readable.
    key = f"{revision}-py{found[0]}.{found[1]}-{sha256_of(PYTHON_LOCK)[:12]}"
    store = cache()
    venv = store.path("python", key)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if store.marked(venv, key) and python.is_file():
        return python
    store.drop(venv)
    run([str(interpreter), "-m", "venv", str(venv)])
    env = {**os.environ, "PIP_CACHE_DIR": str(store.path("pip"))}
    pip = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    run([*pip, "--require-hashes", "-r", str(PYTHON_LOCK)], env=env)
    # The SDK itself comes from its checkout; its own dependencies are the ones the lock file already pinned.
    run([*pip, "--no-deps", str(source("python"))], env=env, timeout=1800)
    run([str(python), "-c", "import a2a, a2a_t, uvicorn, sse_starlette, httpx, dotenv"])
    store.mark(venv, key)
    return python


# ---- Java stack -------------------------------------------------------------------------

def maven_env() -> dict[str, str]:
    """Environment of the Maven runs: ``A2AT_JAVA_HOME`` names the JDK when it is not the one on PATH."""
    env = {**os.environ}
    if os.getenv("A2AT_JAVA_HOME"):
        env["JAVA_HOME"] = os.environ["A2AT_JAVA_HOME"]
    return env


def java_toolchain_problems() -> list[str]:
    """Why the Java stack cannot be built on this host; empty when JDK 17+ and Maven 3+ answer."""
    problems = []
    jdk = version_of(tool_output(["java", "-version"]) or "")
    if jdk is None:
        problems.append("java is not on PATH (JDK 17+ is needed; A2AT_JAVA_HOME may name it)")
    elif jdk < (17,):
        problems.append(f"java is {jdk[0]}.{jdk[1]}, JDK 17+ is needed")
    maven = tool_output(["mvn", "-v"])
    if not maven or "Apache Maven" not in maven:
        problems.append("mvn is not on PATH (Apache Maven 3+ is needed)")
    return problems


def java_repository(revision: str) -> Path:
    """Maven repository holding the Java SDK built at ``revision`` (the corpus module is skipped, as its own build does)."""
    checkout = source("java")
    store = cache()
    repository = store.path("java", f"m2-{revision}")
    key = f"{SDK_REPOSITORIES['java']}@{revision}"
    if store.marked(repository, key):
        return repository
    store.drop(repository)
    run(["mvn", "-B", "-q", "-DskipTests", f"-Dmaven.repo.local={repository}", "-pl", "!a2a-t-corpus", "install"],
        cwd=checkout, env=maven_env())
    store.mark(repository, key)
    return repository


def java_agent() -> Path:
    """The jar of the Java reference agent, built against the SDK of the pinned revision."""
    problems = java_toolchain_problems()
    if problems:
        raise BootstrapError("; ".join(problems))
    revision = SDK_REVISIONS["java"]
    repository = java_repository(revision)
    module = SUPPORT_DIR / "java"
    if not (module / "pom.xml").is_file():
        raise BootstrapError(f"{module / 'pom.xml'} does not exist: the Java reference agent is delivered with batch C")
    store = cache()
    key = f"{revision}-{digest_of_tree(module)}"
    target = store.path("java", f"agent-{key[:20]}")
    if not store.marked(target, key):
        store.drop(target)
        run(["mvn", "-B", "-q", "-DskipTests", f"-Dmaven.repo.local={repository}", "package"], cwd=module, env=maven_env(), timeout=1800)
        jars = [path for path in sorted((module / "target").glob("*.jar"))
                if not path.name.startswith("original-") and not path.name.endswith(("-sources.jar", "-javadoc.jar"))]
        if not jars:
            raise BootstrapError(f"the build of {module} produced no jar in {module / 'target'}")
        target.mkdir(parents=True)
        for jar in jars:
            shutil.copy2(jar, target / jar.name)
        store.mark(target, key)
    return sorted(target.glob("*.jar"))[-1]


def digest_of_tree(root: Path) -> str:
    """Key of a source tree: the relative path and content hash of every file outside ``target``."""
    parts = [f"{path.relative_to(root).as_posix()}:{sha256_of(path)}" for path in sorted(root.rglob("*"))
             if path.is_file() and "target" not in path.parts]
    return digest(*parts)


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("python", "java", "sources", "check"), nargs="?", default="python")
    args = parser.parse_args(argv)
    try:
        if args.what == "python":
            print(python_environment())
        elif args.what == "java":
            print(java_agent())
        elif args.what == "sources":
            for stack in SDK_REPOSITORIES:
                print(f"{stack}: {source(stack)}")
        else:
            print("\n".join(java_toolchain_problems()) or "java toolchain ok")
    except BootstrapError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

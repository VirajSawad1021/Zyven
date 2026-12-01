"""Run untrusted repository code inside a locked-down Docker container.

Defaults: no network, non-root user, read-only root filesystem, read-only source mount,
all Linux capabilities dropped, no privilege escalation, CPU/memory/process/time limits.
The harness (this module) decides pass/fail from exit codes and parsed output, never a model.
"""

from __future__ import annotations

import re
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

DEFAULT_IMAGE = "zyven-sandbox:py312"


@dataclass
class SandboxResult:
    command: list[str]
    exit_code: int
    stdout: str
    stderr: str
    seconds: float
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


@dataclass
class SandboxPolicy:
    image: str = DEFAULT_IMAGE
    network: bool = False
    memory: str = "1g"
    cpus: str = "2"
    pids_limit: int = 256
    timeout_s: int = 300
    extra_env: dict[str, str] = field(default_factory=dict)
    network_name: str = ""  # join this Docker network instead (an --internal one behind the egress proxy)


_DOCKER_OK: set[str] = set()  # images already found usable in this process (a check costs a docker call)


def docker_problem(image: str = DEFAULT_IMAGE) -> str | None:
    """Why the sandbox cannot run, in words a user can act on, or None. Without this, a skill whose container never
    starts shows up as "Connection closed", which says nothing about Docker."""
    if image in _DOCKER_OK:
        return None
    try:
        info = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True,
                              timeout=20)
    except FileNotFoundError:
        return "Docker is not installed; Zyven runs skills and --docker checks in a Docker sandbox"
    except subprocess.TimeoutExpired:
        return "Docker did not answer within 20 s; is Docker Desktop still starting?"
    if info.returncode != 0 or not info.stdout.strip():
        return "Docker is not running; start Docker Desktop (or the docker service) and try again"
    img = subprocess.run(["docker", "image", "inspect", "-f", "{{.Id}}", image], capture_output=True, text=True,
                         timeout=20)
    if img.returncode != 0:
        return (f"the sandbox image {image} is not built; run `zyven setup`" if image == DEFAULT_IMAGE
                else f"the image {image} is not available locally; pull or build it first")
    _DOCKER_OK.add(image)
    return None


def _docker_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/")


def docker_args(command: list[str], mounts: dict[Path, str], policy: SandboxPolicy, workdir: str, name: str,
                interactive: bool = False) -> list[str]:
    """The one definition of the sandbox: verification gates and skills used at runtime share these flags.
    mounts: host path -> container path. Paths ending in ':rw' in the container side are writable."""
    args = [
        "docker", "run", "--rm", "--name", name, *(["-i"] if interactive else []),
        # One fixed host name: otherwise each container has a random one, which a server can read (desktop-commander
        # writes it into a tool description, so two runs looked like a changed tool list to `zyven verify`).
        "--hostname", "zyven-sandbox",
        "--user", "1000:1000",
        "--read-only", "--tmpfs", "/tmp:rw,size=256m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", policy.memory, "--cpus", policy.cpus, "--pids-limit", str(policy.pids_limit),
        "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
        "-w", workdir,
    ]
    if policy.network_name:  # an internal network whose only way out is the egress proxy (sandbox/egress.py)
        args += ["--network", policy.network_name]
    elif not policy.network:
        args += ["--network", "none"]
    for k, v in policy.extra_env.items():
        args += ["-e", f"{k}={v}"]
    for host, target in mounts.items():
        mode = "rw" if target.endswith(":rw") else "ro"
        args += ["-v", f"{_docker_path(host)}:{target.removesuffix(':rw')}:{mode}"]
    return args + [policy.image, *command]


def stdio_command(command: list[str], mounts: dict[Path, str], policy: SandboxPolicy | None = None,
                  workdir: str = "/src", name: str | None = None) -> list[str]:
    """argv for a long-lived sandboxed process that talks over stdin/stdout (an MCP stdio server).

    Pass `name` to be able to remove the container afterwards: a server that ignores the end of its input (some Node
    servers do) keeps running after the client goes away, and on Windows stopping the docker client does not stop it."""
    return docker_args(command, mounts, policy or SandboxPolicy(), workdir,
                       name or f"zyven-skill-{uuid.uuid4().hex[:12]}", interactive=True)


def remove_container(name: str) -> None:
    """Force-remove a sandbox container by name; quiet if it is already gone."""
    try:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _read_capped(stream: BinaryIO, limit: int) -> bytes:
    """Drain a pipe while retaining at most `limit` bytes, so a chatty child cannot OOM the host."""
    data = bytearray()
    while True:
        chunk = stream.read(8192)
        if not chunk:
            return bytes(data)
        if len(data) < limit:
            data.extend(chunk[:limit - len(data)])


def run(
    command: list[str],
    mounts: dict[Path, str],
    policy: SandboxPolicy | None = None,
    workdir: str = "/src",
    max_output: int | None = None,
) -> SandboxResult:
    """mounts: host path -> container path. Paths ending in ':rw' in the container side are writable.

    `max_output` caps retained stdout and stderr bytes per stream; the rest is drained and discarded.
    """
    policy = policy or SandboxPolicy()
    name = f"zyven-{uuid.uuid4().hex[:12]}"
    args = docker_args(command, mounts, policy, workdir, name)

    started = time.monotonic()
    if max_output is not None:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdout is not None and proc.stderr is not None
        with ThreadPoolExecutor(max_workers=2) as pool:
            out_future = pool.submit(_read_capped, proc.stdout, max_output)
            err_future = pool.submit(_read_capped, proc.stderr, max_output)
            timed_out = False
            try:
                proc.wait(timeout=policy.timeout_s)
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    subprocess.run(["docker", "kill", name], capture_output=True, timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                proc.wait()
            stdout = out_future.result().decode("utf-8", errors="replace")
            stderr = err_future.result().decode("utf-8", errors="replace")
        return SandboxResult(command, proc.returncode, stdout, stderr, time.monotonic() - started,
                             timed_out=timed_out)

    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=policy.timeout_s)
        return SandboxResult(command, proc.returncode, proc.stdout, proc.stderr, time.monotonic() - started)
    except subprocess.TimeoutExpired as e:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return SandboxResult(command, -1, str(e.stdout or ""), str(e.stderr or ""),
                             time.monotonic() - started, timed_out=True)


@dataclass
class TestReport:
    ran: int
    failures: int
    errors: int
    skipped: int
    passed: bool
    seconds: float
    tail: str  # last lines of output, for reports and for the repair model
    failed_nodes: list[str] = field(default_factory=list)  # "tests/test_x.py::TestA::test_b", from pytest's -rfE


_RAN_RE = re.compile(r"Ran (\d+) tests? in")
_FAILED_RE = re.compile(r"FAILED \(([^)]*)\)")


def parse_unittest(result: SandboxResult) -> TestReport:
    out = result.stderr + "\n" + result.stdout  # unittest reports on stderr
    ran = int(m.group(1)) if (m := _RAN_RE.search(out)) else 0
    counts = {"failures": 0, "errors": 0, "skipped": 0}
    if m := _FAILED_RE.search(out):
        for part in m.group(1).split(","):
            k, _, v = part.strip().partition("=")
            if k in counts and v.isdigit():
                counts[k] = int(v)
    if m := re.search(r"OK \(skipped=(\d+)\)", out):
        counts["skipped"] = int(m.group(1))
    tail = "\n".join(out.strip().splitlines()[-40:])
    return TestReport(ran=ran, passed=result.ok and ran > 0, seconds=round(result.seconds, 2), tail=tail, **counts)


_PYTEST_COUNT_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped)")


def parse_pytest(result: SandboxResult) -> TestReport:
    out = result.stdout + "\n" + result.stderr
    summary = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for n, kind in _PYTEST_COUNT_RE.findall(summary[-1] if summary else ""):
        counts["error" if kind.startswith("error") else kind] = int(n)
    ran = counts["passed"] + counts["failed"] + counts["error"]
    tail = "\n".join(out.strip().splitlines()[-40:])
    failed = [m.group(2) for m in re.finditer(r"^(FAILED|ERROR) (\S+)", out, re.M)]
    return TestReport(ran=ran, failures=counts["failed"], errors=counts["error"], skipped=counts["skipped"],
                      passed=result.ok and ran > 0, seconds=round(result.seconds, 2), tail=tail,
                      failed_nodes=list(dict.fromkeys(failed)))


def run_upstream_tests(repo: Path, test_paths: list[str] | None = None,
                       policy: SandboxPolicy | None = None, source_root: str = ".",
                       ignore: list[str] | None = None) -> TestReport:
    """Run a repo's tests with pytest (also runs unittest TestCases and doctest files), repo mounted read-only.

    test_paths: repo-relative files (`tests/test_x.py`, `tests/test_x.doctest`, or a source module whose
    docstrings are doctests). Default: the `tests` directory. Project `addopts` (e.g. coverage plugins that are
    not installed) are overridden; doctest option flags from the project config still apply.
    """
    cmd = ["python", "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", "-o", "addopts=",
           "--doctest-glob=*.doctest", "--rootdir=/src"]
    skip = {Path(p).as_posix() for p in ignore or []}
    # pytest's --ignore applies only while it searches folders; a file named on the command line is always collected,
    # and one that cannot import (it needs bs4, say) stops the whole run. So a named file that must be skipped is
    # left out here, and the search falls back to the tests folder only when every named file was left out.
    paths = [p for p in test_paths or [] if Path(p).as_posix() not in skip] or ["tests"]
    cmd += [f"--ignore={p}" for p in (ignore or [])]  # e.g. tests needing packages the sandbox lacks
    if any(p.endswith(".py") and not ({"tests", "test"} & set(Path(p).parts)) and not Path(p).name.startswith("test")
           for p in paths):
        cmd.append("--doctest-modules")  # a source module was listed: run its docstring examples
    policy = policy or SandboxPolicy()
    if source_root not in ("", "."):  # src-style layouts: make the packages importable
        policy = SandboxPolicy(**{**policy.__dict__, "extra_env": {**policy.extra_env,
                                                                    "PYTHONPATH": f"/src/{source_root}"}})
    return parse_pytest(run(cmd + paths, {repo: "/src"}, policy))

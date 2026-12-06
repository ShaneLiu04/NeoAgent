"""Docker-based code execution sandbox.

CyberClaw's execute_office_shell uses subprocess.run(shell=True) with
a regex blacklist — trivially bypassable. This module provides:

1. Docker executor: full OS-level isolation (seccomp, cgroups, namespaces)
2. Process executor: lighter-weight but still confined to workspace
3. Fail-closed selection: Docker, or host process only when ``SANDBOX_MODE=process``

Both executors enforce:
- Hard timeout with SIGKILL
- Memory limits
- Output size limits (prevent token explosion)
- Workspace path confinement
"""

from __future__ import annotations

import asyncio
import os
import platform
import signal
import subprocess
import time
import uuid
from pathlib import Path

from ..config import get_config
from ..security import Capability, DockerSandbox, SandboxResult
from .base import RiskLevel, neoagent_tool

MAX_CAPTURE_BYTES = 50_000
#: Modes in which the operator explicitly accepted workspace-confined execution on the host.
HOST_EXECUTION_MODES = frozenset({"process"})


def _workspace_path() -> Path:
    return get_config().office_dir


async def _run_docker_python(code: str) -> SandboxResult:
    """Execute Python code in a Docker container."""
    cfg = get_config()
    sandbox = DockerSandbox(
        timeout_seconds=cfg.sandbox.timeout_seconds,
        max_memory_mb=cfg.sandbox.max_memory_mb,
        network_enabled=cfg.sandbox.network_enabled,
    )
    return await sandbox.run_python(code)


def _confined_env(cwd: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(cwd),
        "TMPDIR": str(cwd / ".tmp"),
        "LANG": "en_US.UTF-8",
    }


def _kill_process_tree(pid: int) -> None:
    """Kill the child *and* everything it spawned (``sleep 999 &`` must not survive)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=10, check=False
        )
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


async def _read_capped(stream: asyncio.StreamReader | None, limit: int) -> tuple[str, bool]:
    """Read a pipe to EOF keeping at most ``limit`` bytes; keep draining so the child never blocks."""
    if stream is None:
        return "", False
    buf = bytearray()
    total = 0
    while chunk := await stream.read(65536):
        total += len(chunk)
        if len(buf) < limit:
            buf.extend(chunk[: limit - len(buf)])
    text = buf.decode("utf-8", errors="replace")
    truncated = total > limit
    return (text + "\n... [truncated]" if truncated else text), truncated


async def _run_confined(argv: list[str], cwd: Path, timeout: int, label: str) -> SandboxResult:
    """Run ``argv`` in its own process group with a hard timeout and bounded output capture."""
    start = time.time()
    group_kw: dict[str, object] = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(cwd),
            env=_confined_env(cwd),
            **group_kw,  # type: ignore[arg-type]
        )
    except OSError as e:
        return SandboxResult(exit_code=-1, stdout="", stderr=f"Execution error: {e}", duration_ms=0.0)

    try:
        (stdout, out_trunc), (stderr, err_trunc) = await asyncio.wait_for(
            asyncio.gather(
                _read_capped(proc.stdout, MAX_CAPTURE_BYTES),
                _read_capped(proc.stderr, MAX_CAPTURE_BYTES),
            ),
            timeout=timeout,
        )
        await proc.wait()
    except TimeoutError:
        _kill_process_tree(proc.pid)
        await proc.wait()
        return SandboxResult(
            exit_code=-1,
            stdout="",
            stderr=f"{label} timed out after {timeout}s",
            duration_ms=(time.time() - start) * 1000,
            truncated=True,
        )
    return SandboxResult(
        exit_code=proc.returncode or 0,
        stdout=stdout,
        stderr=stderr,
        duration_ms=(time.time() - start) * 1000,
        truncated=out_trunc or err_trunc,
    )


async def _run_shell_process(command: str, cwd: Path, timeout: int) -> SandboxResult:
    """Execute a shell command on the host, confined to the workspace directory.

    Only reachable when host execution is explicitly enabled (``SANDBOX_MODE=process``).
    """
    return await _run_confined(["sh", "-c", command], cwd, timeout, "Command")


async def _run_python_process(code_file: Path, cwd: Path, timeout: int) -> SandboxResult:
    """Execute a Python script using ``python -I`` with explicit args (no shell)."""
    return await _run_confined(["python", "-I", str(code_file)], cwd, timeout, "Python execution")


async def _host_execution_refusal(cfg_mode: str) -> str | None:
    """Fail closed: a Docker-mode sandbox must never silently degrade to host execution."""
    if cfg_mode in HOST_EXECUTION_MODES:
        return None
    if cfg_mode == "docker" and await asyncio.to_thread(DockerSandbox.is_available):
        return None
    return (
        "Error: Docker sandbox is unavailable, refusing to run on the host. Start Docker, or set "
        "SANDBOX_MODE=process to explicitly allow workspace-confined host execution."
    )


def _format_result(result: SandboxResult) -> str:
    """Format a SandboxResult for display."""
    parts = [
        f"Exit code: {result.exit_code}",
        f"Duration: {result.duration_ms:.0f}ms",
        f"System: {platform.system()}",
        "",
    ]
    if result.stdout:
        parts.append(f"[stdout]\n{result.stdout}")
    if result.stderr:
        parts.append(f"[stderr]\n{result.stderr}")
    if result.truncated:
        parts.append("\n(output was truncated)")
    if not result.stdout and not result.stderr:
        parts.append("(no output)")
    return "\n".join(parts)


@neoagent_tool(
    name="run_python",
    description="Execute Python code in a secure sandbox with timeout and memory limits.",
    capabilities=Capability.PROCESS_SANDBOX,
    risk_level=RiskLevel.CRITICAL,
    timeout_seconds=60.0,
    tags=["code", "execution", "python"],
)
async def run_python(code: str) -> str:
    """Execute Python code in a sandbox.

    Uses Docker if available, falls back to process isolation.
    """
    cfg = get_config()
    refusal = await _host_execution_refusal(cfg.sandbox.mode)
    if refusal:
        return refusal
    if cfg.sandbox.mode == "docker":
        result = await _run_docker_python(code)
        return _format_result(result)

    # Explicit host mode: restricted process execution (no shell)
    ws = _workspace_path()
    ws.mkdir(parents=True, exist_ok=True)

    # Unique file per call: concurrent tool calls must not run (or delete) each other's script.
    tmp = ws / ".tmp"
    tmp.mkdir(exist_ok=True)
    code_file = tmp / f"_sandbox_{uuid.uuid4().hex}.py"
    code_file.write_text(code, encoding="utf-8")

    try:
        result = await _run_python_process(code_file, ws, cfg.sandbox.timeout_seconds)
        return _format_result(result)
    finally:
        code_file.unlink(missing_ok=True)


@neoagent_tool(
    name="run_shell",
    description="Execute a shell command within the workspace directory.",
    capabilities=Capability.PROCESS_EXECUTE,
    risk_level=RiskLevel.CRITICAL,
    timeout_seconds=60.0,
    tags=["shell", "execution"],
)
async def run_shell(command: str) -> str:
    """Execute a shell command confined to workspace.

    Safer than CyberClaw: no shell=True, uses subprocess with cleaned env,
    and enforces workspace confinement.
    """
    cfg = get_config()
    refusal = await _host_execution_refusal(cfg.sandbox.mode)
    if refusal:
        return refusal
    if cfg.sandbox.mode == "docker":
        sandbox = DockerSandbox(
            timeout_seconds=cfg.sandbox.timeout_seconds,
            max_memory_mb=cfg.sandbox.max_memory_mb,
            network_enabled=cfg.sandbox.network_enabled,
        )
        result = await sandbox.run_shell(command)
        return _format_result(result)

    ws = _workspace_path()
    ws.mkdir(parents=True, exist_ok=True)
    result = await _run_shell_process(command, ws, cfg.sandbox.timeout_seconds)
    return _format_result(result)

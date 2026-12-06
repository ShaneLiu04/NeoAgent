"""Bounded subprocess execution shared by the pipeline, release and blueprint runners.

The stdlib ``run()`` timeout only kills the direct child. Grandchildren (``cmd.exe`` ->
``pytest`` -> workers) keep the pipes open, so on Windows the call can block forever after the
timeout fires, and on POSIX the orphans keep running. Here output is spooled to temporary files
(no pipes to hold open) and the whole process tree is killed when the deadline passes.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO

TIMEOUT_EXIT_CODE = 124
MISSING_BINARY_EXIT_CODE = 127
_KILL_GRACE_SECONDS = 10


@dataclass(frozen=True)
class ProcResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def output(self) -> str:
        return self.stdout + self.stderr


def split_command(template: str) -> list[str]:
    """Tokenize a command line without a shell.

    POSIX rules on POSIX. On Windows ``posix=False`` keeps backslashes in paths intact, but it
    also keeps the surrounding quotes, which would then reach the program literally - strip them.
    """
    if os.name != "nt":
        return shlex.split(template)
    return [
        tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'" else tok
        for tok in shlex.split(template, posix=False)
    ]


def _kill_tree(proc: subprocess.Popen[bytes]) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
            capture_output=True,
            timeout=_KILL_GRACE_SECONDS,
            check=False,
        )
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if proc.poll() is None:
        proc.kill()


def _read_spool(fh: IO[bytes]) -> str:
    fh.seek(0)
    return fh.read().decode("utf-8", errors="replace")


def run_bounded(
    cmd: str | Sequence[str],
    *,
    cwd: Path | str,
    timeout: float,
    shell: bool = False,
) -> ProcResult:
    """Run ``cmd`` with a hard wall-clock ``timeout``; never raises for launch failures or timeouts."""
    group_kw: dict[str, object] = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    with tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(cwd),
                shell=shell,
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
                **group_kw,  # type: ignore[arg-type]
            )
        except OSError as exc:
            return ProcResult(MISSING_BINARY_EXIT_CODE, "", f"Command execution failed (OSError): {exc}")
        try:
            code = proc.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            try:
                proc.wait(timeout=_KILL_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                pass
            code, timed_out = TIMEOUT_EXIT_CODE, True
        stderr = _read_spool(err_f)
        if timed_out:
            stderr += f"\n[timed out after {timeout:g}s; process tree killed]"
        return ProcResult(code, _read_spool(out_f), stderr, timed_out)

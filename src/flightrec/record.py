"""Run a command under strace and collect the observed events."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from flightrec.models import Session
from flightrec.parse import parse_trace_file

TRACE_SET = ",".join(
    [
        "execve",
        "execveat",
        "clone",
        "clone3",
        "fork",
        "vfork",
        "open",
        "openat",
        "openat2",
        "creat",
        "connect",
        "accept",
        "accept4",
        "bind",
        "getsockname",
        "sendto",
        "socket",
    ]
)


class RecorderError(RuntimeError):
    """The command could not be observed."""


def strace_version(binary: str) -> str:
    try:
        proc = subprocess.run(
            [binary, "-V"],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise RecorderError(f"Could not run {binary}: {exc}") from exc
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    return text[0] if text else binary


def record_command(
    command: list[str],
    *,
    cwd: Path | None = None,
    trace_path: Path | None = None,
) -> Session:
    """Run *command* under strace and return the observed session.

    Events come only from the strace log. Nothing is synthesized.
    """

    if not command:
        raise RecorderError("No command given.")

    binary = shutil.which("strace")
    if binary is None:
        raise RecorderError("strace is required and was not found on PATH.")

    workdir = (cwd or Path.cwd()).resolve()
    keep_trace = trace_path is not None
    if trace_path is None:
        handle = tempfile.NamedTemporaryFile(
            prefix="flightrec-",
            suffix=".strace",
            delete=False,
        )
        handle.close()
        trace_file = Path(handle.name)
    else:
        trace_file = trace_path
        trace_file.parent.mkdir(parents=True, exist_ok=True)

    observer = strace_version(binary)
    started = time.time()
    argv = [
        binary,
        "-f",
        "-ttt",
        "-yy",
        "-s",
        "256",
        "-e",
        f"trace={TRACE_SET}",
        "-o",
        str(trace_file),
        "--",
        *command,
    ]
    try:
        proc = subprocess.run(
            argv,
            cwd=str(workdir),
            check=False,
        )
    except OSError as exc:
        raise RecorderError(f"Failed to start strace: {exc}") from exc
    ended = time.time()

    if not trace_file.is_file() or trace_file.stat().st_size == 0:
        raise RecorderError(
            f"strace did not observe the command (exit {proc.returncode})."
        )

    events = parse_trace_file(trace_file)
    session = Session(
        command=list(command),
        cwd=str(workdir),
        started_at=started,
        ended_at=ended,
        exit_code=int(proc.returncode),
        observer=observer,
        events=events,
        trace_path=str(trace_file) if keep_trace else None,
    )
    if not keep_trace:
        trace_file.unlink(missing_ok=True)
    return session

"""Cross-platform managed subprocess execution utilities (Docker-free).

Provides:
- Process-group / process-tree creation (Windows CREATE_NEW_PROCESS_GROUP,
  POSIX start_new_session=True).
- Full process-tree termination on timeout (Windows `taskkill /PID /T /F`,
  POSIX `os.killpg(..., SIGKILL)`), with safe fallbacks.
- Concurrent bounded stdout/stderr draining during execution so output floods
  cannot exhaust memory or deadlock OS pipes.
"""
from __future__ import annotations

import os
import signal
import subprocess
import threading
from typing import Mapping, Sequence

from src.runtime.windows_job import (
    assign_process_to_job,
    close_job_object,
    create_limited_job_object,
)

MAX_OUTPUT_CHARS = 64 * 1024
_READ_CHUNK_CHARS = 4096
_TRUNCATION_MARKER = "\n... [output truncated]"


def _truncate_output(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[:limit] + _TRUNCATION_MARKER


def _drain_stream(
    stream,
    limit: int,
    chunks: list[str],
    state: dict[str, int | bool],
) -> None:
    """Continuously drain a pipe while storing at most `limit` characters."""
    try:
        while True:
            chunk = stream.read(_READ_CHUNK_CHARS)
            if not chunk:
                break
            stored = int(state["stored"])
            if stored < limit:
                remaining = limit - stored
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    state["stored"] = limit
                    state["truncated"] = True
                else:
                    chunks.append(chunk)
                    state["stored"] = stored + len(chunk)
            else:
                state["truncated"] = True
    except Exception:
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def terminate_process_tree(proc: subprocess.Popen) -> None:
    """Best-effort termination of a subprocess and all of its descendants."""
    if proc.poll() is not None:
        return

    pid = proc.pid
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except Exception:
            pass
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            pass

    if proc.poll() is None:
        try:
            proc.kill()
        except Exception:
            pass

    try:
        proc.wait(timeout=3)
    except Exception:
        pass


def run_managed_process(
    cmd: Sequence[str],
    *,
    timeout: int | float,
    cwd: str,
    env: Mapping[str, str],
    max_output_chars: int = MAX_OUTPUT_CHARS,
    max_memory_mb: int = 512,
    max_processes: int = 16,
) -> tuple[int | None, str, str, bool]:
    """Run a command list without shell interpolation, returning:
    `(return_code, stdout, stderr, timed_out)`.
    """
    popen_kwargs: dict = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": cwd,
        "env": dict(env),
        "shell": False,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    job_handle = create_limited_job_object(
        max_memory_mb=max_memory_mb,
        max_processes=max_processes,
    )
    proc = subprocess.Popen(list(cmd), **popen_kwargs)
    if job_handle is not None:
        assign_process_to_job(job_handle, proc.pid)

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    stdout_state: dict[str, int | bool] = {"stored": 0, "truncated": False}
    stderr_state: dict[str, int | bool] = {"stored": 0, "truncated": False}

    t_out = threading.Thread(
        target=_drain_stream,
        args=(proc.stdout, max_output_chars, stdout_chunks, stdout_state),
        daemon=True,
    )
    t_err = threading.Thread(
        target=_drain_stream,
        args=(proc.stderr, max_output_chars, stderr_chunks, stderr_state),
        daemon=True,
    )
    t_out.start()
    t_err.start()

    timed_out = False
    try:
        return_code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        return_code = None
        terminate_process_tree(proc)
    finally:
        t_out.join(timeout=2)
        t_err.join(timeout=2)
        if job_handle is not None:
            close_job_object(job_handle)

    stdout_text = "".join(stdout_chunks)
    if stdout_state["truncated"]:
        stdout_text += _TRUNCATION_MARKER

    stderr_text = "".join(stderr_chunks)
    if stderr_state["truncated"]:
        stderr_text += _TRUNCATION_MARKER

    return return_code, stdout_text, stderr_text, timed_out

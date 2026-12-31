"""Optional Windows Job Object resource-limit helper (stdlib ctypes only).

NOTE: A Windows Job Object enforces process-count, memory, and kill-on-close
limits for managed child processes, which improves DoS resilience. It is NOT a
complete OS/kernel security sandbox (it does not block filesystem or network
access by itself).
"""
from __future__ import annotations

import os
from typing import Any

_JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
_JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9


def is_windows_job_object_available() -> bool:
    return os.name == "nt"


def create_limited_job_object(
    *,
    max_memory_mb: int = 256,
    max_processes: int = 4,
) -> Any | None:
    """Create a Windows Job Object with memory, process-count, and kill-on-close limits.

    Returns the raw Win32 handle on success, or None on non-Windows / failure.
    Caller must close the handle via `close_job_object()`.
    """
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            | _JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | _JOB_OBJECT_LIMIT_PROCESS_MEMORY
        )
        info.BasicLimitInformation.ActiveProcessLimit = max(1, int(max_processes))
        info.ProcessMemoryLimit = max(32, int(max_memory_mb)) * 1024 * 1024

        ok = kernel32.SetInformationJobObject(
            handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return None


def assign_process_to_job(job_handle: Any, pid: int) -> bool:
    """Attach a running process PID to an existing Windows Job Object handle."""
    if os.name != "nt" or not job_handle:
        return False
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _PROCESS_SET_QUOTA = 0x0100
        _PROCESS_TERMINATE = 0x0001
        proc_handle = kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, int(pid))
        if not proc_handle:
            return False
        try:
            return bool(kernel32.AssignProcessToJobObject(job_handle, proc_handle))
        finally:
            kernel32.CloseHandle(proc_handle)
    except Exception:
        return False


def close_job_object(job_handle: Any) -> None:
    if os.name != "nt" or not job_handle:
        return
    try:
        import ctypes

        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(job_handle)
    except Exception:
        pass

"""Windows Job Object helpers — bind child processes to the parent's life.

A Job Object with ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` makes the OS
terminate every process assigned to the job the moment the last handle
to that job closes — i.e. when the parent exits, crashes, or is killed.
This is the reliable replacement for PID-based parent watchdogs, which
break under Windows PID reuse.

The job handle is kept open for the process lifetime on purpose: closing
it would kill the children. All functions are no-ops off Windows.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

_JOB_HANDLE = None

_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JobObjectExtendedLimitInformation = 9
_PROCESS_SET_QUOTA_TERMINATE = 0x0101  # PROCESS_SET_QUOTA | PROCESS_TERMINATE


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _BASIC_LIMIT(ctypes.Structure):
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


class _EXTENDED_LIMIT(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BASIC_LIMIT),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def kill_on_close_job():
    """Return the process-wide kill-on-close Job handle (created once)."""
    global _JOB_HANDLE
    if _JOB_HANDLE:
        return _JOB_HANDLE
    try:
        kernel32 = ctypes.windll.kernel32
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = _EXTENDED_LIMIT()
        info.BasicLimitInformation.LimitFlags = \
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job, _JobObjectExtendedLimitInformation,
            ctypes.byref(info), ctypes.sizeof(info))
        if not ok:
            kernel32.CloseHandle(job)
            return None
        _JOB_HANDLE = job
        return job
    except Exception:
        return None


def assign_kill_on_close(proc) -> bool:
    """Assign ``proc`` (a ``subprocess.Popen``) to the kill-on-close job.

    Returns True when the assignment succeeded. Safe to call on any
    platform — returns False where unsupported. The job kills the whole
    descendant tree on parent exit (Windows nests child processes into
    the job automatically on Win8+).
    """
    try:
        job = kill_on_close_job()
        if not job:
            return False
        kernel32 = ctypes.windll.kernel32
        pid = getattr(proc, "pid", None)
        if not pid:
            return False
        handle = kernel32.OpenProcess(
            _PROCESS_SET_QUOTA_TERMINATE, False, int(pid))
        if not handle:
            return False
        try:
            return bool(kernel32.AssignProcessToJobObject(job, handle))
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return False

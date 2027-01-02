"""Keep interrupted test runs from leaving Maya processes behind."""

from __future__ import annotations

import ctypes
import os
import sys

_job = None


def end_children_with_this_process() -> None:
    """End every process started from here as soon as this process ends, even if it is killed.

    Windows closes the job's only handle together with this process and then
    terminates the job's members, so a mayapy stuck in its crash handler goes
    too. Maya GUIs opened through Explorer are not children and are unaffected.
    Crash dialogs are turned off for the children because nobody answers them.
    """
    global _job
    os.environ.setdefault("MAYA_DISABLE_CER", "1")
    if sys.platform != "win32" or _job is not None:
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for name in ("CreateJobObjectW", "GetCurrentProcess"):
        getattr(kernel32, name).restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel32.CreateJobObjectW(None, None))
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION is 144 bytes on 64-bit Windows;
    # LimitFlags is at offset 16 and 0x2000 is JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.
    limits = (ctypes.c_uint32 * 36)()
    limits[4] = 0x2000
    if not (
        kernel32.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits))
        and kernel32.AssignProcessToJobObject(job, ctypes.c_void_p(kernel32.GetCurrentProcess()))
    ):
        print(f"Could not tie child processes to this run: {ctypes.WinError(ctypes.get_last_error())}", file=sys.stderr)
        return
    _job = job

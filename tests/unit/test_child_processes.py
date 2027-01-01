"""An interrupted runner must not leave its children behind."""

import ctypes
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(sys.platform == "win32", "Windows job objects")
class ChildProcessesTest(unittest.TestCase):
    def _run(self, ending):
        """Start a runner with one sleeping child; return the runner and a handle to the child."""
        code = (
            "import subprocess, sys\n"
            "from tests.common.child_processes import end_children_with_this_process\n"
            "end_children_with_this_process()\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "print(child.pid, flush=True)\n"
            "sys.stdin.readline()\n" + ending
        )
        runner = subprocess.Popen(
            [getattr(sys, "_base_executable", sys.executable), "-c", code],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(runner.stdout.close)
        self.addCleanup(runner.stdin.close)
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel32.OpenProcess(0x00100001, False, int(runner.stdout.readline())))
        self.addCleanup(kernel32.CloseHandle, handle)
        self.addCleanup(kernel32.TerminateProcess, handle, 1)
        return runner, lambda: kernel32.WaitForSingleObject(handle, 10000) == 0

    def test_child_ends_when_the_runner_is_killed(self):
        runner, child_ended = self._run("")
        runner.kill()
        runner.wait()
        self.assertTrue(child_ended())

    def test_normal_exit_keeps_its_return_code(self):
        runner, child_ended = self._run("sys.exit(7)")
        runner.stdin.write("\n")
        runner.stdin.flush()
        self.assertEqual(7, runner.wait(timeout=10))
        self.assertTrue(child_ended())


if __name__ == "__main__":
    unittest.main()

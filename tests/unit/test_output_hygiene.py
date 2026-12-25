"""Tests for compact terminal output and complete transcript retention."""

from __future__ import annotations

import importlib
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.common.custom_test_runner import CustomTestRunner
from tests.common.output_hygiene import (
    compact_failure_details_from_log,
    format_summary,
    repeated_warning_summary,
    run_logged_subprocess,
    safe_log_name,
    summarize_unittest_result,
    write_full_log,
)


class OutputHygieneTest(unittest.TestCase):
    @staticmethod
    def _failing_suite():
        class FailingCase(unittest.TestCase):
            def test_expected_diagnostic(self):
                raise RuntimeError("expected diagnostic noise")

        return unittest.defaultTestLoader.loadTestsFromTestCase(FailingCase)

    @staticmethod
    def _unexpected_success_suite():
        class UnexpectedSuccessCase(unittest.TestCase):
            @unittest.expectedFailure
            def test_unexpected_success(self):
                return None

        return unittest.defaultTestLoader.loadTestsFromTestCase(UnexpectedSuccessCase)

    def test_custom_runner_compact_mode_keeps_failure_name_without_traceback(self):
        stream = io.StringIO()
        result = CustomTestRunner(
            stream=stream,
            verbosity=1,
            show_error_details=False,
        ).run(self._failing_suite())

        output = stream.getvalue()
        self.assertFalse(result.wasSuccessful())
        self.assertIn("ERROR: ", output)
        self.assertIn("エラー詳細は省略しました", output)
        self.assertNotIn("Traceback (most recent call last)", output)
        self.assertNotIn("expected diagnostic noise", output)

    def test_custom_runner_diagnostic_mode_preserves_traceback(self):
        stream = io.StringIO()
        result = CustomTestRunner(
            stream=stream,
            verbosity=1,
            show_error_details=True,
        ).run(self._failing_suite())

        output = stream.getvalue()
        self.assertFalse(result.wasSuccessful())
        self.assertIn("Traceback (most recent call last)", output)
        self.assertIn("expected diagnostic noise", output)

    def test_custom_runner_compact_mode_lists_unexpected_success(self):
        stream = io.StringIO()
        result = CustomTestRunner(
            stream=stream,
            verbosity=1,
            show_error_details=False,
        ).run(self._unexpected_success_suite())

        output = stream.getvalue()
        self.assertFalse(result.wasSuccessful())
        self.assertIn("UNEXPECTED SUCCESS: ", output)
        self.assertIn("test_unexpected_success", output)

    def test_repeated_warnings_are_counted_without_losing_unique_warnings(self):
        output = "\n".join(
            [
                "Warning: cached value is stale",
                "Warning: cached value is stale",
                "WARNING: another diagnostic",
                "ordinary output",
                "警告: Maya diagnostic",
            ]
        )

        self.assertEqual(repeated_warning_summary(output), (3, 1))

    def test_full_log_preserves_repeated_and_unknown_diagnostics(self):
        output = "Warning: repeated\nWarning: repeated\nUNKNOWN_DIAGNOSTIC payload\n"
        with tempfile.TemporaryDirectory() as directory:
            path = write_full_log(Path(directory) / "gate.log", ["runner", "--flag"], output)
            transcript = path.read_text(encoding="utf-8")

        self.assertIn("Command: runner --flag", transcript)
        child_output = transcript.split("\n\n", 1)[1]
        self.assertEqual(child_output.count("Warning: repeated"), 2)
        self.assertIn("UNKNOWN_DIAGNOSTIC payload", transcript)

    def test_logged_subprocess_streams_complete_output_and_warning_counts(self):
        script = (
            "print('Warning: repeated'); "
            "print('Warning: repeated'); "
            "print('UNKNOWN_DIAGNOSTIC payload')"
        )
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "child.log"
            returncode, resolved, warning_summary = run_logged_subprocess(
                [sys.executable, "-c", script],
                log_path=log,
                cwd=Path(directory),
            )
            transcript = resolved.read_text(encoding="utf-8")

        self.assertEqual(returncode, 0)
        self.assertEqual(warning_summary, (1, 1))
        child_output = transcript.split("\n\n", 1)[1]
        self.assertEqual(child_output.count("Warning: repeated"), 2)
        self.assertIn("UNKNOWN_DIAGNOSTIC payload", transcript)

    def test_logged_subprocess_terminates_child_when_streaming_is_interrupted(self):
        def interrupted_output():
            yield "partial output\n"
            raise KeyboardInterrupt

        process = SimpleNamespace(
            stdout=interrupted_output(),
            poll=mock.Mock(return_value=None),
            terminate=mock.Mock(),
            wait=mock.Mock(return_value=0),
            kill=mock.Mock(),
        )
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch(
                "tests.common.output_hygiene.subprocess.Popen",
                return_value=process,
            ):
                with self.assertRaises(KeyboardInterrupt):
                    run_logged_subprocess(
                        ["child"],
                        log_path=Path(directory) / "child.log",
                        cwd=Path(directory),
                    )

        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)
        process.kill.assert_not_called()

    def test_compact_failure_details_are_recovered_from_nested_log(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "nested.log"
            log.write_text(
                "[unit] first failure: suite.Case.test_a\n"
                "[unit] failed tests: suite.Case.test_a, suite.Case.test_b\n",
                encoding="utf-8",
            )
            first_failure, failed_tests = compact_failure_details_from_log(log)

        self.assertEqual(first_failure, "suite.Case.test_a")
        self.assertEqual(failed_tests, ["suite.Case.test_a", "suite.Case.test_b"])

    def test_first_diagnostic_is_used_when_child_has_no_compact_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "generic.log"
            log.write_text(
                "Command: git diff --check\n\nfile.py:3: trailing whitespace.\n+bad line\n",
                encoding="utf-8",
            )
            first_failure, failed_tests = compact_failure_details_from_log(log)

        self.assertEqual(first_failure, "file.py:3: trailing whitespace.")
        self.assertEqual(failed_tests, [])

    def test_summary_and_log_names_are_stable(self):
        self.assertEqual(
            format_summary(
                "unit",
                total=12,
                passed=10,
                skipped=1,
                failed=1,
                duration_sec=1.234,
            ),
            "[unit] tests=12 pass=10 skip=1 fail=1 duration=1.23s",
        )
        self.assertEqual(safe_log_name("tier2:mayapy/unit 2024"), "tier2-mayapy-unit-2024")

    def test_multiple_failing_subtests_count_as_one_top_level_failure(self):
        class FakeTest:
            def __init__(self, test_id):
                self._test_id = test_id

            def id(self):
                return self._test_id

        parent = FakeTest("suite.Case.test_values")
        subtest_a = SimpleNamespace(test_case=parent)
        subtest_b = SimpleNamespace(test_case=parent)
        result = SimpleNamespace(
            testsRun=1,
            failures=[(subtest_a, "a"), (subtest_b, "b")],
            errors=[],
            unexpectedSuccesses=[],
            skipped=[],
            expectedFailures=[],
        )

        summary, failed_tests = summarize_unittest_result(result)

        self.assertEqual(summary, {"tests": 1, "pass": 0, "skip": 0, "fail": 1})
        self.assertEqual(failed_tests, ["suite.Case.test_values"])

    def test_nonzero_runner_exit_overrides_a_stale_success_report(self):
        controller = importlib.import_module("tests.run_tests")
        payload = {
            "summary": {"tests": 2, "pass": 2, "skip": 0, "fail": 0},
            "duration_sec": 0.5,
            "first_failure": None,
            "failed_tests": [],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "result.json"
            log = root / "result.log"
            report.write_text(json.dumps(payload), encoding="utf-8")
            log.write_text("teardown failed\n", encoding="utf-8")
            with mock.patch("builtins.print") as print_mock:
                with self.assertRaisesRegex(SystemExit, "3"):
                    controller._finish_run(
                        test_type="unit",
                        report_path=report,
                        log_path=log,
                        returncode=3,
                        started=time.perf_counter(),
                        repeated_warnings=0,
                    )

            persisted = json.loads(report.read_text(encoding="utf-8"))

        terminal = "\n".join(str(call.args[0]) for call in print_mock.call_args_list)
        self.assertIn("tests=2 pass=1 skip=0 fail=1", terminal)
        self.assertIn("first failure: test runner exited with code 3", terminal)

        self.assertEqual(persisted["returncode"], 3)
        self.assertEqual(persisted["status"], "fail")
        self.assertEqual(
            persisted["summary"],
            {"tests": 2, "pass": 1, "skip": 0, "fail": 1},
        )
        self.assertEqual(persisted["first_failure"], "test runner exited with code 3")
        self.assertEqual(persisted["log"], str(log.resolve()))

    def test_missing_child_report_is_persisted_with_log_tail(self):
        controller = importlib.import_module("tests.run_tests")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "missing-result.json"
            log = root / "result.log"
            log.write_text(
                "Command: mayapy tests/maya_test_runner.py\n\n"
                "Traceback (most recent call last):\n"
                "QWidget: Cannot create a QWidget without QApplication\n",
                encoding="utf-8",
            )
            with mock.patch("builtins.print"):
                with self.assertRaisesRegex(SystemExit, "1"):
                    controller._finish_run(
                        test_type="unit",
                        report_path=report,
                        log_path=log,
                        returncode=1,
                        started=time.perf_counter(),
                        repeated_warnings=0,
                    )

            persisted = json.loads(report.read_text(encoding="utf-8"))

        self.assertEqual(persisted["status"], "fail")
        self.assertEqual(persisted["summary"], {"tests": 1, "pass": 0, "skip": 0, "fail": 1})
        self.assertEqual(persisted["returncode"], 1)
        self.assertIn("QWidget: Cannot create a QWidget without QApplication", "\n".join(persisted["log_tail"]))
        self.assertIn("No such file", persisted["error"])

    def _run_shards(self, root, returncodes, missing_report=None):
        controller = importlib.import_module("tests.run_tests")
        report = root / "result.json"

        def run(command, *, log_path, cwd, env):
            index = int(command[command.index("--shard") + 1])
            failed = [f"test_{index}"] if returncodes[index] else []
            if index != missing_report:
                payload = {
                    "status": "fail" if failed else "pass",
                    "summary": {"tests": 2, "pass": 2 - len(failed), "skip": 0, "fail": len(failed)},
                    "duration_sec": float(index),
                    "tests": [{"id": f"test_{index}"}],
                    "failed_tests": failed,
                }
                Path(command[command.index("--report") + 1]).write_text(json.dumps(payload), encoding="utf-8")
            log_path.write_text(f"log {index}\n", encoding="utf-8")
            return returncodes[index], log_path, (1, 2)

        with mock.patch.object(controller, "run_logged_subprocess", side_effect=run):
            result = controller._run_shards(
                ["mayapy", "runner.py", "--report", str(report)],
                jobs=len(returncodes),
                test_type="unit",
                report_path=report,
                log_path=root / "result.log",
                env={},
            )
        return result, report

    def test_parallel_run_merges_results_and_shows_failed_log_last(self):
        with tempfile.TemporaryDirectory() as directory:
            (returncode, log, warnings), report = self._run_shards(Path(directory), [0, 1, 0])
            merged = json.loads(report.read_text(encoding="utf-8"))
            log_text = log.read_text(encoding="utf-8")
            remaining = sorted(path.name for path in Path(directory).iterdir())

        self.assertEqual(returncode, 1)
        self.assertEqual(warnings, (3, 6))
        self.assertEqual(merged["summary"], {"tests": 6, "pass": 5, "skip": 0, "fail": 1})
        self.assertEqual(merged["first_failure"], "test_1")
        self.assertEqual(merged["duration_sec"], 2.0)
        self.assertEqual(log_text.split(), ["log", "0", "log", "2", "log", "1"])
        self.assertEqual(remaining, ["result.json", "result.log"])

    def test_parallel_run_leaves_no_report_when_a_shard_crashed(self):
        with tempfile.TemporaryDirectory() as directory:
            (returncode, _, _), report = self._run_shards(Path(directory), [0, 3], missing_report=1)
            self.assertEqual(returncode, 3)
            self.assertFalse(report.exists())

    def test_direct_mayapy_version_is_inferred_from_executable_path(self):
        controller = importlib.import_module("tests.run_tests")

        self.assertEqual(
            controller._maya_version_from_executable(
                "C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe",
                2024,
            ),
            2026,
        )
        self.assertEqual(
            controller._maya_version_from_executable("/custom/mayapy", 2025),
            2025,
        )


if __name__ == "__main__":
    unittest.main()

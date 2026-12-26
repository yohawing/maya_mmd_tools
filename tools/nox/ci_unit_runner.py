"""Resolve and run the pure-Python unit-test subset inside one uvx process."""

from __future__ import annotations

import ast
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from os import cpu_count
from pathlib import Path
from typing import Callable, Sequence

from tools.nox.native import _is_expected_environment_import_failure


PROBE_TIMEOUT_SECONDS = 30
PROBE_WORKERS = min(8, cpu_count() or 1)
# Fixed, so the modules that share a process do not depend on the machine.
PYTEST_SHARDS = 4
SKIPPED_PYTEST_PREFIX = "[ci_unit] pytest-only modules not run: "
# ``tests/unit/conftest.py`` gives pytest a Maya stub. Qt stays unstubbed here, so
# modules that need the real binding are still skipped.
MAYA_STUB_SETUP = "from tests.common.maya_stub import install_maya_stub; install_maya_stub(profile='headless'); "


def _discover_unit_modules(root: Path) -> list[Path]:
    """Return sorted unit-test module files from the repository checkout."""
    unit_dir = root / "tests" / "unit"
    if not unit_dir.is_dir():
        raise RuntimeError(f"ci_unit: test directory not found: {unit_dir}")
    return sorted(unit_dir.glob("test_*.py"))


def is_pytest_style(path: Path) -> bool:
    """Return whether only pytest can run a module's tests.

    Such a module imports pytest or defines top-level ``test_*`` functions,
    which the unittest runner inside mayapy silently ignores.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    if any(isinstance(node, ast.FunctionDef) and node.name.startswith("test_") for node in tree.body):
        return True
    return any(
        (isinstance(node, ast.Import) and any(alias.name.split(".")[0] == "pytest" for alias in node.names))
        or (isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "pytest")
        for node in ast.walk(tree)
    )


def _probe_import(
    module_name: str,
    *,
    root: Path,
    run_process=None,
    stub_maya: bool = False,
) -> tuple[bool, str]:
    """Probe one module in a fresh child interpreter and return status/details."""
    process_runner = subprocess.run if run_process is None else run_process
    try:
        probe = process_runner(
            [sys.executable, "-c", f"{MAYA_STUB_SETUP if stub_maya else ''}import {module_name}"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return False, f"import probe timed out after {PROBE_TIMEOUT_SECONDS}s: {exc}"
    except OSError as exc:
        return False, f"import probe could not start: {exc}"

    if probe.returncode == 0:
        return True, ""
    stderr = probe.stderr or ""
    if _is_expected_environment_import_failure(stderr):
        return False, "environment-only dependency"
    return False, stderr.strip()[-2000:] or f"import probe exited with code {probe.returncode}"


def _run_pytest_shards(args: Sequence[str]) -> int:
    """Run the modules of ``--pyargs <module>...`` in parallel pytest processes.

    Each process collects only its own modules; pytest-xdist collects every
    module in every worker, which cancels its gain here.
    """
    option, *modules = args
    shards = [modules[index::PYTEST_SHARDS] for index in range(min(PYTEST_SHARDS, len(modules)))]

    def run(shard: Sequence[str]):
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", option, *shard],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    with ThreadPoolExecutor(len(shards)) as pool:
        results = list(pool.map(run, shards))
    # Failed shards go last, next to the end of the log.
    for result in sorted(results, key=lambda result: result.returncode != 0):
        print(result.stdout.decode("utf-8", errors="replace"))
    return next((result.returncode for result in results if result.returncode), 0)


def run_ci_unit(
    root: Path | None = None,
    *,
    run_process=None,
    pytest_main: Callable[[Sequence[str]], object] | None = None,
) -> int:
    """Classify discovered modules and run pytest once for importable modules."""
    checkout = Path.cwd() if root is None else Path(root)
    try:
        module_files = _discover_unit_modules(checkout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    importable: list[str] = []
    skipped: list[str] = []
    classification_lines: list[str] = []
    module_names = [f"tests.unit.{py_file.stem}" for py_file in module_files]

    def probe(py_file: Path, module_name: str) -> tuple[bool, str]:
        # The unittest modules run in mayapy; only pytest can run the others.
        return _probe_import(
            module_name, root=checkout, run_process=run_process, stub_maya=is_pytest_style(py_file)
        )

    with ThreadPoolExecutor(PROBE_WORKERS) as pool:
        probes = list(pool.map(probe, module_files, module_names))
    for py_file, module_name, (is_importable, detail) in zip(module_files, module_names, probes):
        if is_importable:
            importable.append(module_name)
            classification_lines.append(f"[ci_unit] {py_file.name}: importable")
            continue
        if detail == "environment-only dependency":
            skipped.append(py_file.name)
            classification_lines.append(
                f"[ci_unit] {py_file.name}: environment-only (skipped)"
            )
            continue
        print(
            f"[ci_unit] {py_file.name}: import failed for a non-environment reason\n{detail}",
            file=sys.stderr,
        )
        return 1

    print(f"[ci_unit] discovered {len(module_files)} test module(s)")
    for line in classification_lines:
        print(line)
    print(
        f"[ci_unit] classified {len(module_files)} module(s): "
        f"importable={len(importable)} environment-only={len(skipped)}"
    )
    skipped_pytest = [name for name in skipped if is_pytest_style(checkout / "tests" / "unit" / name)]
    if skipped_pytest:
        print(SKIPPED_PYTEST_PREFIX + ", ".join(skipped_pytest))
    if not importable:
        print("No importable pure-python unit tests found in tests/unit/", file=sys.stderr)
        return 1

    print(f"[ci_unit] running pytest for {len(importable)} importable module(s)")
    if pytest_main is None:
        pytest_main = _run_pytest_shards
    try:
        return int(pytest_main(["--pyargs", *importable]))
    except Exception as exc:
        print(f"[ci_unit] pytest execution failed: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    """Run the unit-test subset from the current checkout."""
    return run_ci_unit()


if __name__ == "__main__":
    raise SystemExit(main())

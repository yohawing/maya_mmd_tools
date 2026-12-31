"""Public Python contract, independent of a running Maya host."""

import ast
import inspect
from unittest.mock import Mock

import pytest

from mmd_tools.services import export_workflow_service as export
from mmd_tools.validation.export_validator import ExportValidationReport
from tools.docs_api_reference import generate, summary


@pytest.mark.parametrize("method,suffix", [
    ("validate", "pmx"), ("prepare_vmd", "vmd"),
    ("execute", "pmx"), ("execute", "vmd"), ("execute", "vpd"),
])
def test_export_options_before_preflight(method, suffix):
    preflight, writer, progress = Mock(), Mock(), Mock()
    service = export.ExportWorkflowService(
        scene_preflight=preflight, model_action=writer, vmd_action=writer, vpd_action=writer
    )
    result = getattr(service, method)(
        export.ExportWorkflowRequest("out." + suffix, {"fram_range": (1, 2)}),
        progress_callback=progress,
    )
    assert result.state == "Blocked" and result.report.is_blocking
    assert isinstance(result.error, ValueError)
    assert "fram_range" in str(result.error)
    assert ", ".join(sorted(export.PUBLIC_OPTIONS)) in str(result.error)
    assert not preflight.mock_calls and not writer.mock_calls and not progress.mock_calls


def test_export_accepts_known_keys():
    preflight = Mock()
    preflight.run.return_value.metadata = {"format": "vmd"}
    preflight.run.return_value.report = ExportValidationReport("vmd", ())
    options = dict.fromkeys(export.PUBLIC_OPTIONS | export.INTERNAL_OPTIONS)
    result = export.ExportWorkflowService(scene_preflight=preflight).validate(
        export.ExportWorkflowRequest("out.vmd", options)
    )
    assert result.state == "Ready"
    preflight.run.assert_called_once()


def test_documented_export_options():
    doc = inspect.getdoc(export.ExportWorkflowRequest).split("Options:\n")[1]
    keys = [line.split()[0] for line in doc.splitlines()]
    assert sorted(keys) == sorted(export.PUBLIC_OPTIONS)
    assert export.PUBLIC_OPTIONS.isdisjoint(export.INTERNAL_OPTIONS)


def test_generate_reference(tmp_path):
    generate(tmp_path / "reference.md")
    text = (tmp_path / "reference.md").read_text(encoding="utf-8")
    assert "scale: float = 1.0" in text and "-> ImportResult" in text
    assert "cmds_module" not in text


def test_public_docstrings_are_required_in_english():
    for doc in ("", '"""日本語"""'):
        with pytest.raises(ValueError):
            summary(ast.parse(f"def f():\n    {doc or 'pass'}").body[0], "f")

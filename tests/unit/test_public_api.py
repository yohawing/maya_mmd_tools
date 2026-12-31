"""Public Python contract, independent of a running Maya host."""

import ast
import dataclasses
import inspect

import pytest

from mmd_tools.services import export_workflow_service as export
from tools.docs_api_reference import PUBLIC, generate, summary


def test_export_request_rejects_unknown_options():
    with pytest.raises(TypeError, match="fram_range"):
        export.ExportWorkflowRequest("out.vmd", fram_range=(1, 2))


def test_export_passes_only_set_options():
    options = export.ExportWorkflowService._options(export.ExportWorkflowRequest("out.pmx"))
    assert options == {
        "file_path": "out.pmx", "require_target": True, "authoring_semantics": "auto",
        "motion_scale": 1.0, "bake_timeline_exact_run_reduction": True,
    }


def test_documented_export_options():
    names = [field.name for field in dataclasses.fields(export.ExportWorkflowRequest)]
    doc = inspect.getdoc(export.ExportWorkflowRequest).split("Options:\n")[1]
    assert [line.split()[0] for line in doc.splitlines()] == names
    assert next(n["ExportWorkflowRequest"] for _, _, n in PUBLIC if "ExportWorkflowRequest" in n).split() == names


def test_generate_reference(tmp_path):
    generate(tmp_path / "reference.md")
    text = (tmp_path / "reference.md").read_text(encoding="utf-8")
    assert "scale: float = 1.0" in text and "-> ImportResult" in text
    assert "cmds_module" not in text


def test_public_docstrings_are_required_in_english():
    for doc in ("", '"""日本語"""'):
        with pytest.raises(ValueError):
            summary(ast.parse(f"def f():\n    {doc or 'pass'}").body[0], "f")

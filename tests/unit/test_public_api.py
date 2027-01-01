"""Public Python contract, independent of a running Maya host."""

import ast
import dataclasses
import inspect

import pytest

from mmd_tools.io import exporter as export
from tools.docs_api_reference import PUBLIC, generate, summary


def test_export_request_rejects_unknown_options():
    with pytest.raises(TypeError, match="fram_range"):
        export.ExportRequest("out.vmd", fram_range=(1, 2))


def test_export_passes_only_set_options():
    options = export.Exporter._options(export.ExportRequest("out.pmx"))
    assert options == {
        "file_path": "out.pmx", "require_model": True, "authoring_semantics": "auto",
        "motion_scale": 1.0, "reduce_constant_keys": True,
    }


def test_documented_export_options():
    names = [field.name for field in dataclasses.fields(export.ExportRequest)]
    doc = inspect.getdoc(export.ExportRequest).split("Options:\n")[1]
    assert [line.split()[0] for line in doc.splitlines()] == names
    assert next(n["ExportRequest"] for _, n in PUBLIC if "ExportRequest" in n).split() == names


def test_generate_reference(tmp_path):
    generate(tmp_path)
    text = (tmp_path / "(reading-and-writing)/io.md").read_text(encoding="utf-8")
    assert "scale: float = 1.0" in text and "-> ImportResult" in text
    assert "cmds_module" not in text
    index = (tmp_path / "index.md").read_text(encoding="utf-8")
    assert "- [`import_model`](/api/reference/io#import_model): " in index
    assert index.count("### [mmd_tools.io]") == 1 and "## ImportResult" in text and "## ExportRequest" in text
    assert index.index("## Physics") < index.index("### [mmd_tools.core.physics](/api/reference/physics)")
    assert (tmp_path / "(physics)/physics.md").is_file()


def test_public_docstrings_are_required_in_english():
    for doc in ("", '"""日本語"""'):
        with pytest.raises(ValueError):
            summary(ast.parse(f"def f():\n    {doc or 'pass'}").body[0], "f")

"""Public Python contract, independent of a running Maya host."""

import inspect
from unittest.mock import Mock

import pytest

from mmd_tools.actions import import_model_action as model, import_vmd_action as vmd
from mmd_tools.services import export_workflow_service as export
from mmd_tools.services.settings_service import SettingsService
from mmd_tools.validation.export_validator import ExportValidationReport
from tools.docs_api_reference import generate, sections


IMPORTS = [
    (model, model.ImportModelAction, model.ImportModelRequest),
    (vmd, vmd.ImportVmdAction, vmd.ImportVmdRequest),
]


@pytest.mark.parametrize("module,action,request_type", IMPORTS)
def test_import_options_before_scene_reset(module, action, request_type):
    reset, importer = Mock(), Mock(return_value=True)
    instance = action(importer=importer, new_scene=reset)
    result = instance.execute(request_type("input", {"scle": 2}, create_new_scene=True))
    assert not result.succeeded and result.outcome == "fatal"
    assert isinstance(result.error, ValueError)
    assert "scle" in str(result.error)
    assert ", ".join(sorted(module.PUBLIC_OPTIONS)) in str(result.error)
    reset.assert_not_called()
    importer.assert_not_called()

    options = dict.fromkeys(module.PUBLIC_OPTIONS | module.INTERNAL_OPTIONS)
    assert instance.execute(request_type("input", options)).succeeded
    importer.assert_called_once_with("input", options=options)


@pytest.mark.parametrize("development", [False, True])
def test_presenter_combines_model_and_motion_settings(development, monkeypatch):
    monkeypatch.setattr(
        "mmd_tools.converters.material_morph_runtime.detect_effective_vp2_draw_api",
        lambda: "directx11",
    )
    settings = SettingsService(settings_store={})
    options = settings.build_pmx_import_options(development_mode=development)
    options["profile"] = {}
    assert model.ImportModelAction(importer=Mock(return_value="root")).execute(
        model.ImportModelRequest("model.pmx", options)
    ).succeeded
    options.update(settings.build_vmd_import_options("root"))
    options["scene_animation_only"] = False
    assert vmd.ImportVmdAction(importer=Mock(return_value=True)).execute(
        vmd.ImportVmdRequest("motion.vmd", options)
    ).succeeded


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


@pytest.mark.parametrize("module,request_type", [
    (model, model.ImportModelRequest), (vmd, vmd.ImportVmdRequest),
    (export, export.ExportWorkflowRequest),
])
def test_documented_options(module, request_type):
    keys = [row[0] for row in sections(inspect.getdoc(request_type))["Options"]]
    assert sorted(keys) == sorted(module.PUBLIC_OPTIONS)
    assert module.PUBLIC_OPTIONS.isdisjoint(module.INTERNAL_OPTIONS)


def test_generate_reference(tmp_path):
    generate(tmp_path)
    assert (tmp_path / "index.md").is_file()

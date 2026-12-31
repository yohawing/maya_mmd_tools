"""Public Python contract, independent of a running Maya host."""

import inspect
from pathlib import Path
import re
from unittest.mock import Mock

import pytest

from mmd_tools.actions import import_model_action as model, import_vmd_action as vmd
from mmd_tools.core.humanik_frontend import HumanIkFrontendSession
from mmd_tools.services import export_workflow_service as export
from mmd_tools.services.scene_model_service import SceneModelService
from mmd_tools.services.settings_service import SettingsService
from mmd_tools.validation.export_validator import ExportValidationReport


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


DOC = (Path(__file__).resolve().parents[2] / "docs/reference/python-api.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("module,request_type", [
    (model, model.ImportModelRequest), (vmd, vmd.ImportVmdRequest),
    (export, export.ExportWorkflowRequest),
])
def test_documented_options(module, request_type):
    table = DOC.split("### " + request_type.__name__ + ".options\n", 1)[1].split("\n\n", 1)[0]
    keys = re.findall(r"^\| `(\w+)` \|", table, re.M)
    assert sorted(keys) == sorted(module.PUBLIC_OPTIONS)
    assert module.PUBLIC_OPTIONS.isdisjoint(module.INTERNAL_OPTIONS)


def test_documented_calls():
    methods = {
        SceneModelService: "list_mmd_models resolve_model_from_selection get_model_skeleton",
        model.ImportModelAction: "execute",
        vmd.ImportVmdAction: "execute",
        export.ExportWorkflowService: "validate execute",
        HumanIkFrontendSession: (
            "setup_and_characterize enter_source_mode enter_external_source_mode "
            "create_control_rig enter_target_mode bake_to_mmd_rig bake_to_control_rig "
            "bake_from_control_rig restore_mmd_rig"
        ),
    }
    expected = []
    for cls, names in methods.items():
        for name in names.split():
            params = list(inspect.signature(getattr(cls, name)).parameters.values())[1:]
            expected.append(f"{cls.__name__}.{name}" + _arguments(params))
    for cls in (model.ImportModelRequest, vmd.ImportVmdRequest, export.ExportWorkflowRequest):
        expected.append(cls.__name__ + _arguments(inspect.signature(cls).parameters.values()))
    documented = re.findall(r"^\| `([^\n`]+\(.*?\))` \|", DOC, re.M)
    assert sorted(documented) == sorted(expected)


def _arguments(params):
    return str(inspect.Signature([p.replace(annotation=inspect.Parameter.empty) for p in params]))

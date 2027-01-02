"""読み込み関数と export action の Maya 非依存の実行境界をまとめて検証する。"""

import inspect
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests.common.maya_stub import install_headless_ui_stubs

install_headless_ui_stubs()

from mmd_tools.actions.export_model_action import (  # noqa: E402
    ExportModelAction,
    ExportModelRequest,
    _default_collect_model_data,
)
from mmd_tools.converters.authoring_export_bridge import (  # noqa: E402
    AuthoringExportIntegrationError,
)
from mmd_tools.core.constants import DEFAULT_IMPORT_SCALE  # noqa: E402
from mmd_tools.core.exceptions import MMDImportException  # noqa: E402
from mmd_tools.io import import_model, import_vmd  # noqa: E402
from mmd_tools.services.settings_service import SettingsService  # noqa: E402
from mmd_tools.validation.export_validator import ExportValidationError  # noqa: E402

_IMPORTER = "mmd_tools.io.mmd_importer"


class TestImportFunctions(unittest.TestCase):
    """import_model / import_vmd の引数・結果・失敗の契約を検証する。"""

    def setUp(self):
        self.core = self._patch("import_mmd_file", return_value="root")
        self._patch("_physics_bake_warnings", return_value=[])
        self._patch("_full_path", side_effect=lambda node: f"|{node}")
        self.draw_api = self._patch("detect_effective_vp2_draw_api", return_value="directx11")

    def _patch(self, name, **kwargs):
        patcher = mock.patch(f"{_IMPORTER}.{name}", **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_every_argument_reaches_the_importer(self):
        for function, path in ((import_model, "a.pmx"), (import_model, "a.pmd"), (import_vmd, "a.vmd")):
            with self.subTest(path=path):
                names = [name for name in inspect.signature(function).parameters if name != "path"]
                values = {name: object() for name in names}
                function(path, **values)

                args, kwargs = self.core.call_args
                self.assertEqual(args, (path,))
                self.assertIs(kwargs["progress_callback"], values.pop("progress_callback"))
                for name, key in (("use_mmd_renderer", "use_cpp_vp2_ownership"), ("model_root", "target_model")):
                    if name in values:
                        values[key] = values.pop(name)
                for name, value in values.items():
                    self.assertIs(kwargs["options"][name], value)

    def test_mmd_renderer_follows_the_viewport_unless_given(self):
        for api, given, expected in (
            ("directx11", None, True),
            ("opengl", None, False),
            ("openglcore", None, False),
            ("opengl", True, True),
            ("directx11", False, False),
        ):
            with self.subTest(api=api, given=given):
                self.draw_api.return_value = api
                import_model("a.pmx", use_mmd_renderer=given)
                self.assertIs(self.core.call_args.kwargs["options"]["use_cpp_vp2_ownership"], expected)

    def test_default_scale_is_the_one_motion_falls_back_to(self):
        self.assertEqual(inspect.signature(import_model).parameters["scale"].default, DEFAULT_IMPORT_SCALE)

    def test_settings_options_are_accepted_by_the_functions(self):
        for development_mode in (False, True):
            with self.subTest(development_mode=development_mode), mock.patch.object(
                SettingsService, "is_development_mode", return_value=development_mode
            ):
                model = SettingsService().build_pmx_import_options()
                motion = SettingsService().build_vmd_import_options("|root")
                self.assertLessEqual(set(model), set(inspect.signature(import_model).parameters))
                self.assertLessEqual(set(motion), set(inspect.signature(import_vmd).parameters))

    def test_result_has_full_root_and_profile_warnings(self):
        profile = {
            "warnings": ["general"],
            "vmd_converter": {"warnings": ["vmd"]},
            "bone_converter": {"warnings": ["bone"], "rig_converter": {"warnings": ["rig"]}},
            "bone_morph_runtime": {"warnings": ["bone morph"]},
            "texture_issues": ["texture"],
            "mesh_converter": {"unresolved_textures": ["unresolved"]},
        }

        def importer(_path, options, progress_callback):
            options["profile"].update(profile)
            return "root"

        self.core.side_effect = importer
        for result in (import_model("a.pmx"), import_vmd("a.vmd", "root")):
            self.assertEqual(result.model_root, "|root")
            self.assertEqual(result.diagnostics, profile)
            self.assertEqual(
                result.warnings, ["general", "vmd", "bone", "rig", "bone morph", "texture", "unresolved"]
            )

    def test_camera_only_motion_has_no_root(self):
        def importer(_path, options, progress_callback):
            options.pop("target_model")
            return True

        self.core.side_effect = importer
        self.assertIsNone(import_vmd("camera.vmd", "root").model_root)

    def test_failures_are_import_exceptions(self):
        original = MMDImportException("bad file")
        self.core.side_effect = original
        with self.assertRaises(MMDImportException) as caught:
            import_model("a.pmx")
        self.assertIs(caught.exception, original)

        self.core.side_effect = RuntimeError("boom")
        with self.assertRaisesRegex(MMDImportException, "boom"):
            import_vmd("a.vmd", "root")

        self.core.side_effect = None
        self.core.return_value = None
        with self.assertRaises(MMDImportException):
            import_model("a.pmx")

    def test_wrong_file_kind_is_rejected_before_import(self):
        for function, path in ((import_model, "a.vmd"), (import_vmd, "a.pmx")):
            with self.assertRaises(MMDImportException):
                function(path)
        self.core.assert_not_called()


class TestExportModelAction(unittest.TestCase):
    """PMX model export action の最小依存境界を検証する。"""

    def test_execute_exports_pmx_from_model_data(self):
        model_data = {
            "vertices": [{"position": [0.0, 0.0, 0.0]}],
            "faces": [[0, 0, 0]],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "out.pmx"
            exporter = _FakePmxExporter()
            options = {
                "file_path": str(output_path),
                "export_format": "pmx",
                "model_data": model_data,
            }
            action = ExportModelAction(
                pmx_exporter=exporter,
                collector=None,
                output_verifier=None,
            )

            result = action.execute(ExportModelRequest(file_path=str(output_path), options=options))

            self.assertTrue(result.succeeded)
            self.assertEqual(result.exported_path, str(output_path))
            self.assertIsNone(result.error)
            self.assertEqual(output_path.read_bytes(), b"fake pmx bytes")
            writer_path = Path(exporter.calls[0][0])
            self.assertEqual(writer_path.parent, output_path.parent)
            self.assertEqual(writer_path.suffix, ".pmx")
            self.assertNotEqual(writer_path, output_path)
            self.assertFalse(writer_path.exists())

    def test_blocking_model_data_skips_injected_writer_without_maya_defaults(self):
        """Injected plain-Python writers remain usable on a blocking payload."""
        model_data = {
            "vertices": [{"position": [0.0, 0.0, 0.0], "bone_indices": [0]}],
            "faces": [[0, 0, 0]],
            "materials": [{"name": "mat", "face_count": 3}],
            "bones": None,
            "morphs": [{"type": "flip", "offsets": []}],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "blocked.pmx"
            exporter = _FakePmxExporter()
            action = ExportModelAction(
                pmx_exporter=exporter,
                collector=None,
                output_verifier=None,
            )

            result = action.execute(
                ExportModelRequest(
                    file_path=str(output_path),
                    options={"export_format": "pmx", "model_data": model_data},
                )
            )

            self.assertFalse(result.succeeded)
            self.assertIsInstance(result.error, ExportValidationError)
            self.assertTrue(result.validation_report.is_blocking)
            self.assertEqual(exporter.calls, [])
            self.assertFalse(output_path.exists())

    def test_default_collector_projects_authoring_spec_for_registry_root(self):
        oracle = {"vertices": [{"position": [0, 0, 0]}], "faces": [[0, 0, 0]], "marker": "oracle"}
        calls = []

        class FakeCollector:
            def collect(self, options):
                calls.append(("collect", options))
                return oracle

        class FakeAdapter:
            def attribute_exists(self, attr, node):
                return attr == "mmd_model_registry" and node == "|root"

            def list_relatives(self, node, **kwargs):
                return []

        class FakeBackend:
            def __init__(self, adapter):
                calls.append(("backend", adapter))

        class FakeSceneAdapter:
            def __init__(self, backend):
                calls.append(("reader", backend))

            def read_spec(self, root):
                calls.append(("read", root))
                return "spec"

        def bridge(spec, payload):
            calls.append(("bridge", spec, payload))
            return {"projected": True}

        with (
            mock.patch("mmd_tools.converters.export_scene_collector.ExportSceneCollector", FakeCollector),
            mock.patch("mmd_tools.adapters.maya_cmds_adapter.MayaCmdsAdapter", FakeAdapter),
            mock.patch("mmd_tools.adapters.maya_scene_metadata_backend.MayaSceneMetadataBackend", FakeBackend),
            mock.patch("mmd_tools.adapters.scene_metadata_adapter.SceneMetadataAdapter", FakeSceneAdapter),
            mock.patch("mmd_tools.converters.authoring_export_bridge.project_authoring_spec", bridge),
        ):
            projected = _default_collect_model_data(
                {"target_model": "|root", "export_format": "pmx"}
            )

        self.assertEqual(projected, {"projected": True})
        self.assertEqual([entry[0] for entry in calls], ["collect", "backend", "reader", "read", "bridge"])
        self.assertIs(calls[-1][2], oracle)

    def test_default_collector_explicit_legacy_skips_authoring_route(self):
        oracle = {"vertices": [], "faces": [], "marker": "oracle"}

        class FakeCollector:
            def collect(self, options):
                return oracle

        with (
            mock.patch("mmd_tools.converters.export_scene_collector.ExportSceneCollector", FakeCollector),
            mock.patch(
                "mmd_tools.adapters.maya_cmds_adapter.MayaCmdsAdapter",
                side_effect=AssertionError("legacy must not construct authoring adapter"),
            ),
        ):
            result = _default_collect_model_data(
                {"target_model": "|root", "export_format": "pmx", "authoring_semantics": "legacy"}
            )

        self.assertIs(result, oracle)

    def test_default_collector_registry_failure_does_not_fallback_to_oracle(self):
        oracle = {"vertices": [], "faces": []}

        class FakeCollector:
            def collect(self, options):
                return oracle

        class FakeAdapter:
            def attribute_exists(self, attr, node):
                return attr == "mmd_model_registry"

            def list_relatives(self, node, **kwargs):
                return []

        class FailingBackend:
            def __init__(self, adapter):
                pass

        class FailingSceneAdapter:
            def __init__(self, backend):
                pass

            def read_spec(self, root):
                raise ValueError("broken registry metadata")

        with (
            mock.patch("mmd_tools.converters.export_scene_collector.ExportSceneCollector", FakeCollector),
            mock.patch("mmd_tools.adapters.maya_cmds_adapter.MayaCmdsAdapter", FakeAdapter),
            mock.patch("mmd_tools.adapters.maya_scene_metadata_backend.MayaSceneMetadataBackend", FailingBackend),
            mock.patch("mmd_tools.adapters.scene_metadata_adapter.SceneMetadataAdapter", FailingSceneAdapter),
        ):
            with self.assertRaises(ValueError):
                _default_collect_model_data({"target_model": "|root", "export_format": "pmx"})

    def test_default_collector_mesh_only_root_keeps_oracle_payload(self):
        oracle = {"vertices": [], "faces": [], "marker": "oracle"}

        class FakeCollector:
            def collect(self, options):
                return oracle

        class MeshOnlyAdapter:
            def attribute_exists(self, attr, node):
                return False

            def list_relatives(self, node, **kwargs):
                return []

        with (
            mock.patch("mmd_tools.converters.export_scene_collector.ExportSceneCollector", FakeCollector),
            mock.patch("mmd_tools.adapters.maya_cmds_adapter.MayaCmdsAdapter", MeshOnlyAdapter),
        ):
            result = _default_collect_model_data({"target_model": "|root", "export_format": "pmx"})

        self.assertIs(result, oracle)

    def test_default_collector_uses_current_model_root_as_authority(self):
        oracle = {"vertices": [], "faces": []}
        collect_options = []

        class FakeCollector:
            def collect(self, options):
                collect_options.append(options)
                return oracle

        with (
            mock.patch("maya.cmds.ls", side_effect=AssertionError("selection fallback called")),
            mock.patch("mmd_tools.converters.export_scene_collector.ExportSceneCollector", FakeCollector),
        ):
            result = _default_collect_model_data(
                {
                    "current_model_root": "|root",
                    "export_format": "pmx",
                    "authoring_semantics": "legacy",
                }
            )

        self.assertIs(result, oracle)
        self.assertEqual(collect_options[0]["target_model"], "|root")

    def test_default_collector_rejects_missing_target_without_selection_fallback(self):
        with mock.patch("maya.cmds.ls", side_effect=AssertionError("selection fallback called")):
            with self.assertRaisesRegex(ValueError, "current_model_root"):
                _default_collect_model_data({"export_format": "pmx"})

    def test_execute_reports_missing_collector_or_data(self):
        options = {"file_path": "out.pmx", "export_format": "pmx"}
        action = ExportModelAction(pmx_exporter=_FakePmxExporter(), collector=None)

        result = action.execute(ExportModelRequest(file_path="out.pmx", options=options))

        self.assertFalse(result.succeeded)
        self.assertIsNone(result.exported_path)
        self.assertIsInstance(result.error, ValueError)
        self.assertIn("Model export requires model_data or a collector", result.status_message)

    def test_execute_preserves_authoring_integration_report(self):
        def failing_collector(_options):
            raise AuthoringExportIntegrationError(
                "semantic data differs from the scene oracle",
                path="morphs[0].offsets",
            )

        action = ExportModelAction(
            pmx_exporter=_FakePmxExporter(),
            collector=failing_collector,
            output_verifier=None,
        )
        result = action.execute(
            ExportModelRequest(file_path="out.pmx", options={"export_format": "pmx"})
        )

        self.assertFalse(result.succeeded)
        self.assertIsInstance(result.error, AuthoringExportIntegrationError)
        self.assertIsNotNone(result.validation_report)
        self.assertEqual(result.validation_report.issues[0].code, "INPUT_INVALID")
        self.assertEqual(
            result.validation_report.issues[0].details["field"], "morphs[0].offsets"
        )

    def test_execute_reports_unsupported_format(self):
        options = {"file_path": "out.obj", "export_format": "obj", "model_data": {"vertices": [1]}}
        action = ExportModelAction(collector=None)

        result = action.execute(ExportModelRequest(file_path="out.obj", options=options))

        self.assertFalse(result.succeeded)
        self.assertIsInstance(result.error, ValueError)
        self.assertIn("model export format obj is not supported", result.status_message)

    def test_request_preserves_options_for_future_exporter_boundary(self):
        options = {"file_path": "out.pmx", "export_format": "pmx"}

        request = ExportModelRequest(file_path="out.pmx", options=options)

        self.assertIs(request.options, options)


class _FakePmxExporter:
    def __init__(self):
        self.calls = []

    def export_pmx_model(self, file_path, model_data):
        self.calls.append((file_path, model_data))
        Path(file_path).write_bytes(b"fake pmx bytes")


if __name__ == "__main__":
    unittest.main()

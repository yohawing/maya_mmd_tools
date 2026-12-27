"""Maya startup hook native-plugin discovery and loading contracts."""

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch


def _load_user_setup_module():
    """Load userSetup.py with the smallest possible Maya module stub."""
    fake_cmds = MagicMock(name="maya.cmds")
    fake_om = SimpleNamespace(MGlobal=MagicMock(name="MGlobal"))
    fake_maya = ModuleType("maya")
    fake_maya.cmds = fake_cmds
    fake_api = ModuleType("maya.api")
    fake_api.OpenMaya = fake_om

    module_name = "maya_mmd_tools_test_user_setup"
    module_path = Path(__file__).resolve().parents[2] / "userSetup.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(
        sys.modules,
        {
            "maya": fake_maya,
            "maya.cmds": fake_cmds,
            "maya.api": fake_api,
            "maya.api.OpenMaya": fake_om,
        },
    ):
        spec.loader.exec_module(module)
    return module, fake_cmds


class TestUserSetupCppAutoload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_setup, cls.cmds = _load_user_setup_module()

    def setUp(self):
        self.cmds.about.return_value = "2026"

    def test_default_prefers_release_but_explicit_debug_still_wins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            builds = {}
            for config in ("Release", "Debug"):
                plugin = root / "plug-ins" / "2026" / config / "mmd_tools_cpp.mll"
                plugin.parent.mkdir(parents=True)
                plugin.write_bytes(b"plugin")
                builds[config] = plugin
            for explicit, expected in (("", "Release"), ("Debug", "Debug")):
                with self.subTest(explicit=explicit), patch.dict(
                    os.environ,
                    {"MMD_TOOLS_CPP_PLUGIN_2026": "", "MMD_TOOLS_CPP_PLUGIN": "",
                     "MMD_TOOLS_CPP_CONFIG_2026": "", "MMD_TOOLS_CPP_CONFIG": explicit},
                ), patch.object(self.user_setup, "_mmd_tools_roots", return_value=[root]):
                    self.assertEqual(self.user_setup._mmd_tools_cpp_plugin_path(), builds[expected])

    def test_version_specific_environment_path_has_priority(self):
        with tempfile.TemporaryDirectory() as directory:
            explicit = Path(directory) / "mmd_tools_cpp.mll"
            explicit.write_bytes(b"plugin")
            with patch.dict(
                os.environ,
                {
                    "MMD_TOOLS_CPP_PLUGIN_2026": str(explicit),
                    "MMD_TOOLS_CPP_PLUGIN": str(Path(directory) / "other.mll"),
                },
                clear=False,
            ):
                actual = self.user_setup._mmd_tools_cpp_plugin_path()

        self.assertEqual(actual, explicit)

    def test_debug_then_release_candidate_order_matches_fast_importer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release = root / "plug-ins" / "2026" / "Release" / "mmd_tools_cpp.mll"
            release.parent.mkdir(parents=True)
            release.write_bytes(b"plugin")
            with patch.dict(
                os.environ,
                {
                    "MMD_TOOLS_CPP_PLUGIN_2026": "",
                    "MMD_TOOLS_CPP_PLUGIN": "",
                    "MMD_TOOLS_CPP_CONFIG_2026": "Debug",
                    "MMD_TOOLS_CPP_CONFIG": "Debug",
                },
                clear=False,
            ):
                with patch.object(self.user_setup, "_mmd_tools_roots", return_value=[root]):
                    actual = self.user_setup._mmd_tools_cpp_plugin_path()

        self.assertEqual(actual, release)

    def test_autoload_prepares_directory_and_loads_selected_plugin(self):
        plugin = Path("F:/mmd_tools/plug-ins/2026/Debug/mmd_tools_cpp.mll")
        self.cmds.loadPlugin.reset_mock()
        with patch.dict(os.environ, {"MMD_TOOLS_CPP_AUTOLOAD": "1"}, clear=False):
            with patch.object(
                self.user_setup, "_mmd_tools_cpp_plugin_path", return_value=plugin
            ):
                with patch.object(
                    self.user_setup, "_mmd_tools_cpp_plugin_loaded", return_value=False
                ):
                    with patch.object(
                        self.user_setup, "_prepare_mmd_tools_cpp_plugin_directory"
                    ) as prepare:
                        self.user_setup._load_mmd_tools_cpp_plugin()

        prepare.assert_called_once_with(plugin)
        self.cmds.loadPlugin.assert_called_once_with(str(plugin), quiet=True)

    def test_autoload_reuses_already_loaded_exact_path(self):
        with tempfile.TemporaryDirectory() as directory:
            plugin = Path(directory) / "mmd_tools_cpp.mll"
            plugin.write_bytes(b"plugin")

            def plugin_info(name=None, **kwargs):
                if kwargs.get("listPlugins"):
                    return ["mmd_tools_cpp"]
                if kwargs.get("loaded"):
                    return True
                if kwargs.get("path"):
                    return str(plugin)
                return None

            self.cmds.pluginInfo.side_effect = plugin_info
            self.cmds.loadPlugin.reset_mock()
            try:
                with patch.dict(os.environ, {"MMD_TOOLS_CPP_AUTOLOAD": "1"}, clear=False):
                    with patch.object(
                        self.user_setup, "_mmd_tools_cpp_plugin_path", return_value=plugin
                    ):
                        with patch.object(
                            self.user_setup, "_prepare_mmd_tools_cpp_plugin_directory"
                        ) as prepare:
                            self.user_setup._load_mmd_tools_cpp_plugin()
            finally:
                self.cmds.pluginInfo.side_effect = None

        prepare.assert_not_called()
        self.cmds.loadPlugin.assert_not_called()

    def test_setup_attempts_cpp_before_python_plugin(self):
        events = []
        self.cmds.loadPlugin.reset_mock()
        self.cmds.loadPlugin.side_effect = lambda path, quiet: events.append("python")

        try:
            with patch.object(
                self.user_setup,
                "_load_mmd_tools_cpp_plugin",
                side_effect=lambda: events.append("cpp"),
            ):
                with patch.object(
                    self.user_setup, "_mmd_tools_plugin_path", return_value="mmd_tools_plugin.py"
                ):
                    with patch.object(
                        self.user_setup, "_mmd_tools_plugin_loaded", return_value=False
                    ):
                        self.user_setup.mmd_tools_setup()
        finally:
            self.cmds.loadPlugin.side_effect = None

        self.assertEqual(events, ["cpp", "python"])

    def test_setup_loads_python_plugin_when_cpp_load_fails(self):
        self.cmds.loadPlugin.reset_mock()
        with patch.object(
            self.user_setup,
            "_load_mmd_tools_cpp_plugin",
            side_effect=RuntimeError("native load failed"),
        ):
            with patch.object(
                self.user_setup, "_mmd_tools_plugin_path", return_value="mmd_tools_plugin.py"
            ):
                with patch.object(
                    self.user_setup, "_mmd_tools_plugin_loaded", return_value=False
                ):
                    self.user_setup.mmd_tools_setup()

        self.cmds.loadPlugin.assert_called_once_with("mmd_tools_plugin.py", quiet=True)

    def test_setup_loads_python_plugin_when_cpp_artifact_is_missing(self):
        self.cmds.loadPlugin.reset_mock()
        with patch.dict(os.environ, {"MMD_TOOLS_CPP_AUTOLOAD": "1"}, clear=False):
            with patch.object(
                self.user_setup, "_mmd_tools_cpp_plugin_path", return_value=None
            ):
                with patch.object(
                    self.user_setup, "_mmd_tools_plugin_path", return_value="mmd_tools_plugin.py"
                ):
                    with patch.object(
                        self.user_setup, "_mmd_tools_plugin_loaded", return_value=False
                    ):
                        self.user_setup.mmd_tools_setup()

        self.cmds.loadPlugin.assert_called_once_with("mmd_tools_plugin.py", quiet=True)

    def test_schedule_uses_pyside2_and_skips_batch(self):
        timer = MagicMock()
        qt_core = ModuleType("PySide2.QtCore")
        qt_core.QTimer = timer
        qt = {"PySide6": None, "PySide6.QtCore": None, "PySide2": ModuleType("PySide2"),
              "PySide2.QtCore": qt_core}
        for batch, calls in ((True, 0), (False, 1)):
            with self.subTest(batch=batch), patch.dict(sys.modules, qt):
                self.cmds.about.return_value = batch
                self.user_setup.mmd_tools_schedule_setup()
                self.assertEqual(timer.singleShot.call_count, calls)


if __name__ == "__main__":
    unittest.main()

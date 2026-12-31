"""Time Editor tool registration and Maya menu command contracts."""
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from mmd_tools.tools import time_editor_clips as tool

MODELS = "mmd_tools.scene.SceneModels.list_model_roots"
RESOLVE = "mmd_tools.scene.SceneModels.get_selected_model_root"


class TestTimeEditorMenu(unittest.TestCase):
    def setUp(self):
        self.cmds = MagicMock()
        self.cmds.menuItem.return_value = "Tools|TimeEditor"
        menu = tool.install_menu_item("Tools", cmds_module=self.cmds)
        parent, *items = self.cmds.menuItem.call_args_list
        self.assertEqual(parent.kwargs, dict(parent="Tools", label="Time Editor", subMenu=True))
        self.assertEqual(menu, tool.MENU_ITEM_ID)
        self.assertEqual([item.kwargs["parent"] for item in items], ["Tools|TimeEditor"] * 2)
        self.cmds.ls.return_value = []
        self.assertEqual([item.kwargs["label"] for item in items],
                         ["Import VMD as Clip...", "Convert Animation to Clip"])
        self.import_command, self.convert_command = [item.kwargs["command"] for item in items]

    @patch("mmd_tools.tools.time_editor_clips._ask_target")
    @patch("mmd_tools.core.mmd_time_editor.import_vmd_clip")
    @patch("mmd_tools.core.vmd_data.VmdData.parse_file")
    @patch("mmd_tools.services.settings_service.SettingsService.build_vmd_import_options")
    def test_import_model_vmd_asks_for_the_model(self, options, parse, add, ask):
        ask.return_value = (True, "|a")
        options.return_value = {"model_root": "|a", "use_animation_layers": True, "scene_fps": 60}
        parse.return_value.bone_frames = [object()]
        path = "表情.vmd"
        self.cmds.fileDialog2.return_value = [path]
        add.return_value = SimpleNamespace(name="motion")
        self.assertEqual(self.import_command(), add.return_value)
        self.assertEqual(ask.call_args.args[1:], ("VMD: 表情.vmd", "Import", False))
        options.assert_called_once_with("|a")
        parse.assert_called_once_with(path)
        add.assert_called_once_with(path, "|a", vmd_data=parse.return_value, scene_fps=60)

        add.reset_mock()
        ask.return_value = (False, None)  # Cancel
        self.assertIsNone(self.import_command())
        add.assert_not_called()

    @patch("mmd_tools.tools.time_editor_clips._ask_target")
    @patch("mmd_tools.core.mmd_time_editor.import_vmd_clip", return_value=SimpleNamespace(name="camera"))
    @patch("mmd_tools.core.vmd_data.VmdData.parse_file")
    @patch("mmd_tools.services.settings_service.SettingsService.build_vmd_import_options")
    def test_camera_vmd_goes_to_camera_without_dialog(self, options, parse, add, ask):
        options.return_value = {"model_root": None, "scene_fps": 60}
        self.cmds.fileDialog2.return_value = ["cam.vmd"]
        parse.return_value.bone_frames = []
        parse.return_value.morph_frames = []
        self.assertEqual(self.import_command(), add.return_value)
        ask.assert_not_called()
        add.assert_called_once_with("cam.vmd", None, vmd_data=parse.return_value, scene_fps=60)

    @patch("mmd_tools.tools.time_editor_clips._ask_target")
    @patch("mmd_tools.core.mmd_time_editor.convert_scene_animation_to_clip")
    def test_convert_asks_for_model_or_camera(self, convert, ask):
        convert.return_value = SimpleNamespace(name="take")
        for target in ("|model", None):
            ask.return_value = (True, target)
            self.assertEqual(self.convert_command(), convert.return_value)
            convert.assert_called_with(target)
        self.assertEqual(ask.call_args.args[2:], ("Convert", True))
        ask.return_value = (False, None)
        convert.reset_mock()
        self.assertIsNone(self.convert_command())
        convert.assert_not_called()
        self.cmds.fileDialog2.assert_not_called()

    @patch("mmd_tools.tools.time_editor_clips._ask_target", return_value=(True, None))
    @patch("mmd_tools.core.mmd_time_editor.convert_scene_animation_to_clip", side_effect=ValueError("No keys"))
    def test_error_is_reported(self, convert, ask):
        self.assertIsNone(self.convert_command())
        self.cmds.warning.assert_called_once_with("Could not create Time Editor clip: No keys")


class TestAskTarget(unittest.TestCase):
    def setUp(self):
        self.cmds = MagicMock()
        self.camera = []
        self.selection = []
        self.cmds.ls.side_effect = lambda *a, **k: self.selection if k.get("selection") else self.camera

    def ask(self, with_camera=True):
        with patch("mmd_tools.tools.time_editor_clips._choose_model", return_value=(True, "x")) as choose:
            result = tool._ask_target(self.cmds, "info", "Convert", with_camera)
        return result, choose

    @patch(RESOLVE, return_value="|b")
    @patch(MODELS, return_value=["|a", "|b"])
    def test_selected_model_is_default(self, models, resolve):
        self.camera = ["|cam"]
        _, choose = self.ask()
        self.assertEqual(choose.call_args.args[1:3], (["|a", "|b", None], "|b"))

    @patch(RESOLVE, return_value=None)
    @patch(MODELS, return_value=["|a"])
    def test_empty_selection_defaults_to_camera(self, models, resolve):
        self.camera = ["|cam"]
        self.assertEqual(self.ask()[1].call_args.args[2], None)
        self.selection = ["|ctrl"]  # a selection that is no model still defaults to a model
        self.assertEqual(self.ask()[1].call_args.args[2], "|a")
        self.assertEqual(self.ask(with_camera=False)[1].call_args.args[1], ["|a"])

    @patch(RESOLVE, return_value=None)
    @patch(MODELS, return_value=[])
    def test_empty_scene_warns(self, models, resolve):
        result, choose = self.ask()
        self.assertEqual(result, (False, None))
        choose.assert_not_called()
        self.cmds.warning.assert_called_once()

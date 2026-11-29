"""Time Editor tool registration and Maya menu command contracts."""
import unittest
from unittest.mock import MagicMock, patch

from mmd_tools.tools import time_editor_clips as tool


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

    @patch("mmd_tools.core.mmd_time_editor.import_vmd_clip")
    @patch("mmd_tools.core.vmd_data.VmdData.parse_file")
    @patch("mmd_tools.services.settings_service.SettingsService.build_vmd_import_options")
    @patch("mmd_tools.services.scene_model_service.SceneModelService.resolve_model_from_selection")
    def test_import_selected_model(self, resolve, options, parse, add):
        resolve.return_value = "|model"
        path = "表情.vmd"
        self.cmds.fileDialog2.return_value = [path]
        add.return_value = {"clip": "motion"}
        self.assertEqual(self.import_command(), add.return_value)
        options.assert_called_once_with("|model")
        parse.assert_called_once_with(path)
        add.assert_called_once_with("|model", parse.return_value, path, options.return_value)

    @patch("mmd_tools.core.mmd_time_editor.convert_scene_animation_to_clip")
    @patch("mmd_tools.services.scene_model_service.SceneModelService.resolve_model_from_selection")
    def test_convert_selection_or_camera(self, resolve, convert):
        convert.return_value = {"clip": "take"}
        for root in ("|model", None):
            resolve.return_value = root
            self.assertEqual(self.convert_command(), convert.return_value)
            convert.assert_called_with(root)
        self.cmds.fileDialog2.assert_not_called()

    @patch("mmd_tools.core.mmd_time_editor.convert_scene_animation_to_clip")
    @patch("mmd_tools.services.scene_model_service.SceneModelService.resolve_model_from_selection", return_value=None)
    def test_ambiguous_selection_does_not_fall_back_to_camera(self, resolve, convert):
        self.cmds.ls.return_value = ["|modelA|joint", "|modelB|joint"]
        self.assertIsNone(self.convert_command())
        convert.assert_not_called()
        self.cmds.warning.assert_called_once()

    @patch("mmd_tools.core.mmd_time_editor.convert_scene_animation_to_clip", side_effect=ValueError("No keys"))
    @patch("mmd_tools.services.scene_model_service.SceneModelService.resolve_model_from_selection", return_value=None)
    def test_error_is_reported(self, resolve, convert):
        self.assertIsNone(self.convert_command())
        self.cmds.warning.assert_called_once_with("Could not create Time Editor clip: No keys")

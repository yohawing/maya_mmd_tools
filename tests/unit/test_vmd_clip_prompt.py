"""Interactive routing must never silently switch models or bypass cancellation."""
import unittest
from unittest.mock import patch

from tests.common.maya_stub import install_headless_ui_stubs

install_headless_ui_stubs()

from mmd_tools.ui import vmd_clip_prompt as prompt  # noqa: E402


class TestClipPrompt(unittest.TestCase):
    def setUp(self):
        for name in ("cmds", "editor", "SceneModels", "VmdData", "_choose"):
            mock = patch.object(prompt, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.cmds.ls.side_effect = lambda *args, **kw: list(args) or ["interpolator"]
        self.cmds.optionVar.return_value = True
        self.editor.clip_options.side_effect = lambda options: {}
        self.targets = ["|a", "|b", "|c"]
        self.SceneModels.return_value.list_model_roots.return_value = self.targets
        self.editor.is_time_editor_driven.side_effect = lambda root: root != "|c"
        self.options = {"model_root": "|a", "pmx_path": "a.pmx"}

    def test_multiple_targets_always_prompt_even_with_auto(self):
        self._choose.return_value = True, "|b", False
        self.assertEqual(prompt.route_vmd("walk.vmd", self.options), "clip")
        self._choose.assert_called_once_with(self.targets, "|a", "walk.vmd")
        self.assertEqual(self.editor.import_vmd_clip.call_args.args, ("walk.vmd", "|b"))
        self.assertNotIn("pmx_path", self.options)

    def test_switch_to_direct_model(self):
        self._choose.return_value = True, "|c", False
        self.assertEqual(prompt.route_vmd("walk.vmd", self.options), "normal")
        self.assertEqual(self.options["model_root"], "|c")
        self.editor.import_vmd_clip.assert_not_called()

    def test_cancel_does_not_switch_or_import(self):
        self._choose.return_value = False, "|b", True
        self.assertEqual(prompt.route_vmd("walk.vmd", self.options), "cancel")
        self.assertEqual(self.options["model_root"], "|a")
        self.editor.import_vmd_clip.assert_not_called()
        self.cmds.optionVar.assert_not_called()

    def test_single_target_auto(self):
        self.targets[:] = ["|a"]
        self.assertEqual(prompt.route_vmd("walk.vmd", self.options), "clip")
        self._choose.assert_not_called()

    def test_no_clips_skips_parsing(self):
        self.cmds.ls.side_effect = None
        self.cmds.ls.return_value = []
        self.assertEqual(prompt.route_vmd("walk.vmd", self.options), "normal")
        self.VmdData.assert_not_called()

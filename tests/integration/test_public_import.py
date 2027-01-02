"""Maya checks for the import functions called from Python."""
from pathlib import Path
from unittest.mock import patch

from maya import cmds

from mmd_tools.control_rig import setup_mmd_control_rig
from mmd_tools.io import MMDImportException, export_vpd, import_model, import_vmd, import_vpd
from mmd_tools.physics import bake_physics_controls, build_physics_controls, read_rigid_bodies, set_physics_enabled
from mmd_tools.time_editor import import_vmd_clip
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "tests/data/yw_test_model.pmx"
MOTION = ROOT / "tests/data/yw_test_model_control_rig_bone_morph.vmd"


class TestPublicImport(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def _codes(self, result):
        return [item["code"] for item in result.warnings if isinstance(item, dict) and "code" in item]

    def test_physics_bake_also_bakes_the_motion(self):
        root = import_model(MODEL).model_root
        self.assertTrue(read_rigid_bodies(root))
        result = import_vmd(MOTION, root, bake_physics=True)
        self.assertTrue(result.diagnostics["vmd_converter"]["native_physics_bake"]["used"])
        self.assertNotIn("physics_bake_not_used", self._codes(result))

    def test_unused_physics_is_reported(self):
        with patch("mmd_tools.converters.vmd_converter.is_native_physics_available", return_value=False):
            root = import_model(MODEL).model_root
            result = import_vmd(MOTION, root, bake_physics=True)
            self.assertIn("physics_bake_not_used", self._codes(result))
            message = next(item["message"] for item in result.warnings if item.get("code") == "physics_bake_not_used")
            self.assertIn("feature_flags_unavailable", message)
            self.assertNotIn("physics_bake_not_used", self._codes(import_vmd(MOTION, root, bake_motion=True)))
            bare = import_model(MODEL, import_physics=False).model_root
            self.assertNotIn("physics_bake_not_used", self._codes(import_vmd(MOTION, bare, bake_physics=True)))

    def test_path_objects(self):
        root = import_model(MODEL, import_physics=False).model_root
        pose = Path(self.get_temp_filename("pose.vpd"))
        export_vpd(pose, root)
        self.assertGreater(import_vpd(pose, root), 0)
        cmds.file(new=True, force=True)
        root = import_model(MODEL, import_physics=False).model_root
        self.assertGreater(import_vmd_clip(MOTION, root, start=0).target_count, 0)
        for call in (lambda: import_model(MOTION), lambda: import_vmd(MODEL), lambda: import_vpd(MODEL, root)):
            with self.assertRaises(MMDImportException):
                call()

    def test_physics_controls_bake_the_playback_range(self):
        root = import_model(MODEL).model_root
        setup_mmd_control_rig(root)
        set_physics_enabled(root, True)
        build_physics_controls(root)
        cmds.playbackOptions(minTime=1, maxTime=4)
        bake_physics_controls(root)
        frames = {
            frame
            for curve in cmds.ls(type="animCurve")
            for frame in cmds.keyframe(curve, query=True) or []
        }
        self.assertEqual((min(frames), max(frames)), (1, 4))

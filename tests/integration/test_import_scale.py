"""The scale a model was imported at is kept and used for its motion."""

import math
from pathlib import Path

from maya import cmds

from mmd_tools.core.vmd_data import VmdData
from mmd_tools.io import ExportRequest, Exporter, import_model, import_vmd
from mmd_tools.physics import read_rigid_bodies, set_physics_enabled
from mmd_tools.scene import SceneModels
from mmd_tools.services.settings_service import SettingsService
from mmd_tools.time_editor import import_vmd_clip
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = str(ROOT / "tests/data/yw_test_model.pmx")
MOTION = str(ROOT / "tests/data/yw_test_model_control_rig_bone_morph.vmd")
CAMERA = str(ROOT / "tests/data/test_camera_light.vmd")
FOOT = "左足ＩＫ"


class TestImportScale(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def _import(self, **options):
        return import_model(MODEL, import_physics=False, **options).model_root

    def _moving_keys(self):
        """Return the VMD keys that move the foot IK bone."""
        frames = [frame for frame in VmdData().parse_file(MOTION).bone_frames if frame.bone_name == FOOT]
        moving = [frame for frame in frames if any(frame.position)]
        self.assertTrue(moving)
        return moving

    def _assert_foot_moves(self, root, rest, scale):
        joint = SceneModels().get_joints(root)[FOOT]
        for key in self._moving_keys():
            cmds.currentTime(key.frame_number)
            for axis, sign in enumerate((1, 1, -1)):
                moved = cmds.getAttr(f"{joint}.translate{'XYZ'[axis]}") - rest[axis]
                self.assertAlmostEqual(moved, key.position[axis] * sign * scale, places=3)

    def test_scale_is_stored(self):
        root = self._import(scale=0.1)
        self.assertEqual(cmds.getAttr(f"{root}.mmd_import_scale"), 0.1)
        self.assertEqual(cmds.getAttr(f"{root}.mmd_import_scale", type=True), "double")
        self.assertEqual(cmds.getAttr(f"{self._import()}.mmd_import_scale"), 1.0)

    def test_motion_read_by_the_editor_uses_the_scale_of_its_model(self):
        root = self._import(scale=0.5)
        rest = cmds.getAttr(f"{SceneModels().get_joints(root)[FOOT]}.translate")[0]
        import_vmd(MOTION, **SettingsService({}).build_vmd_import_options(root))
        self._assert_foot_moves(root, rest, 0.5)

    def test_motion_uses_the_scale_of_its_model_and_exports_back(self):
        root = self._import(scale=0.1)
        other = self._import(scale=2.0)
        joints = {model: SceneModels().get_joints(model)[FOOT] for model in (root, other)}
        rest = {model: cmds.getAttr(f"{joint}.translate")[0] for model, joint in joints.items()}
        import_vmd(MOTION, root)
        self._assert_foot_moves(root, rest[root], 0.1)
        import_vmd(MOTION, other, motion_scale=1.0)
        self._assert_foot_moves(other, rest[other], 1.0)

        out = self.get_temp_filename("out.vmd")
        result = Exporter().export(ExportRequest(out, root), acknowledge_warnings=True)
        self.assertTrue(result.succeeded, result.issues)
        written = {
            frame.frame_number: frame.position
            for frame in VmdData().parse_file(out).bone_frames
            if frame.bone_name == FOOT
        }
        for key in self._moving_keys():
            for value, expected in zip(written[key.frame_number], key.position):
                self.assertAlmostEqual(value, expected, places=3)

    def _sway(self, scale, **options):
        """Return the original-size positions of the bones that physics moves, for each frame."""
        cmds.file(new=True, force=True)
        root = import_model(MODEL, scale=scale).model_root
        import_vmd(MOTION, root, **options)
        set_physics_enabled(root, not options)
        bodies = read_rigid_bodies(root)
        joints = [body.related_bone_node for body in bodies if body.physics_mode and body.related_bone_node]
        frames = []
        for frame in range(31):
            cmds.currentTime(frame)
            frames.append(
                [[value / scale for value in cmds.xform(j, query=True, worldSpace=True, translation=True)] for j in joints]
            )
        return frames

    def test_physics_sways_the_same_at_any_scale(self):
        for options in ({}, {"bake_physics": True}, {"bake_physics": True, "reduce_bake_keys": True}):
            with self.subTest(**options):
                original = self._sway(1.0, **options)
                self.assertGreater(max(map(math.dist, original[-1], original[0])), 0.5)
                for expected, actual in zip(original, self._sway(0.1, **options)):
                    self.assertLess(max(map(math.dist, expected, actual)), 0.05)

    def test_camera_exports_back(self):
        for scale in (None, 0.1):
            with self.subTest(scale=scale):
                cmds.file(new=True, force=True)
                import_vmd(CAMERA, motion_scale=scale)
                self._assert_camera_exports_back()

    def _assert_camera_exports_back(self):
        out = self.get_temp_filename("camera.vmd")
        request = ExportRequest(out, require_model=False, export_target="camera", export_strategy="preserve_keys")
        self.assertTrue(Exporter().export(request).succeeded)
        written, source = (VmdData().parse_file(path).camera_frames for path in (out, CAMERA))
        self.assertEqual(len(written), len(source))
        for actual, expected in zip(written, source):
            for value, source_value in zip(
                (actual.distance, *actual.position), (expected.distance, *expected.position)
            ):
                self.assertAlmostEqual(value, source_value, places=3)

    def test_clip_uses_the_scale_of_its_model(self):
        root = self._import(scale=0.1)
        rest = cmds.getAttr(f"{SceneModels().get_joints(root)[FOOT]}.translate")[0]
        import_vmd_clip(MOTION, root, start=0)
        self._assert_foot_moves(root, rest, 0.1)

    def test_scale_without_a_model_follows_the_scene(self):
        scene = SceneModels()
        self.assertEqual(scene.get_motion_scale(), 1.0)
        first = self._import(scale=0.5)
        self._import(scale=0.5)
        self.assertEqual(scene.get_motion_scale(), 0.5)
        cmds.deleteAttr(f"{first}.mmd_import_scale")
        self.assertEqual(scene.get_motion_scale(first), 1.0)
        self.assertEqual(scene.get_motion_scale(), 1.0)

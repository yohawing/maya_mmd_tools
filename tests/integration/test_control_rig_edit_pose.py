"""Entering EDIT must not change a motion that is keyed on the MMD joints."""
import tempfile
from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig, read_mmd_control_rig_metadata
from mmd_tools.core.mmd_control_rig_motion import (
    enter_mmd_control_rig_edit,
    restore_and_remove_mmd_control_rig,
    restore_mmd_control_rig_attached,
)
from mmd_tools.core.mmd_control_rig_range import bake_rig_range
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
KEYS = ((1, (20, -35, 15)), (10, (70, 30, -50)), (20, (-10, 5, 40)))


class TestControlRigEditPose(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def test_joint_keys_keep_their_pose(self):
        from mmd_tools.io.mmd_importer import import_mmd_file

        # Euler curves are resampled per whole frame, so subframes are only checked for Slerp.
        for interpolation, frames in (("quaternionSlerp", (1, 3.5, 7, 10, 14, 20)), ("none", (1, 4, 7, 10, 14, 20))):
            with self.subTest(interpolation=interpolation):
                cmds.file(new=True, force=True)
                root = import_mmd_file(str(ROOT / "tests/data/mmt_test_model.pmx"), options={
                    "setup_rig": True, "setup_bone_orientation": True, "import_physics": False,
                })
                build_mmd_control_rig(root)
                bindings = read_mmd_control_rig_metadata(root)["bindings"]
                joints = [cmds.ls(bindings[role]["jointUuid"], long=True)[0]
                          for role in ("upper_body", "left_arm", "left_elbow", "right_arm", "right_elbow",
                                       "left_foot_ik")]
                for index, joint in enumerate(joints):
                    for frame, angles in KEYS:
                        for axis, value in zip("XYZ", angles):
                            cmds.setKeyframe(joint, attribute="rotate" + axis, time=frame, value=value / (index + 1))
                    cmds.rotationInterpolation(*[f"{joint}.rotate{axis}" for axis in "XYZ"], convert=interpolation)
                    if interpolation == "quaternionSlerp":
                        self._ease_like_vmd(joint)

                expected = self._poses(joints, frames)
                user = cmds.createNode("animCurveTA")
                cmds.setKeyframe(user, time=1, value=13)
                curves = set(cmds.ls(type="animCurve"))
                original_ids = set(cmds.ls(list(curves), uuid=True))
                enter_mmd_control_rig_edit(root)
                self._assert_poses(joints, expected)
                # The controllers now own the motion; handing it back keeps it as well.
                restore_mmd_control_rig_attached(root)
                self._assert_poses(joints, expected)
                rows = read_mmd_control_rig_metadata(root)["curveRepresentations"]
                copies = {row["controlRef"]["nodeUuid"] for row in rows if row.get("controlRef")}
                self.assertTrue(restore_and_remove_mmd_control_rig(root))
                self._assert_poses(joints, expected)
                self.assertEqual(cmds.keyframe(user, query=True, valueChange=True), [13.0])
                remaining = set(cmds.ls(cmds.ls(type="animCurve"), uuid=True))
                self.assertLessEqual(original_ids, remaining)
                self.assertFalse(copies & remaining, cmds.ls(list(copies & remaining)))
                self.assertEqual(self._undriven(set(cmds.ls(type="animCurve")) - curves), [])

    def test_motion_survives_reopening_the_scene_between_setup_and_removal(self):
        """Maya saves wrong values for linked rotation curves that drive nothing."""
        from mmd_tools.io.mmd_importer import import_mmd_file

        root = import_mmd_file(str(ROOT / "tests/data/mmt_test_model.pmx"), options={
            "setup_rig": True, "setup_bone_orientation": True, "import_physics": False,
        })
        build_mmd_control_rig(root)
        joint = cmds.ls(read_mmd_control_rig_metadata(root)["bindings"]["right_elbow"]["jointUuid"], long=True)[0]
        for frame, angles in KEYS:
            for axis, value in zip("XYZ", angles):
                cmds.setKeyframe(joint, attribute="rotate" + axis, time=frame, value=value)
        cmds.rotationInterpolation(*[f"{joint}.rotate{axis}" for axis in "XYZ"], convert="quaternionSlerp")
        expected = self._poses([joint], (1, 7, 14, 20))

        def reopen():
            path = str(Path(folder) / "rig.ma")
            cmds.file(rename=path)
            cmds.file(save=True, type="mayaAscii", force=True)
            cmds.file(new=True, force=True)
            cmds.file(path, open=True, force=True)

        with tempfile.TemporaryDirectory() as folder:
            for index, change in enumerate((
                enter_mmd_control_rig_edit, restore_mmd_control_rig_attached, enter_mmd_control_rig_edit,
                lambda root: bake_rig_range(root, to_control=False, frame_range=(1, 20), cmds_module=cmds),
                enter_mmd_control_rig_edit, restore_and_remove_mmd_control_rig,
            )):
                with self.subTest(step=index):
                    change(root)
                    self._assert_poses([joint], expected)
                    reopen()
                    self._assert_poses([joint], expected)
            cmds.file(new=True, force=True)

    @staticmethod
    def _undriven(curves):
        return [curve for curve in curves
                if not cmds.listConnections(f"{curve}.output", source=False, destination=True)]

    @staticmethod
    def _ease_like_vmd(joint):
        from mmd_tools.converters.vmd_rotation_time_curve import apply_vmd_rotation_time_curve

        easing = {"rotation": (.2, .05, .8, .4)}
        apply_vmd_rotation_time_curve(
            [{"frame_number": frame, "interpolation": easing} for frame, _ in KEYS],
            [f"{joint}.rotate{axis}" for axis in "XYZ"], "bone",
        )

    @staticmethod
    def _poses(joints, frames):
        poses = {}
        for frame in frames:
            cmds.currentTime(frame, update=True)
            poses[frame] = [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in joints]
        return poses

    def _assert_poses(self, joints, expected):
        actual = self._poses(joints, list(expected))
        for frame, matrices in expected.items():
            for joint, before, after in zip(joints, matrices, actual[frame]):
                delta = max(abs(a - b) for a, b in zip(before, after))
                self.assertLess(delta, 1e-3, f"{joint} frame {frame}")

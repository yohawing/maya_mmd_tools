"""Maya checks for explicit bake intervals and combined limb transactions."""
from maya import cmds

from mmd_tools.core.mmd_control_rig_arm_bake import ArmBakeKeyConflict
from mmd_tools.core.mmd_control_rig_arm_ik import disable_arm_ik, enable_arm_ik, inspect_arm_ik
from mmd_tools.core.mmd_control_rig_builder import read_mmd_control_rig_metadata
from mmd_tools.core.mmd_control_rig_range import bake_limbs, bake_rig_range
from tests.common.maya_test_base import MayaTestBase
from tests.integration.test_control_rig_arm_ik import ROOT, arm_pose, create_arm_case, pose_delta
from tests.integration.test_pose_layers import curve_snapshot


class TestRigBakeRange(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def test_multi_arm_bake_and_inverse_undo(self):
        root, controls, joints = create_arm_case()
        options = dict(frame_range=(3, 7), cmds_module=cmds)
        sides = ("left_arm", "right_arm")
        bake_limbs(root, sides, to_ik=True, **options)
        for side in ("left", "right"):
            self.assertTrue(inspect_arm_ik(root, side)["active"])
        cmds.undo()
        for side in ("left", "right"):
            self.assertFalse(inspect_arm_ik(root, side)["active"])
        cmds.redo()
        target = inspect_arm_ik(root, "right")["target"]
        cmds.setKeyframe(target + ".translateY", time=5, value=cmds.getAttr(target + ".translateY") + 0.15)
        expected = {}
        for t in range(3, 8):
            cmds.currentTime(t, update=True)
            expected[t] = arm_pose(joints)
        bake_limbs(root, sides, to_ik=False, **options)
        self.assertIn("Bake IK to FK", cmds.undoInfo(q=True, undoName=True))
        cmds.undo()
        for side in ("left", "right"):
            self.assertTrue(inspect_arm_ik(root, side)["active"])
        cmds.redo()
        self.assertEqual(cmds.keyframe(controls[1] + ".rotateZ", q=True, timeChange=True), [1, 3, 4, 5, 6, 7, 10])
        for t in expected:
            cmds.currentTime(t, update=True)
            self.assertLess(pose_delta(expected[t], arm_pose(joints)), 1e-4)

    def test_later_conflict_rolls_back_both_sides(self):
        root, _, _ = create_arm_case()
        target = enable_arm_ik(root, "right")["target"]
        cmds.setKeyframe(target + ".translateY", time=5)
        disable_arm_ik(root, "right")
        before = curve_snapshot()
        with self.assertRaises(ArmBakeKeyConflict):
            bake_limbs(root, ("left_arm", "right_arm"), to_ik=True, frame_range=(3, 7), cmds_module=cmds)
        self.assertFalse(inspect_arm_ik(root, "left")["active"])
        self.assertEqual(before, curve_snapshot())

    def test_rig_both_directions_use_range_and_keep_outer_keys(self):
        root, controls, joints = create_arm_case()
        plug = controls[1] + ".rotateZ"
        cmds.currentTime(5, update=True)
        expected = arm_pose(joints)
        meta = read_mmd_control_rig_metadata(root)
        target = next(row["target"] for row in meta["journal"]["channels"]
                      if cmds.ls(row["control"].split(".")[0], long=True)[0] == controls[1]
                      and row["control"].endswith(".rotateZ"))
        result = bake_rig_range(root, to_control=False, frame_range=(3, 7), cmds_module=cmds)
        self.assertEqual(result["state"], "BAKED")
        self.assertEqual(cmds.keyframe(target, q=True, timeChange=True), [3, 4, 5, 6, 7])
        cmds.currentTime(5, update=True)
        self.assertLess(pose_delta(expected, arm_pose(joints)), 1e-4)
        cmds.setKeyframe(target, time=5, value=cmds.getAttr(target) + 12)
        cmds.currentTime(5, update=True)
        edited = arm_pose(joints)
        bake_rig_range(root, to_control=True, frame_range=(4, 6), cmds_module=cmds)
        self.assertEqual(cmds.keyframe(plug, q=True, timeChange=True), [1, 4, 5, 6, 10])
        self.assertLess(pose_delta(edited, arm_pose(joints)), 1e-4)
        cmds.undo()
        self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "BAKED")

    def test_translation_round_trip_preserves_outer_samples_and_existing_mmd_keys(self):
        root, _, _ = create_arm_case()
        meta = read_mmd_control_rig_metadata(root)
        ctrl = cmds.ls(meta["controls"]["center"], long=True)[0] + ".translateX"
        for t, x in [(1, 8), (10, 16), (20, -2)]:
            cmds.setKeyframe(ctrl, time=t, value=x)
        outer = {t: cmds.getAttr(ctrl, time=t) for t in (1, 3, 8, 10, 20)}
        options = dict(frame_range=(4, 7), cmds_module=cmds)
        bake_rig_range(root, to_control=False, **options)
        meta = bake_rig_range(root, to_control=True, **options)
        for t, x in outer.items():
            self.assertAlmostEqual(cmds.getAttr(ctrl, time=t), x, places=5)
        target = next(row["target"] for row in meta["journal"]["channels"]
                      if row["control"].endswith(".translateX")
                      and cmds.ls(row["control"].split(".")[0], long=True)[0] == ctrl.split(".")[0])
        bake_rig_range(root, to_control=False, frame_range=(5, 6), cmds_module=cmds)
        self.assertEqual(cmds.keyframe(target, query=True, timeChange=True), [4, 5, 6, 7])

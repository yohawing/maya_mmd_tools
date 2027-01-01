"""Maya checks for morph weights, poses and leg IK called from Python."""
import json
from pathlib import Path

from maya import cmds

from mmd_tools.core.leg_ik import inspect_leg_ik, resolve_leg_ik_switches, set_leg_ik_enabled
from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig, read_mmd_control_rig_metadata
from mmd_tools.core.mmd_control_rig_motion import activate_mmd_control_rig
from mmd_tools.core.morph_weights import get_morph_weight_plugs, reset_morph_weights
from mmd_tools.core.pose import NoPoseTargetError, copy_pose, mirror_pose, paste_pose, reset_pose
from mmd_tools.io import import_model, import_vmd
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]


class TestPublicPose(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        cmds.undoInfo(state=True)
        self._load("yw_test_model_control_rig_bone_morph.pmx")

    def _load(self, name, **options):
        cmds.file(new=True, force=True)
        self.root = import_model(str(ROOT / "tests/data" / name), **options).model_root
        self.joints = {
            cmds.getAttr(f"{joint}.mmd_bone_name"): joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
        }

    def _build_control_rig(self):
        build_mmd_control_rig(self.root)
        activate_mmd_control_rig(self.root)
        controls = read_mmd_control_rig_metadata(self.root)["controls"]
        return {role: cmds.ls(uuid, long=True)[0] for role, uuid in controls.items()}

    def _arms(self, control_rig):
        """Return the left and right arm that hold the pose."""
        if control_rig:
            controls = self._build_control_rig()
            return controls["left_arm"], controls["right_arm"]
        return self.joints["左腕"], self.joints["右腕"]

    def _assert_rotation(self, node, expected):
        for actual, value in zip(cmds.getAttr(f"{node}.rotate")[0], expected):
            self.assertAlmostEqual(actual, value, places=4)

    def test_morph_weight_plugs_drive_the_model(self):
        self._load("test_morph_model.pmx")
        blend_shape = cmds.ls(type="blendShape")[0]
        names = json.loads(cmds.getAttr(f"{blend_shape}.mmd_blendshape_morph_names_json"))
        weight, entry = next(iter(names.items()))
        (plug,) = get_morph_weight_plugs(self.root, entry["name"])
        self.assertIn(".inputWeight[", plug)
        cmds.setAttr(plug, 0.5)
        self.assertAlmostEqual(cmds.getAttr(f"{blend_shape}.weight[{weight}]"), 0.5)
        self.assertEqual((reset_morph_weights(self.root), cmds.getAttr(plug)), (1, 0.0))

        # Without a controller the morph's own targets hold the weight.
        cmds.delete(plug.split(".")[0])
        plugs = get_morph_weight_plugs(self.root, entry["name"])
        self.assertIn(f"{blend_shape}.weight[{weight}]", plugs)
        with self.assertRaises(ValueError):
            get_morph_weight_plugs(self.root, "missing")

    def test_paste_pose_on_a_leg_that_imported_ik_drives(self):
        self._load("mmt_test_model.pmx", import_physics=False)
        import_vmd(str(ROOT / "tests/data/mmt_test_model_test_motion.vmd"), model_root=self.root)
        leg = self.joints["右足"]
        cmds.currentTime(1)
        pose = copy_pose(self.root, [leg])
        cmds.currentTime(30)
        self.assertEqual(paste_pose(self.root, pose), 1)
        pasted = copy_pose(self.root, [leg])
        for actual, expected in zip(pasted[leg].authoring.values, pose[leg].authoring.values):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_copy_and_paste_pose(self):
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                self._load("yw_test_model_control_rig_bone_morph.pmx")
                left, _right = self._arms(control_rig)
                cmds.setAttr(f"{left}.rotate", 10, 20, 30)
                pose = copy_pose(self.root, [left, self.root])
                self.assertEqual(list(pose), [left])
                cmds.setAttr(f"{left}.rotate", 0, 0, 0)

                self.assertEqual(paste_pose(self.root, pose), 1)
                self._assert_rotation(left, (10, 20, 30))
                self.assertTrue(cmds.keyframe(f"{left}.rotateX", query=True))
                cmds.undo()
                self._assert_rotation(left, (0, 0, 0))
                self.assertFalse(cmds.keyframe(f"{left}.rotateX", query=True))
        with self.assertRaises(NoPoseTargetError):
            copy_pose(self.root, [self.root])

    def test_reset_pose(self):
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                self._load("yw_test_model_control_rig_bone_morph.pmx")
                left, right = self._arms(control_rig)
                for node in (left, right):
                    cmds.setAttr(f"{node}.rotate", 10, 20, 30)

                self.assertEqual(reset_pose(self.root, [left]), 1)
                self._assert_rotation(left, (0, 0, 0))
                self._assert_rotation(right, (10, 20, 30))
                cmds.undo()
                self._assert_rotation(left, (10, 20, 30))
                self.assertEqual(reset_pose(self.root), 2)
                self._assert_rotation(right, (0, 0, 0))
                cmds.undo()
                self._assert_rotation(left, (10, 20, 30))
                self._assert_rotation(right, (10, 20, 30))
                with self.assertRaises(NoPoseTargetError):
                    reset_pose(self.root, [])

    def test_mirror_pose(self):
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                self._load("yw_test_model_control_rig_bone_morph.pmx")
                left, right = self._arms(control_rig)
                cmds.setAttr(f"{left}.rotate", 10, 20, 30)

                self.assertEqual(mirror_pose(self.root, [left]), 1)
                self._assert_rotation(right, (10, -20, -30))
                cmds.undo()
                self._assert_rotation(right, (0, 0, 0))
                self._assert_rotation(left, (10, 20, 30))
                with self.assertRaises(ValueError):
                    mirror_pose(self.root, [self.root])

    def test_leg_ik(self):
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                self._load("yw_test_model_control_rig_bone_morph.pmx")
                if control_rig:
                    self._build_control_rig()
                switches = resolve_leg_ik_switches(self.root)
                foot, toe = switches.foot["left"], switches.toe["left"]
                self.assertTrue(foot.endswith(".ikEnabled" if control_rig else ".enabled"))
                self.assertEqual(inspect_leg_ik(self.root), {"left": True, "right": True})

                # Only a switch that already has keys is keyed.
                cmds.setKeyframe(foot, time=1)
                cmds.currentTime(5)
                set_leg_ik_enabled(self.root, "left", False)
                self.assertEqual(inspect_leg_ik(self.root), {"left": False, "right": True})
                self.assertFalse(cmds.getAttr(toe))
                self.assertEqual(cmds.keyframe(foot, query=True, timeChange=True), [1, 5])
                self.assertFalse(cmds.keyframe(toe, query=True))
                cmds.undo()
                self.assertEqual(inspect_leg_ik(self.root), {"left": True, "right": True})
                self.assertTrue(cmds.getAttr(toe))
                self.assertEqual(cmds.keyframe(foot, query=True, timeChange=True), [1])

                # A refused switch leaves the whole leg as it was.
                cmds.setAttr(toe, lock=True)
                with self.assertRaises(RuntimeError):
                    set_leg_ik_enabled(self.root, "left", False)
                self.assertTrue(inspect_leg_ik(self.root)["left"])
                self.assertEqual(cmds.keyframe(foot, query=True, timeChange=True), [1])
                with self.assertRaises(ValueError):
                    set_leg_ik_enabled(self.root, "center", False)

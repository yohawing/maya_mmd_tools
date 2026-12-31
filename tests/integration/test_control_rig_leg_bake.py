"""Maya regressions for transferring keyed leg motion between FK and MMD IK."""
from pathlib import Path
from types import SimpleNamespace

from maya import cmds

from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.core.mmd_control_rig_arm_bake import ArmBakeKeyConflict
from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig, read_mmd_control_rig_metadata
from mmd_tools.core.mmd_control_rig_leg_bake import bake_leg_fk_to_ik, bake_leg_ik_to_fk
from mmd_tools.core.mmd_control_rig_motion import enter_mmd_control_rig_edit
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase
from tests.integration.test_pose_layers import curve_snapshot

ROOT = Path(__file__).resolve().parents[2]


def _leg_case(side, *, ik):
    root = import_mmd_file(str(ROOT / "tests/data/mmt_test_model.pmx"), options={
        "setup_rig": True, "setup_bone_orientation": True, "import_physics": False, "use_namespace": True,
    })
    rig = build_mmd_control_rig(root)
    enter_mmd_control_rig_edit(root)
    controls = {role.removeprefix(side + "_"): node for role, node in rig.controls.items()
                if role.startswith(side + "_")}
    names = {cmds.getAttr(j + ".mmd_bone_name"): j for j in
             cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)}
    prefix = "左" if side == "left" else "右"
    joints = [names[prefix + name] for name in ("足", "ひざ", "足首", "つま先")]
    for role in ("foot_ik", "toe_ik"):
        cmds.setAttr(controls[role] + ".ikEnabled", ik)
    channels = (
        (("foot_ik", "translateY", 0.3, 1.0), ("foot_ik", "translateZ", -0.2, 0.3))
        if ik else (("leg", "rotateX", -10, -30), ("knee", "rotateX", 25, 50))
    )
    for role, channel, start, end in channels:
        cmds.setKeyframe(controls[role], attribute=channel, time=1, value=start)
        cmds.setKeyframe(controls[role], attribute=channel, time=7, value=end)
    cmds.currentTime(4, update=True)
    return root, controls, joints


def _key_switches(controls, enabled):
    for role in ("foot_ik", "toe_ik"):
        for time in (0, 10):
            cmds.setKeyframe(controls[role] + ".ikEnabled", time=time, value=enabled, outTangentType="step")


def _pose(joints):
    return [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in joints]


def _motion(joints):
    poses = {}
    for frame in range(1, 8):
        cmds.currentTime(frame, update=True)
        poses[frame] = _pose(joints)
    cmds.currentTime(4, update=True)
    return poses


class TestControlRigLegBake(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def _assert_motion(self, joints, poses):
        for frame, expected in poses.items():
            cmds.currentTime(frame, update=True)
            for joint, before, after in zip(joints, expected, _pose(joints)):
                delta = max(abs(a - b) for a, b in zip(before, after))
                self.assertLess(delta, 1e-4, f"{joint} at frame {frame}")

    def test_leg_fk_to_ik_dense_targets_undo_and_edit(self):
        root, controls, joints = _leg_case("left", ik=False)
        poses = _motion(joints)
        curves = curve_snapshot()

        result = bake_leg_fk_to_ik(root, "left", frame_range=(1, 7), cmds_module=cmds)
        self.assertEqual(result["frameRange"], (1, 7))
        self.assertEqual(result["sampleCount"], 7)
        self.assertEqual(cmds.currentTime(query=True), 4)
        cmds.undo()
        self.assertEqual(curves, curve_snapshot())
        for role in ("foot_ik", "toe_ik"):
            self.assertFalse(cmds.getAttr(controls[role] + ".ikEnabled"))
        cmds.redo()
        restored = curve_snapshot()
        for name, curve in curves.items():
            self.assertEqual(restored[name], curve)
        for role in ("foot_ik", "toe_ik"):
            self.assertTrue(cmds.getAttr(controls[role] + ".ikEnabled"))
            for axis in "XYZ":
                plug = controls[role] + ".translate" + axis
                self.assertEqual(cmds.keyframe(plug, query=True, time=(1, 7), timeChange=True), list(poses))
        self._assert_motion(joints, poses)
        cmds.currentTime(4, update=True)
        plug = controls["foot_ik"] + ".translateY"
        cmds.setKeyframe(plug, time=4, value=cmds.getAttr(plug) + 0.2)
        cmds.currentTime(4, update=True)
        self.assertGreater(abs(_pose(joints)[2][13] - poses[4][2][13]), 0.05)

    def test_leg_fk_to_ik_preserves_outside_keys_and_rejects_collisions(self):
        root, controls, joints = _leg_case("right", ik=False)

        _key_switches(controls, False)
        # An animated IK parent changes the destination's local translation.
        parent = controls["foot_ik_parent"]
        cmds.setKeyframe(parent, attribute="rotateY", time=1, value=5)
        cmds.setKeyframe(parent, attribute="rotateY", time=7, value=17)
        plug = controls["foot_ik"] + ".translateX"
        cmds.setKeyframe(plug, time=10, value=1.25)
        poses = _motion(joints)
        cmds.setKeyframe(plug, time=4, value=0.5)
        before = curve_snapshot()
        with self.assertRaises(ArmBakeKeyConflict):
            bake_leg_fk_to_ik(root, "right", frame_range=(1, 7), cmds_module=cmds)
        self.assertEqual(curve_snapshot(), before)
        self.assertFalse(cmds.getAttr(controls["foot_ik"] + ".ikEnabled"))
        cmds.cutKey(plug, time=(4, 4), clear=True)
        bake_leg_fk_to_ik(root, "right", frame_range=(1, 7), cmds_module=cmds)
        self.assertEqual(cmds.keyframe(plug, query=True, time=(10, 10), valueChange=True), [1.25])
        self._assert_motion(joints, poses)
        for role in ("foot_ik", "toe_ik"):
            for time in (0, 8, 10):
                self.assertFalse(cmds.getAttr(controls[role] + ".ikEnabled", time=time))

    def test_leg_ik_to_fk_after_vmd_import_keeps_tilted_leg_basis(self):
        """VMD rotation routes key the legs in bone space, without a live basis converter."""
        root = import_mmd_file(str(ROOT / "tests/data/mmt_test_model.pmx"), options={
            "setup_rig": True, "setup_bone_orientation": False, "import_physics": False, "use_namespace": True,
        })
        import_mmd_file(str(ROOT / "tests/data/mmt_test_model_test_motion.vmd"), options={
            "target_model": root, "use_animation_layers": False,
        })
        names = {cmds.getAttr(j + ".mmd_bone_name"): j for j in
                 cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)}
        # The fixture's legs have no usable tail; most models point it at the knee.
        for name in ("右足", "右ひざ"):
            cmds.setAttr(names[name] + ".mmd_bone_offset", 0, -1, 1)
        rig = build_mmd_control_rig(root)
        enter_mmd_control_rig_edit(root)
        metadata = read_mmd_control_rig_metadata(root)
        self.assertLess(metadata["authoringBases"]["right_leg"]["quaternion"][3], 0.99)
        foot = rig.controls["right_foot_ik"]
        for time, value in ((1, 0.3), (7, 1.5)):
            cmds.setKeyframe(foot + ".translateY", time=time, value=value)
            cmds.setKeyframe(foot + ".translateX", time=time, value=value)
        joints = [names[name] for name in ("右足", "右ひざ", "右足首", "右つま先")]
        poses = _motion(joints)
        bake_leg_ik_to_fk(root, "right", frame_range=(1, 7), cmds_module=cmds)
        self._assert_motion(joints, poses)

    def test_layerless_vmd_ik_states_reach_the_rig(self):
        """The rig drives the solvers, so layerless IK states are keyed on its controls."""
        root, controls, _joints = _leg_case("left", ik=True)
        names = ("左足ＩＫ", "左つま先ＩＫ")
        converter = VmdConverter()
        converter.use_animation_layers = False
        solvers = converter._collect_ik_nodes_by_bone_name(target_model=root)
        # The second motion has to replace the keys of the first one.
        for states in (((0, False), (10, True)), ((0, True), (10, False))):
            frames = [
                SimpleNamespace(frame_number=frame, ik_states=[(name, enabled) for name in names])
                for frame, enabled in states
            ]
            converter._apply_ik_enabled_animation(
                SimpleNamespace(ik_show_hide_frames=frames, bone_frames=[]), target_model=root
            )
            for frame, enabled in states:
                cmds.currentTime(converter.vmd_frame_to_maya_time(frame), update=True)
                for role, name in zip(("foot_ik", "toe_ik"), names):
                    self.assertEqual(cmds.getAttr(controls[role] + ".ikEnabled"), enabled)
                    self.assertEqual(cmds.getAttr(solvers[name] + ".enabled"), enabled)

    def test_leg_ik_to_fk_preserves_solved_motion(self):
        root, controls, joints = _leg_case("right", ik=True)
        _key_switches(controls, True)
        leg_x = controls["leg"] + ".rotateX"
        cmds.setKeyframe(leg_x, time=4, value=-3)
        cmds.setKeyframe(leg_x, time=10, value=7)
        poses = _motion(joints)
        curves = curve_snapshot()
        self.assertGreater(abs(poses[1][2][13] - poses[7][2][13]), 0.1)

        bake_leg_ik_to_fk(root, "right", frame_range=(1, 7), cmds_module=cmds)
        self.assertEqual(cmds.currentTime(query=True), 4)
        cmds.undo()
        self.assertEqual(curve_snapshot(), curves)
        cmds.redo()
        for role in ("foot_ik", "toe_ik"):
            self.assertFalse(cmds.getAttr(controls[role] + ".ikEnabled"))
        for role in ("leg", "knee"):
            for axis in "XYZ":
                plug = controls[role] + ".rotate" + axis
                self.assertEqual(cmds.keyframe(plug, query=True, time=(1, 7), timeChange=True), list(poses))
        self._assert_motion(joints, poses)
        self.assertEqual(cmds.keyframe(leg_x, query=True, time=(10, 10), valueChange=True), [7])
        for role in ("foot_ik", "toe_ik"):
            for time in (0, 8, 10):
                self.assertTrue(cmds.getAttr(controls[role] + ".ikEnabled", time=time))

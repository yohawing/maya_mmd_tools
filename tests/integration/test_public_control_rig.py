"""Maya checks for the Control Rig lifecycle called from Python."""
from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_control_rig_builder import inspect_mmd_control_rig, read_control_joints
from mmd_tools.core.mmd_control_rig_motion import (
    bake_mmd_control_rig,
    restore_and_remove_mmd_control_rig,
    restore_mmd_control_rig,
    setup_mmd_control_rig,
)
from mmd_tools.core.mmd_time_editor import clip_import_blocker, import_vmd_clip, is_time_editor_driven
from mmd_tools.core.physics_controls import (
    build_physics_controls,
    inspect_physics_controls,
    rename_group,
    set_group_visibility,
)
from mmd_tools.io import import_model, import_vmd
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "tests/data/yw_test_model_control_rig_bone_morph.pmx"
MOTION = ROOT / "tests/data/yw_test_model_control_rig_vmd.vmd"


class TestPublicControlRig(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        self.root = import_model(str(MODEL)).model_root

    def test_setup_restore_and_remove(self):
        self.assertIsNone(inspect_mmd_control_rig(self.root))
        rig = setup_mmd_control_rig(self.root)
        self.assertEqual((rig.model_root, rig.state), (self.root, "EDIT"))
        self.assertTrue(all(cmds.objExists(node) for node in rig.controls.values()))
        self.assertEqual((setup_mmd_control_rig(self.root), rig.owner), (rig, "CONTROL_OWNED"))
        self.assertEqual(cmds.getAttr(f"{read_control_joints(self.root)[rig.controls['left_wrist']]}.mmd_bone_name"), "左手首")
        restore_mmd_control_rig(self.root)
        self.assertEqual(inspect_mmd_control_rig(self.root).state, "ATTACHED")
        self.assertEqual(setup_mmd_control_rig(self.root).state, "EDIT")
        self.assertTrue(restore_and_remove_mmd_control_rig(self.root))
        self.assertIsNone(inspect_mmd_control_rig(self.root))
        self.assertEqual(read_control_joints(self.root), {})
        self.assertFalse(restore_and_remove_mmd_control_rig(self.root))

    def test_rig_can_leave_after_all_keys_of_a_control_are_cut(self):
        """Maya deletes a curve with its last key, which must not trap the model in the rig."""
        motion = str(MODEL.with_suffix(".vmd"))
        for layers in (False, True):
            for leave in (restore_mmd_control_rig, restore_and_remove_mmd_control_rig, bake_mmd_control_rig):
                if layers and leave is bake_mmd_control_rig:
                    continue  # a cut control on a layer is still refused
                with self.subTest(layers=layers, leave=leave.__name__):
                    cmds.file(new=True, force=True)
                    root = import_model(str(MODEL)).model_root
                    import_vmd(motion, root, use_animation_layers=layers)
                    foot = next(node for node, joint in self._joints(root) if joint == "左足ＩＫ")
                    cmds.currentTime(20)
                    cmds.cutKey(foot, clear=True)
                    joint = read_control_joints(root)[foot]
                    held = cmds.getAttr(f"{joint}.worldMatrix[0]")
                    leave(root)
                    if leave is bake_mmd_control_rig:
                        for frame in (0, 7, 20):
                            for value, expected in zip(cmds.getAttr(f"{joint}.worldMatrix[0]", time=frame), held):
                                self.assertAlmostEqual(value, expected, places=4)

    @staticmethod
    def _joints(root):
        setup_mmd_control_rig(root)
        return [(node, cmds.getAttr(f"{joint}.mmd_bone_name")) for node, joint in read_control_joints(root).items()]

    def test_physics_control_group_is_renamed_and_hidden(self):
        with self.assertRaises(ValueError):
            rename_group(self.root, 0, "Hair")
        setup_mmd_control_rig(self.root)
        build_physics_controls(self.root)
        group = inspect_physics_controls(self.root)["groups"][0]
        rename_group(self.root, group["id"], "Hair")
        set_group_visibility(self.root, group["id"], False)
        changed = inspect_physics_controls(self.root)["groups"][0]
        self.assertEqual((group["visible"], changed["label"], changed["visible"]), (True, "Hair", False))
        with self.assertRaises(ValueError):
            set_group_visibility(self.root, 99, True)

    def test_clip_motion_blocks_restore_and_remove(self):
        setup_mmd_control_rig(self.root)
        self.assertEqual((is_time_editor_driven(self.root), clip_import_blocker(self.root)), (False, None))
        import_vmd_clip(str(MOTION), self.root)
        self.assertTrue(is_time_editor_driven(self.root))
        joints = cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)

        def pose(frame):
            cmds.currentTime(frame)
            return [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in joints]

        before = pose(10)
        self.assertNotEqual(pose(1), before)
        for action in (restore_mmd_control_rig, restore_and_remove_mmd_control_rig):
            with self.assertRaisesRegex(ValueError, "Time Editor clips"):
                action(self.root)
        self.assertEqual(inspect_mmd_control_rig(self.root).state, "EDIT")
        self.assertEqual(pose(10), before)

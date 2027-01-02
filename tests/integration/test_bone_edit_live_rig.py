"""IK and grant values edited on a bone must reach the rig that is already in the scene."""

from dataclasses import replace
from pathlib import Path

from maya import cmds

from mmd_tools.control_rig.motion import setup_mmd_control_rig
from mmd_tools.io import import_model
from mmd_tools.model_editor import ModelEditor
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "tests/data/yw_test_model_control_rig_bone_morph.pmx"


class TestBoneEditLiveRig(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        self.root = import_model(str(MODEL), scale=1.0).model_root
        self.editor = ModelEditor()

    def _joint(self, name):
        return next(
            joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
            if cmds.getAttr(f"{joint}.mmd_bone_name") == name
        )

    def _bone(self, name):
        joint = self._joint(name)
        return self.editor.read_bone_value(self.root, cmds.getAttr(f"{joint}.mmd_bone_index"), joint)

    def _follow(self, source, target):
        """Rotate the grant parent and return the rotation its follower gets."""
        source = self._joint(source)
        cmds.setAttr(f"{source}.rotateX", 40)
        value = cmds.getAttr(f"{self._joint(target)}.rotateX")
        cmds.setAttr(f"{source}.rotateX", 0)
        return value

    def _knee(self):
        """Lift the foot IK and return the knee rotation."""
        foot = self._joint("左足ＩＫ")
        height = cmds.getAttr(f"{foot}.translateY")
        cmds.setAttr(f"{foot}.translateY", height + 4)
        value = cmds.getAttr(f"{self._joint('左ひざ')}.rotate")[0]
        cmds.setAttr(f"{foot}.translateY", height)
        return value

    def test_grant_ratio_changes_the_follower(self):
        bone = self._bone("左腕捩1")
        source = next(
            cmds.getAttr(f"{joint}.mmd_bone_name")
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
            if cmds.getAttr(f"{joint}.mmd_bone_index") == bone.grant_parent_index
        )
        before = self._follow(source, bone.name)
        self.assertNotAlmostEqual(before, 0.0, places=2)
        doubled = replace(bone, grant_ratio=bone.grant_ratio * 2)
        self.assertTrue(self.editor.bone_matches_live_rig(self.root, self.editor.update_bone(self.root, doubled)))
        cmds.undo()
        self.assertAlmostEqual(self._follow(source, bone.name), before, places=4)
        self.editor.update_bone(self.root, doubled)
        self.assertAlmostEqual(self._follow(source, bone.name), before * 2, places=2)
        self.editor.update_bone(self.root, bone)
        # The same edit together with a new name takes another write route.
        self.editor.update_bone(self.root, replace(bone, name="改名", grant_ratio=bone.grant_ratio * 2))
        self.assertAlmostEqual(self._follow(source, "改名"), before * 2, places=2)

    def test_ik_settings_change_the_solution_and_survive_reopening(self):
        bone = self._bone("左足ＩＫ")
        before = self._knee()
        link = dict(bone.ik_links[0], lower_limit=(-0.125, 0.0, 0.0))
        edited = self.editor.update_bone(self.root, replace(bone, ik_links=(link, *bone.ik_links[1:])))
        limited = self._knee()
        self.assertGreater(before[0], 10)
        self.assertAlmostEqual(limited[0], 7.16, places=1)
        self.assertTrue(self.editor.bone_matches_live_rig(self.root, edited))

        self.editor.update_bone(self.root, replace(edited, ik_links=bone.ik_links, ik_loop_count=1))
        few = self._knee()
        self.assertLess(few[0], before[0] - 1)

        path = self.get_temp_filename("edited.ma")
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaAscii")
        cmds.file(path, open=True, force=True)
        for value, expected in zip(self._knee(), few):
            self.assertAlmostEqual(value, expected, places=3)

    def test_values_reach_the_model_under_a_control_rig(self):
        setup_mmd_control_rig(self.root)
        for name, change in (("左足ＩＫ", {"ik_loop_count": 3}), ("左腕捩1", {"grant_ratio": 0.75})):
            edited = self.editor.update_bone(self.root, replace(self._bone(name), **change))
            self.assertTrue(self.editor.bone_matches_live_rig(self.root, edited), name)

    def test_changed_connections_are_reported_and_leave_the_rig_alone(self):
        nodes = {node: cmds.getAttr(f"{node}.chainJson") for node in cmds.ls(type="mmdCcdIk")}
        bone = self._bone("左足ＩＫ")
        edited = self.editor.update_bone(self.root, replace(bone, ik_links=bone.ik_links[:1], ik_loop_count=3))
        self.assertFalse(self.editor.bone_matches_live_rig(self.root, edited))
        self.assertEqual({node: cmds.getAttr(f"{node}.chainJson") for node in nodes}, nodes)
        twist = self._bone("左腕捩1")
        edited = self.editor.update_bone(self.root, replace(twist, grant_parent_index=0))
        self.assertFalse(self.editor.bone_matches_live_rig(self.root, edited))

    def test_model_without_a_rig_has_nothing_to_report(self):
        cmds.file(new=True, force=True)
        self.root = import_model(str(MODEL), scale=1.0, setup_rig=False).model_root
        bone = self._bone("左足ＩＫ")
        edited = self.editor.update_bone(self.root, replace(bone, ik_links=bone.ik_links[:1], ik_loop_count=3))
        self.assertTrue(self.editor.bone_matches_live_rig(self.root, edited))

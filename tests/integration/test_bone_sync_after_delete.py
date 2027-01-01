"""Synchronize MMD bones after joints were deleted in Maya."""

import json
from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_authoring_factory import build_maya_authoring_composition
from mmd_tools.core.model_spec import MmdMorphSpec
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

MODEL = Path(__file__).resolve().parents[1] / "data" / "for_unit_test" / "test_basic_bone.pmx"


class TestBoneSyncAfterDelete(MayaTestBase):
    def setUp(self):
        super().setUp()
        self.root = import_mmd_file(
            str(MODEL), options={"setup_rig": False, "import_physics": True}
        )
        self.coordinator = build_maya_authoring_composition(cmds).coordinator
        self.spec = self.coordinator.read_spec(self.root)

    def _deletable_connection_target(self):
        """Return a childless bone that only its parent's connection references."""
        parents = {bone.parent_index for bone in self.spec.bones}
        used = {
            index
            for bone in self.spec.bones
            for index in (
                bone.grant_parent_index,
                bone.ik_target_index,
                *(link["bone"] for link in bone.ik_links),
            )
        }
        used |= {
            offset["bone_index"]
            for morph in self.spec.morphs
            if morph.morph_type == "bone"
            for offset in morph.offsets
        }
        connected = {bone.connect_bone_index: bone for bone in self.spec.bones}
        for bone in self.spec.bones:
            if bone.index in connected and bone.index not in parents | used:
                return bone, connected[bone.index]
        self.fail("fixture has no deletable connection target")

    def _bodies_on(self, index):
        return [
            shape
            for shape in cmds.ls(type="mmdRigidBodyShape", long=True) or []
            if cmds.getAttr(f"{shape}.relatedBoneIndex") == index
        ]

    def _frame_bones(self):
        frames = json.loads(cmds.getAttr(f"{self.root}.mmd_display_frames_json"))
        return [
            element["index"]
            for frame in frames
            for element in frame["elements"]
            if element["type"] in (0, "bone")
        ]

    def test_deleted_connection_target_is_dropped(self):
        target, owner = self._deletable_connection_target()
        for shape in self._bodies_on(target.index):
            cmds.setAttr(f"{shape}.relatedBoneIndex", owner.index)
        names = {bone.index: bone.name for bone in self.spec.bones}
        frames = self._frame_bones()
        expected_frames = [names[index] for index in frames if index != target.index]
        rows = tuple(bone.maya_node for bone in self.spec.bones)
        cmds.delete(target.maya_node)

        plan = self.coordinator.plan_bone_reset(self.root, requested_order=rows)
        self.assertEqual(plan.blockers, ())
        self.assertEqual(plan.diff["removed"], 1)
        self.coordinator.reset_bones(self.root, plan)

        synced = self.coordinator.read_spec(self.root)
        self.assertEqual(
            [bone.name for bone in synced.bones],
            [bone.name for bone in self.spec.bones if bone.index != target.index],
        )
        new_owner = next(bone for bone in synced.bones if bone.name == owner.name)
        self.assertEqual(new_owner.connect_bone_index, -1)
        new_names = {bone.index: bone.name for bone in synced.bones}
        self.assertEqual([new_names[index] for index in self._frame_bones()], expected_frames)

    def test_bone_with_rigid_body_names_the_body(self):
        target, _owner = self._deletable_connection_target()
        shape = (cmds.ls(type="mmdRigidBodyShape", long=True) or [None])[0]
        if shape is None:
            shape = cmds.createNode(
                "mmdRigidBodyShape", parent=cmds.createNode("transform", parent=self.root)
            )
            shape = cmds.ls(shape, long=True)[0]
        cmds.setAttr(f"{shape}.relatedBoneIndex", target.index)
        cmds.delete(target.maya_node)

        plan = self.coordinator.plan_bone_reset(self.root)

        self.assertFalse(plan.is_valid)
        self.assertTrue(any(shape in blocker for blocker in plan.blockers), plan.blockers)

    def test_renamed_joint_keeps_the_bone_order(self):
        """Rows listed before a rename must not reorder the skeleton."""
        parents = {bone.parent_index for bone in self.spec.bones}
        renamed = next(bone for bone in self.spec.bones if bone.index in parents)
        rows = tuple(bone.maya_node for bone in self.spec.bones)
        cmds.rename(renamed.maya_node, "renamed_in_maya")

        plan = self.coordinator.plan_bone_reset(self.root, requested_order=rows)

        self.assertEqual(plan.blockers, ())
        self.assertEqual(
            [bone.name for bone in plan.target_spec.bones],
            [bone.name for bone in self.spec.bones],
        )

    def _add_bone_morph(self, bone):
        morph = self.coordinator.create_morph(self.root, MmdMorphSpec("late", morph_type="bone", panel=3))
        offset = {"bone_index": bone.index, "translation": [1.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0, 1.0]}
        self.coordinator.replace_morph_offsets(self.root, morph.index, (offset,))
        return f"{morph.maya_node}.mmd_bone_morph_offsets_json"

    def test_sync_leaves_morphs_alone_when_their_bones_keep_their_numbers(self):
        attr = self._add_bone_morph(self.spec.bones[0])
        text = json.dumps(json.loads(cmds.getAttr(attr)), indent=1)
        cmds.setAttr(attr, text, type="string")
        cmds.move(1.0, 0.0, 0.0, self.spec.bones[-1].maya_node, relative=True)

        plan = self.coordinator.plan_bone_reset(self.root)
        self.assertEqual(plan.blockers, ())
        self.assertGreater(plan.diff["rest_updated"], 0)
        self.coordinator.reset_bones(self.root, plan)

        self.assertEqual(cmds.getAttr(attr), text)

    def test_morph_added_after_the_plan_follows_its_renumbered_bone(self):
        first, second, *rest = self.spec.bones
        rows = tuple(bone.maya_node for bone in (second, first, *rest))
        plan = self.coordinator.plan_bone_reset(self.root, requested_order=rows)
        self.assertEqual(plan.blockers, ())
        attr = self._add_bone_morph(first)

        self.coordinator.reset_bones(self.root, plan)

        synced = self.coordinator.read_spec(self.root)
        index = json.loads(cmds.getAttr(attr))[0]["bone_index"]
        self.assertNotEqual(index, first.index)
        self.assertEqual({bone.index: bone.name for bone in synced.bones}[index], first.name)

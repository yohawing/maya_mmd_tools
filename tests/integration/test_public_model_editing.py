"""Maya checks for bone registration, reordering and display frames called from Python."""
from dataclasses import replace
from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.core.model_spec import MmdMorphSpec
from mmd_tools.core.pmx_data.display_frame import PmxDisplayFrame
from mmd_tools.io import Exporter, ExportRequest, import_model
from mmd_tools.model_editor import ModelEditor, ModelEditorError
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "tests/data/yw_test_model_control_rig_bone_morph.pmx"


class TestPublicModelEditing(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        cmds.undoInfo(state=True, infinity=True)
        self.root = import_model(str(MODEL), import_physics=False).model_root
        self.editor = ModelEditor()

    def _names(self, kind):
        return [item.name for item in getattr(self.editor.read_spec(self.root), kind)]

    def test_reorder_is_one_undo_step_and_is_exported(self):
        self.editor.duplicate_material(self.root, 0)
        for name in ("a", "b"):
            self.editor.create_morph(self.root, MmdMorphSpec(name, morph_type="bone", panel=3))
        expected = {}
        for kind in ("materials", "bones", "morphs"):
            before = self._names(kind)
            order = list(range(len(before)))
            order = order[:-2] + [order[-1], order[-2]]
            reorder = getattr(self.editor, f"reindex_{kind}")
            reorder(self.root, order)
            expected[kind] = [before[index] for index in order]
            with self.subTest(kind=kind):
                self.assertNotEqual(expected[kind], before)
                self.assertEqual(self._names(kind), expected[kind])
                cmds.undo()
                self.assertEqual(self._names(kind), before)
                cmds.redo()
                self.assertEqual(self._names(kind), expected[kind])
                with self.assertRaises(ModelEditorError):
                    reorder(self.root, order[1:])
        path = self.get_temp_filename("reordered.pmx")
        result = Exporter().export(ExportRequest(file_path=path, model_root=self.root))
        self.assertTrue(result.succeeded, result)
        exported = parse_mmd_file(path)
        for kind, names in expected.items():
            with self.subTest(exported=kind):
                self.assertEqual([item.name for item in getattr(exported, kind)], names)

    def test_joint_becomes_a_bone_and_back(self):
        bones = self._names("bones")
        parent = self.editor.read_spec(self.root).bones[-1]
        cmds.select(parent.maya_node)
        joint = cmds.ls(cmds.joint(name="ribbon", relative=True, position=(0, 1, 0)), long=True)[0]
        added = self.editor.register_joint(self.root, joint)
        self.assertEqual((added.name, added.index, added.parent_index), ("ribbon", len(bones), parent.index))
        with self.assertRaises(ModelEditorError):
            self.editor.register_joint(self.root, joint)
        cmds.move(0, 2, 0, joint, relative=True, worldSpace=True)
        moved = self.editor.capture_rest(self.root, added.index, joint)
        self.assertAlmostEqual(moved.pmx_rest_position[1], added.pmx_rest_position[1] + 2, places=4)
        with self.assertRaisesRegex(ModelEditorError, "referenced"):
            self.editor.unregister_bone(self.root, parent.index)
        self.editor.unregister_bone(self.root, added.index)
        self.assertEqual(self._names("bones"), bones)
        self.assertTrue(cmds.objExists(joint))

    def test_model_info_is_one_undo_step_and_is_exported(self):
        before = self.editor.read_spec(self.root).model
        info = replace(before, name="新しい名前", comment="1行目\r\n2行目")
        self.assertEqual(self.editor.update_model_info(self.root, info), info)
        self.assertEqual(self.editor.read_spec(self.root).model, info)
        path = self.get_temp_filename("info.pmx")
        self.assertTrue(Exporter().export(ExportRequest(file_path=path, model_root=self.root)).succeeded)
        header = parse_mmd_file(path).header
        self.assertEqual((header.model_name, header.comment), (info.name, info.comment))
        cmds.undo()
        self.assertEqual(self.editor.read_spec(self.root).model, before)

    def test_bones_follow_the_joints_in_the_scene(self):
        parent = self.editor.read_spec(self.root).bones[-1]
        cmds.select(parent.maya_node)
        joint = cmds.ls(cmds.joint(name="ribbon", relative=True, position=(0, 1, 0)), long=True)[0]
        plan = self.editor.plan_bone_reset(self.root)
        self.assertEqual((plan.added_bindings, plan.removed_bindings, plan.is_valid), ((joint,), (), True))
        self.assertEqual(self.editor.reset_bones(self.root, plan).bones[-1].name, "ribbon")
        self.assertEqual(self.editor.plan_bone_reset(self.root).added_bindings, ())
        with self.assertRaises(ModelEditorError):
            self.editor.reset_bones(self.root, plan)
        cmds.delete(joint)
        self.assertNotIn("ribbon", [bone.name for bone in self.editor.reset_bones(self.root).bones])

    def test_group_morph_data_is_repaired(self):
        self.assertTrue(self.editor.inspect_morph_topology(self.root).valid)
        with self.assertRaises(ModelEditorError):
            self.editor.repair_morph_topology(self.root)

    def test_display_frames_are_read_and_replaced(self):
        frames = self.editor.read_display_frames(self.root)
        self.assertEqual([vars(item)["elements"] for item in frames],
                         [item.elements for item in parse_mmd_file(str(MODEL)).display_frames])
        frame = PmxDisplayFrame()
        frame.name, frame.elements = "追加", [{"type": 0, "index": 1}, {"type": 1, "index": 0}]
        self.editor.replace_display_frames(self.root, [*frames, frame])
        added = self.editor.read_display_frames(self.root)[-1]
        self.assertEqual((added.name, added.elements), (frame.name, frame.elements))
        cmds.undo()
        self.assertEqual(len(self.editor.read_display_frames(self.root)), len(frames))
        frame.elements = [{"type": 0, "index": 9999}]
        with self.assertRaisesRegex(ModelEditorError, "missing bone index: 9999"):
            self.editor.replace_display_frames(self.root, [*frames, frame])

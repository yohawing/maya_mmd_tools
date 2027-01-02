"""Maya checks for bone registration, reordering and display frames called from Python."""
from dataclasses import replace
from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.core.model_spec import MmdMorphSpec
from mmd_tools.core.morph_weights import get_morph_weight_plugs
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
        self.root = import_model(str(MODEL), scale=1.0, import_physics=False).model_root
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

    def test_read_one_item_by_name_or_index(self):
        self.editor.create_morph(self.root, MmdMorphSpec("m", morph_type="bone", panel=3))
        spec = self.editor.read_spec(self.root)
        short_root = self.root.rsplit("|", 1)[-1]
        for kind in ("material", "bone", "morph"):
            read, update = getattr(self.editor, f"read_{kind}"), getattr(self.editor, f"update_{kind}")
            items = getattr(spec, f"{kind}s")
            self.assertTrue(items)
            names = [item.name for item in items]
            for item in items:
                with self.subTest(kind=kind, name=item.name):
                    self.assertEqual(read(self.root, item.index), item)
                    if names.count(item.name) == 1:
                        self.assertEqual(read(short_root, item.name), item)
            last = items[-1]
            changed = update(self.root, replace(read(self.root, last.index), name_english="changed"))
            self.assertEqual(changed.name_english, "changed")
            self.assertEqual(read(self.root, last.index), changed)
            for missing in ("missing", len(items), -1):
                with self.assertRaisesRegex(ModelEditorError, "index"):
                    read(self.root, missing)
        self.editor.duplicate_material(self.root, 0)
        copy = self.editor.read_material(self.root, len(spec.materials))
        self.editor.update_material(self.root, replace(copy, name=spec.materials[0].name))
        with self.assertRaisesRegex(ModelEditorError, f"indices: 0, {copy.index}"):
            self.editor.read_material(self.root, spec.materials[0].name)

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

    def test_new_model_with_two_meshes_keeps_their_morphs_apart(self):
        editor = self.editor
        root = editor.create_model("pmx20-semistandard-v1", "新規")
        joint = editor.read_spec(root).bones[0].maya_node
        meshes = []
        for x in (10, 20):
            mesh = cmds.parent(cmds.polyCube(constructionHistory=False)[0], root)[0]
            cmds.move(x, 0, 0, mesh)
            cmds.makeIdentity(mesh, apply=True, translate=True)
            cmds.skinCluster(joint, mesh, toSelectedBones=True)
            material = editor.create_material(root)
            cmds.sets(mesh, edit=True, forceElement=cmds.listConnections(material.maya_node, type="shadingEngine")[0])
            meshes.append(mesh)
        first, second = (editor.read_vertex_indices(mesh) for mesh in meshes)
        self.assertEqual((len(first), len({*first, *second})), (8, 16))
        # Saved offsets must not move to another mesh when the name order changes.
        cmds.rename(meshes[0], "zz")
        meshes[0] = f"{root}|zz"
        self.assertEqual([editor.read_vertex_indices(mesh) for mesh in meshes], [first, second])
        with self.assertRaises(ModelEditorError):
            editor.read_vertex_indices(root)

        # Sculpt vertex 0 of both meshes differently, as in the Shape Editor.
        sculpted = editor.create_morph(root, MmdMorphSpec("笑い", morph_type="vertex", panel=2))
        for plug in get_morph_weight_plugs(root, "笑い"):
            cmds.setAttr(plug, 1)
        for mesh, height in zip(meshes, (1, 2)):
            blend_shape = cmds.ls(cmds.listHistory(mesh), type="blendShape")[0]
            cmds.sculptTarget(blend_shape, edit=True, target=0)
            cmds.move(0, height, 0, f"{mesh}.vtx[0]", relative=True)
            cmds.sculptTarget(blend_shape, edit=True, target=-1)
        for plug in get_morph_weight_plugs(root, "笑い"):
            cmds.setAttr(plug, 0)
        for morph_type, value in (("vertex", {"position_offset": (0, 3, 0)}), ("uv", {"uv_offset": (0.5, 0, 0, 0)})):
            morph = editor.create_morph(root, MmdMorphSpec(f"モーフ {morph_type}", morph_type=morph_type, panel=4))
            editor.replace_morph_offsets(root, morph.index, [{"vertex_index": second[0], **value}])
        self.assertEqual(
            {item["vertex_index"]: item["position_offset"][1] for item in editor.read_spec(root).morphs[sculpted.index].offsets},
            {first[0]: 1.0, second[0]: 2.0},
        )

        path = self.get_temp_filename("new.pmx")
        result = Exporter().export(ExportRequest(file_path=path, model_root=root))
        self.assertTrue(result.succeeded, result.issues)
        exported = parse_mmd_file(path)

        def moved(morph):
            return {(round(exported.vertices[item["vertex_index"]].position[0]), item.get("position_offset", (0, 0))[1])
                    for item in morph.offsets}

        self.assertEqual([moved(morph) for morph in exported.morphs], [{(10, 1.0), (20, 2.0)}, {(20, 3.0)}, {(20, 0)}])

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

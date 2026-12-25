"""Selected-morph vertex offset edits on a real Maya scene."""

from pathlib import Path
import tempfile
from unittest import mock

import maya.cmds as cmds

from mmd_tools.actions.export_model_action import ExportModelAction, ExportModelRequest
from mmd_tools.adapters.maya_authoring_factory import build_maya_authoring_composition
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.converters.vmd_morph_mapping import build_morph_mappings
from mmd_tools.converters.vmd_scene_collector import VmdSceneCollector
from mmd_tools.core.constants import ATTR_MMD_SOURCE_VERTEX_INDICES
from mmd_tools.core.mmd_parser import parse_pmx_file
from mmd_tools.core.model_authoring_spec import MmdMorphSpec
from tests.common.maya_plugin_setup import load_mmd_tools_plugin
from tests.common.maya_test_base import MayaTestBase


def _offsets(values):
    return [{"vertex_index": index, "position_offset": list(delta)} for index, delta in values]


class TestVertexMorphOffsetEdit(MayaTestBase):
    """2つのメッシュにまたがる頂点モーフを、対象モーフだけの読み書きで編集する。"""

    def setUp(self):
        super().setUp()
        load_mmd_tools_plugin(Path(__file__).resolve().parents[2], cmds_module=cmds)
        cmds.undoInfo(state=True, infinity=True)
        created = MayaModelTemplateInitializer(MayaCmdsAdapter(cmds_module=cmds)).create(
            "pmx20-basic-v1", "頂点モーフ", "VertexMorph"
        )
        self.root = created.root
        shading_group = cmds.listConnections(
            created.spec.materials[0].binding_identity, type="shadingEngine"
        )[0]
        self.meshes = []
        for mesh_index in range(2):
            cube = cmds.parent(cmds.polyCube(constructionHistory=False)[0], self.root)[0]
            self.meshes.append(cmds.ls(cube, long=True)[0])
            cmds.sets(cube, edit=True, forceElement=shading_group)
            cmds.addAttr(cube, longName=ATTR_MMD_SOURCE_VERTEX_INDICES, dataType="Int32Array")
            start = mesh_index * 8
            cmds.setAttr(
                f"{cube}.{ATTR_MMD_SOURCE_VERTEX_INDICES}", list(range(start, start + 8)), type="Int32Array"
            )
        self.coordinator = build_maya_authoring_composition(cmds).coordinator
        for name in ("a", "b"):
            self.coordinator.create_morph(self.root, MmdMorphSpec(name, morph_type="vertex", panel=3))
        self.first = _offsets([(1, (1, 2, 3)), (9, (0, 0.5, 0))])
        self.coordinator.replace_morph_offsets(self.root, 0, self.first)

    def _read(self, index=0):
        return self.coordinator.read_spec(self.root).morphs[index].to_mapping()["offsets"]

    def test_topology_edit_uses_selected_morph_path_and_is_undoable(self):
        self.assertEqual(self._read(), self.first)
        second = _offsets([(0, (1, 0, 0)), (1, (4, 5, 6)), (15, (0, 0, -2))])
        with mock.patch.object(
            self.coordinator, "_execute_morph_change", side_effect=AssertionError("full path used")
        ):
            self.coordinator.replace_morph_offsets(self.root, 0, second)
        self.assertEqual(self._read(), second)
        self.assertEqual(self._read(1), [])
        cmds.undo()
        self.assertEqual(self._read(), self.first)
        cmds.redo()
        self.assertEqual(self._read(), second)

    def test_created_morphs_can_be_exported(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "created.pmx"
            result = ExportModelAction().execute(
                ExportModelRequest(
                    str(target),
                    {
                        "current_model_root": self.root,
                        "export_format": "pmx",
                        "ack_warnings": True,
                        "validation_report_dir": directory,
                    },
                )
            )
            self.assertTrue(result.succeeded, result.status_message)
            morphs = parse_pmx_file(str(target), use_native_pmx_parse=False).morphs
        self.assertEqual([morph.name for morph in morphs], ["a", "b"])
        self.assertTrue(morphs[0].offsets)
        self.assertFalse(morphs[1].offsets)

    def test_offsets_can_be_cleared_and_restored(self):
        self.coordinator.replace_morph_offsets(self.root, 0, [])
        self.assertEqual(self._read(), [])
        cmds.undo()
        self.assertEqual(self._read(), self.first)

    def test_cleared_target_can_be_sculpted(self):
        """空にしたモーフをスカルプトしても、Maya が落ちずに編集を読み戻せる。"""
        self.coordinator.replace_morph_offsets(self.root, 0, [])
        controller = cmds.listConnections(f"{self.root}.mmd_morph_controller")[0]
        plug = cmds.listConnections(f"{controller}.outputWeight[0]", plugs=True, source=False)[0]
        blend = plug.split(".", 1)[0]
        mesh = cmds.blendShape(blend, query=True, geometry=True)[0]
        cmds.sculptTarget(blend, edit=True, target=0)
        cmds.move(0.25, 0.0, 0.0, f"{mesh}.vtx[2]", relative=True)
        cmds.sculptTarget(blend, edit=True, target=-1)
        self.assertEqual(len(self._read()), 1)

    def test_value_edit_across_two_meshes(self):
        changed = _offsets([(1, (7, 2, 3)), (9, (0, 0.25, 0))])
        self.coordinator.replace_morph_offsets(self.root, 0, changed)
        self.assertEqual(self._read(), changed)

    def _moved_vertices(self, index):
        """指定モーフの重みだけを1にして、動いた頂点と移動量をメッシュ番号ごとに返す。"""
        controller = cmds.listConnections(f"{self.root}.mmd_morph_controller")[0]
        weight = f"{controller}.inputWeight[{index}]"
        plugs = [f"{mesh}.vtx[{vertex}]" for mesh in self.meshes for vertex in range(8)]
        cmds.setAttr(weight, 0.0)
        rest = [cmds.pointPosition(plug, world=True) for plug in plugs]
        cmds.setAttr(weight, 1.0)
        posed = [cmds.pointPosition(plug, world=True) for plug in plugs]
        cmds.setAttr(weight, 0.0)
        return {
            vertex: tuple(round(b - a, 4) for a, b in zip(before, after))
            for vertex, (before, after) in enumerate(zip(rest, posed))
            if before != after
        }

    def test_reindex_across_two_meshes_is_undoable(self):
        """接続先が2つの blendShape に分かれるモーフも並べ替えられる。"""
        second = _offsets([(0, (1, 0, 0)), (15, (0, 0, -2))])
        self.coordinator.replace_morph_offsets(self.root, 1, second)
        moved_a, moved_b = self._moved_vertices(0), self._moved_vertices(1)
        self.assertEqual(set(moved_a), {1, 9})
        self.assertEqual(set(moved_b), {0, 15})

        def names():
            return [morph.name for morph in self.coordinator.read_spec(self.root).morphs]

        self.coordinator.move_morph(self.root, 1, 0)
        self.assertEqual(names(), ["b", "a"])
        self.assertEqual((self._read(0), self._read(1)), (second, self.first))
        self.assertEqual((self._moved_vertices(0), self._moved_vertices(1)), (moved_b, moved_a))
        # 直前の undo 対象が重みの変更ではなく並べ替えになるよう、もう一度並べ替える。
        self.coordinator.move_morph(self.root, 1, 0)
        self.assertEqual(names(), ["a", "b"])
        cmds.undo()
        self.assertEqual(names(), ["b", "a"])
        cmds.redo()
        self.assertEqual(names(), ["a", "b"])
        self.assertEqual((self._read(0), self._read(1)), (self.first, second))
        self.assertEqual((self._moved_vertices(0), self._moved_vertices(1)), (moved_a, moved_b))

    def test_unsorted_and_zero_offsets_are_accepted(self):
        self.coordinator.replace_morph_offsets(
            self.root, 0, _offsets([(9, (0, 1, 0)), (2, (0, 0, 0)), (1, (1, 0, 0))])
        )
        self.assertEqual(self._read(), _offsets([(1, (1, 0, 0)), (9, (0, 1, 0))]))

    def test_unmapped_vertex_is_rejected_without_changes(self):
        cmds.createNode("transform", name="userNode")
        with self.assertRaises(Exception):
            self.coordinator.replace_morph_offsets(self.root, 0, _offsets([(1, (1, 1, 1)), (99, (1, 0, 0))]))
        self.assertEqual(self._read(), self.first)
        self.assertTrue(cmds.objExists("userNode"))

    def test_vmd_morph_keys_round_trip_when_weight_indices_do_not_start_at_zero(self):
        """先頭のモーフが頂点モーフでなくても、2メッシュの頂点モーフを VMD で読み書きできる。"""
        self.coordinator.create_morph(self.root, MmdMorphSpec("group", morph_type="group", panel=4))
        self.coordinator.replace_morph_offsets(self.root, 1, _offsets([(2, (0, 1, 0)), (10, (0, 1, 0))]))
        self.coordinator.move_morph(self.root, 2, 1)
        self.coordinator.move_morph(self.root, 1, 0)
        controller = cmds.listConnections(f"{self.root}.mmd_morph_controller")[0]
        mapping = VmdConverter()
        build_morph_mappings(mapping, self.root)
        self.assertEqual(
            [entry[:2] for entry in mapping.morph_name_mapping["a"]], [(controller, "inputWeight[1]")]
        )

        cmds.currentUnit(time="ntsc")
        cmds.setKeyframe(f"{controller}.inputWeight[1]", time=0, value=0)
        cmds.setKeyframe(f"{controller}.inputWeight[1]", time=1, value=1)
        cmds.keyTangent(f"{controller}.inputWeight[1]", inTangentType="linear", outTangentType="linear")
        blend_shapes = cmds.ls(type="blendShape")
        self.assertGreater(len(blend_shapes), 1)
        frames = VmdSceneCollector().collect_morph_frames(
            blend_shapes, 0, 1, target_model=self.root, dense_sample=True, timeline_evaluation=True
        )
        self.assertEqual(
            [(f["frame_number"], f["weight"]) for f in frames if f["morph_name"] == "a"], [(0, 0.0), (1, 1.0)]
        )

    def test_controller_survives_deleting_its_last_animation_curve(self):
        controller = cmds.listConnections(f"{self.root}.mmd_morph_controller")[0]
        cmds.setKeyframe(f"{controller}.inputWeight[0]", time=0, value=1)
        cmds.cutKey(controller)
        self.assertTrue(cmds.objExists(controller))

    def test_edited_mesh_with_a_plain_maya_material_can_be_exported(self):
        cmds.polyExtrudeFacet(f"{self.meshes[1]}.f[0]", localTranslateZ=0.5)
        offsets = self._read()
        self.coordinator.replace_morph_offsets(self.root, 0, offsets)
        self.assertEqual(self._read(), offsets)
        shader = cmds.shadingNode("standardSurface", asShader=True)
        cmds.setAttr(f"{shader}.baseColor", 1.0, 0.25, 0.5, type="double3")
        group = cmds.sets(renderable=True, noSurfaceShader=True, empty=True)
        cmds.connectAttr(f"{shader}.outColor", f"{group}.surfaceShader")
        cmds.sets(f"{self.meshes[1]}.f[6:9]", edit=True, forceElement=group)
        textured = cmds.shadingNode("lambert", asShader=True)
        image = cmds.shadingNode("file", asTexture=True)
        cmds.connectAttr(f"{image}.outColor", f"{textured}.color")
        textured_group = cmds.sets(renderable=True, noSurfaceShader=True, empty=True)
        cmds.connectAttr(f"{textured}.outColor", f"{textured_group}.surfaceShader")
        cmds.sets(f"{self.meshes[0]}.f[0]", edit=True, forceElement=textured_group)

        with tempfile.TemporaryDirectory() as directory:
            cmds.setAttr(f"{image}.fileTextureName", f"{directory}/tex/new.png", type="string")
            target = Path(directory) / "edited.pmx"
            result = ExportModelAction().execute(
                ExportModelRequest(
                    str(target),
                    {
                        "current_model_root": self.root,
                        "export_format": "pmx",
                        "ack_warnings": True,
                        "validation_report_dir": directory,
                    },
                )
            )
            self.assertTrue(result.succeeded, result.status_message)
            model = parse_pmx_file(str(target), use_native_pmx_parse=False)
        self.assertEqual(len(model.materials), 3)
        added = {material.face_count: material for material in model.materials[1:]}
        textured_material = added[1 * 2 * 3]
        self.assertEqual(
            model.textures[textured_material.texture_index].replace("\\", "/"), "tex/new.png"
        )
        self.assertEqual(tuple(textured_material.diffuse), (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(added[4 * 2 * 3].texture_index, -1)
        for actual, expected in zip(added[4 * 2 * 3].diffuse, (1.0, 0.25, 0.5, 1.0)):
            self.assertAlmostEqual(actual, expected, places=5)
        self.assertEqual([morph.name for morph in model.morphs], ["a", "b"])
        self.assertTrue(model.morphs[0].offsets)

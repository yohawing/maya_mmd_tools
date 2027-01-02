"""Maya checks for model creation, name translation and the MMD light called from Python."""
from dataclasses import replace
from pathlib import Path

from maya import cmds

from mmd_tools.converters.light_converter import find_mmd_light, set_mmd_light_direction
from mmd_tools.converters.vmd_camera_animation import find_mmd_camera, get_or_create_mmd_camera
from mmd_tools.core.constants import ATTR_MMD_CAMERA
from mmd_tools.humanik.session import HumanIkSession
from mmd_tools.core.model_template import list_model_templates
from mmd_tools.core.name_translation import translate_names
from mmd_tools.physics.bodies import (
    delete_rigid_body,
    is_physics_enabled,
    read_physics_joints,
    read_rigid_bodies,
    set_physics_enabled,
    update_rigid_body,
)
from mmd_tools.io import import_model
from mmd_tools.model_editor import ModelEditor
from mmd_tools.scene import SceneModels
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]


class TestPublicSceneTools(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        cmds.undoInfo(state=True)

    def test_create_model_from_every_template(self):
        editor = ModelEditor()
        roots = [editor.create_model(item.template_id, "モデル", "model") for item in list_model_templates()]
        self.assertEqual(sorted(roots), SceneModels().list_model_roots())
        self.assertEqual(editor.read_spec(roots[0]).model.name, "モデル")
        with self.assertRaises(ValueError):
            editor.create_model("missing", "モデル")
        self.assertEqual(sorted(roots), SceneModels().list_model_roots())

    def test_find_model_by_node_or_mmd_name(self):
        scene = SceneModels()
        with self.assertRaisesRegex(ValueError, "no MMD model root"):
            scene.find_model()
        editor = ModelEditor()
        first = editor.create_model("pmx20-basic-v1", "初音 ミク", "Miku v1.0")
        cmds.select(clear=True)
        self.assertEqual(scene.find_model(), first)
        second = editor.create_model("pmx20-basic-v1", "鏡音リン", "Rin")
        leaf = first.rsplit("|", 1)[-1]
        joint = next(iter(scene.get_joints(first).values()))
        cmds.rename(joint, "onlyInFirst")
        for name in (first, leaf, "onlyInFirst", "初音 ミク", "Miku v1.0"):
            self.assertEqual(scene.find_model(name), first, name)

        cmds.select(clear=True)
        for name in (None, "missing", "初音", "*", ""):
            with self.assertRaises(ValueError) as caught:
                scene.find_model(name)
            self.assertIn(first, str(caught.exception))
            self.assertIn(second, str(caught.exception))
        cmds.select("onlyInFirst")
        self.assertEqual(scene.find_model(), first)
        cmds.setAttr(f"{second}.mmd_model_name", "初音 ミク", type="string")
        with self.assertRaisesRegex(ValueError, "2 models"):
            scene.find_model("初音 ミク")

    def test_joints_follow_pmx_order_and_keep_the_first_duplicate(self):
        root = ModelEditor().create_model("pmx20-semistandard-v1", "モデル")
        bones = ModelEditor().read_spec(root).bones
        joints = SceneModels().get_joints(root)
        self.assertEqual(list(joints.items()), [(bone.name, bone.maya_node) for bone in bones])
        cmds.setAttr(f"{bones[3].maya_node}.mmd_bone_name", bones[1].name, type="string")
        self.assertEqual(SceneModels().get_joints(root)[bones[1].name], bones[1].maya_node)

    def test_translate_names_with_the_bundled_dictionary(self):
        editor = ModelEditor()
        root = editor.create_model("pmx20-semistandard-v1", "モデル")
        bone = next(bone for bone in editor.read_spec(root).bones if bone.name == "センター")
        cmds.setAttr(f"{bone.maya_node}.mmd_bone_name_en", "", type="string")

        def english():
            return cmds.getAttr(f"{bone.maya_node}.mmd_bone_name_en") or ""

        planned = translate_names(root, dry_run=True)
        self.assertEqual(english(), "")
        self.assertEqual(translate_names(root), planned)
        change = next(item for item in planned if item.entry.source_name == "センター")
        self.assertEqual(english(), change.english_name)
        cmds.undo()
        self.assertEqual(english(), "")

    def test_translation_keeps_the_namespace_and_a_refusal_undoes_nothing_else(self):
        root = import_model(str(ROOT / "tests/data/mmt_test_model.pmx"), use_namespace=True, import_physics=False).model_root
        joints = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
        cube = cmds.polyCube()[0]
        for joint in joints:
            cmds.setAttr(f"{joint}.mmd_bone_name_en", lock=True)
        cmds.setAttr(f"{cube}.translateX", 5)
        with self.assertRaises(RuntimeError):
            translate_names(root, overwrite=True)
        self.assertEqual(cmds.getAttr(f"{cube}.translateX"), 5)
        uuids = cmds.ls(joints, uuid=True)
        self.assertTrue(translate_names(root, set_english=False, rename_nodes=True))
        namespace = joints[0].rsplit("|", 1)[-1].split(":")[0]
        self.assertEqual({name.rsplit("|", 1)[-1].split(":")[0] for name in cmds.ls(uuids, long=True)}, {namespace})

    def test_light_is_created_and_points_along_the_direction(self):
        for direction, color in (((1.0, 0.0), None), ((1.0, 0.0, 0.0), (0.5, 0.5)), ((1.0, 0.0, 0.0), (0.5, "x", 1.0))):
            with self.assertRaises(ValueError):
                set_mmd_light_direction(direction, color)
        self.assertIsNone(find_mmd_light())
        set_mmd_light_direction((1.0, 0.0, 0.0))
        cmds.undo()
        self.assertIsNone(find_mmd_light())
        light = set_mmd_light_direction((1.0, 0.0, 0.0), color=(0.5, 0.25, 1.0))
        axis = cmds.xform(light, query=True, worldSpace=True, matrix=True)[8:11]
        for actual, expected in zip(axis, (-1.0, 0.0, 0.0)):
            self.assertAlmostEqual(actual, expected, places=5)
        self.assertEqual(cmds.getAttr(f"{light}.mmd_light_color")[0], (0.5, 0.25, 1.0))
        self.assertEqual(set_mmd_light_direction((0.0, -1.0, 0.0)), light)

    def test_camera_is_found_after_it_is_created(self):
        self.assertIsNone(find_mmd_camera())
        get_or_create_mmd_camera()
        cmds.undo()
        self.assertIsNone(find_mmd_camera())
        camera = get_or_create_mmd_camera()
        self.assertEqual(find_mmd_camera(), camera)

    def test_failed_completion_of_a_camera_from_an_old_scene_leaves_nothing(self):
        camera = cmds.camera()[0]
        cmds.addAttr(camera, longName=ATTR_MMD_CAMERA, attributeType="bool")
        cmds.setAttr(f"{camera}.{ATTR_MMD_CAMERA}", True)
        cmds.setAttr(f"{camera}.rotateOrder", lock=True)
        before = (cmds.ls(), cmds.listAttr(camera, userDefined=True))
        with self.assertRaises(RuntimeError):
            get_or_create_mmd_camera()
        self.assertEqual((cmds.ls(), cmds.listAttr(camera, userDefined=True)), before)

    def test_physics_state_follows_the_switch(self):
        root = import_model(str(ROOT / "tests/data/physics/test_hair_physics.pmx"), import_physics=True).model_root
        for enabled in (False, True):
            set_physics_enabled(root, enabled)
            self.assertIs(is_physics_enabled(root), enabled)
        self.assertIs(is_physics_enabled(ModelEditor().create_model("pmx20-basic-v1", "モデル")), False)

    def test_failed_rigid_body_edit_changes_nothing_and_delete_clears_old_references(self):
        root = import_model(str(ROOT / "tests/data/physics/test_hair_physics.pmx"), import_physics=True).model_root
        joint = next(item for item in read_physics_joints(root) if item.rigid_body_a_node)
        body = next(item for item in read_rigid_bodies(root) if item.maya_node == joint.rigid_body_a_node)
        shape = cmds.listRelatives(body.maya_node, shapes=True, fullPath=True)[0]
        cmds.setAttr(f"{shape}.friction", lock=True)
        with self.assertRaises(RuntimeError):
            update_rigid_body(root, replace(body, mass=body.mass + 5, friction=body.friction + 0.1))
        self.assertEqual(read_rigid_bodies(root)[body.index].mass, body.mass)

        # Old scenes refer to rigid bodies by index only.
        joint_shape = cmds.listRelatives(joint.maya_node, shapes=True, fullPath=True)[0]
        plug = f"{joint_shape}.rigidBodyA"
        cmds.disconnectAttr(cmds.listConnections(plug, plugs=True)[0], plug)
        self.assertEqual(read_physics_joints(root)[joint.index].rigid_body_a_node, body.maya_node)
        delete_rigid_body(root, body)
        self.assertEqual(cmds.getAttr(f"{plug}Index"), -1)

    def test_characterized_model_is_a_humanik_source(self):
        root = ModelEditor().create_model("pmx20-semistandard-v1", "モデル")
        session = HumanIkSession()
        self.assertEqual(session.list_source_candidates(), [])
        report = session.inspect_target_ownership(root)
        self.assertIn("左腕", [row["mmdBone"] for row in report["assignments"]])
        self.assertEqual((session.inspect_model(root)["assignments"], report["blockers"]), (report["assignments"], []))
        self.assertIsNone(session.active_preview)
        binding = session.setup_and_characterize(root)
        self.assertEqual(
            session.list_source_candidates(),
            [{"character": binding.character, "isMmd": True, "modelRoot": root, "locked": True}],
        )
        session.set_source(root)
        self.assertTrue(session.disconnect_retarget())
        self.assertFalse(session.disconnect_retarget())

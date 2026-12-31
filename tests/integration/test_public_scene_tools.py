"""Maya checks for model creation, name translation and the MMD light called from Python."""
from pathlib import Path

from maya import cmds

from mmd_tools.converters.light_converter import find_mmd_light, set_mmd_light_direction
from mmd_tools.converters.vmd_camera_animation import find_mmd_camera, get_or_create_mmd_camera
from mmd_tools.core.humanik_session import HumanIkSession
from mmd_tools.core.model_template import list_model_templates
from mmd_tools.core.name_translation import translate_names
from mmd_tools.core.physics import is_physics_enabled, set_physics_enabled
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

    def test_create_model_from_every_template(self):
        editor = ModelEditor()
        roots = [editor.create_model(item.template_id, "モデル", "model") for item in list_model_templates()]
        self.assertEqual(sorted(roots), SceneModels().list_model_roots())
        self.assertEqual(editor.read_spec(roots[0]).model.name, "モデル")
        with self.assertRaises(ValueError):
            editor.create_model("missing", "モデル")
        self.assertEqual(sorted(roots), SceneModels().list_model_roots())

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

    def test_light_is_created_and_points_along_the_direction(self):
        for direction, color in (((1.0, 0.0), None), ((1.0, 0.0, 0.0), (0.5, 0.5)), ((1.0, 0.0, 0.0), (0.5, "x", 1.0))):
            with self.assertRaises(ValueError):
                set_mmd_light_direction(direction, color)
        self.assertIsNone(find_mmd_light())
        light = set_mmd_light_direction((1.0, 0.0, 0.0), color=(0.5, 0.25, 1.0))
        axis = cmds.xform(light, query=True, worldSpace=True, matrix=True)[8:11]
        for actual, expected in zip(axis, (-1.0, 0.0, 0.0)):
            self.assertAlmostEqual(actual, expected, places=5)
        self.assertEqual(cmds.getAttr(f"{light}.mmd_light_color")[0], (0.5, 0.25, 1.0))
        self.assertEqual(set_mmd_light_direction((0.0, -1.0, 0.0)), light)

    def test_camera_is_found_after_it_is_created(self):
        self.assertIsNone(find_mmd_camera())
        camera = get_or_create_mmd_camera()
        self.assertEqual(find_mmd_camera(), camera)

    def test_physics_state_follows_the_switch(self):
        root = import_model(str(ROOT / "tests/data/physics/test_hair_physics.pmx"), import_physics=True).model_root
        for enabled in (False, True):
            set_physics_enabled(root, enabled)
            self.assertIs(is_physics_enabled(root), enabled)
        self.assertIs(is_physics_enabled(ModelEditor().create_model("pmx20-basic-v1", "モデル")), False)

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

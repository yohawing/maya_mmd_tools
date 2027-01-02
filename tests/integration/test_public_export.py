"""Maya checks for the export functions called from Python."""
from dataclasses import replace
from pathlib import Path
import tempfile

from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.io import MMDExportException, export_model, export_vmd, export_vpd, import_model, import_vmd
from mmd_tools.model_editor import ModelEditor
from mmd_tools.physics import delete_rigid_body, read_physics_joints, read_rigid_bodies
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = str(ROOT / "tests/data/yw_test_model.pmx")
MOTION = str(ROOT / "tests/data/yw_test_model_control_rig_bone_morph.vmd")
CAMERA = str(ROOT / "tests/data/test_camera_light.vmd")


class TestPublicExport(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def _import(self):
        return import_model(MODEL, scale=0.1, import_physics=False).model_root

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def _path(self, name):
        return self.folder / name

    def test_model_motion_and_pose_are_written(self):
        root = self._import()
        import_vmd(MOTION, root)
        result = export_model(self._path("out.pmx"), root, acknowledge_warnings=True)
        self.assertTrue(result.succeeded)
        self.assertEqual(
            [bone.name for bone in parse_mmd_file(str(self._path("out.pmx"))).bones],
            [bone.name for bone in parse_mmd_file(MODEL).bones],
        )
        export_vmd(self._path("out.vmd"), root, frame_range=(0, 5), model_name="name", acknowledge_warnings=True)
        motion = parse_mmd_file(str(self._path("out.vmd")))
        self.assertEqual(motion.header.model_name, "name")
        self.assertEqual({frame.frame_number for frame in motion.bone_frames} - set(range(6)), set())
        export_vpd(self._path("out.vpd"), root, model_file="other.osm")
        self.assertIn("other.osm;", self._path("out.vpd").read_text(encoding="cp932"))

    def test_model_is_written_at_its_original_size(self):
        """Every length in the PMX survives an import at another scale."""
        folder = ROOT / "tests/data"
        for name in ("yw_test_model.pmx", "mmt_test_model.pmx", "test_morph_model.pmx"):
            source = parse_mmd_file(str(folder / name))
            root = import_model(folder / name, scale=0.1).model_root
            export_model(self._path(name), root, acknowledge_warnings=True)
            written = parse_mmd_file(str(self._path(name)))
            for kind, fields in {
                "bones": ("position", "connect_position_offset"),
                "rigid_bodies": ("position", "size"),
                "joints": ("position", "translation_limit_min", "translation_limit_max"),
            }.items():
                actual, expected = getattr(written, kind), getattr(source, kind)
                self.assertEqual(len(actual), len(expected), (name, kind))
                for item, original in zip(actual, expected):
                    for field in fields:
                        self._assert_close(getattr(item, field), getattr(original, field), (name, kind, field))
            for axis in range(3):
                for pick in (min, max):
                    self.assertAlmostEqual(
                        pick(vertex.position[axis] for vertex in written.vertices),
                        pick(vertex.position[axis] for vertex in source.vertices),
                        places=3,
                    )
            for morph, original in zip(written.morphs, source.morphs):
                self.assertEqual(morph.name, original.name)
                for field in ("position_offset", "translation"):
                    actual, expected = (
                        max((abs(value) for offset in item.offsets for value in offset.get(field, ())), default=0)
                        for item in (morph, original)
                    )
                    self.assertAlmostEqual(actual, expected, places=3, msg=(name, morph.name, field))

    def _assert_close(self, actual, expected, label):
        for value, source_value in zip(actual, expected):
            self.assertAlmostEqual(value, source_value, places=3, msg=label)

    def test_camera_needs_no_model(self):
        import_vmd(CAMERA)
        source = parse_mmd_file(CAMERA)
        export_vmd(self._path("keys.vmd"), export_target="camera", export_strategy="preserve_keys")
        written = parse_mmd_file(str(self._path("keys.vmd")))
        self.assertEqual(
            [frame.frame_number for frame in written.camera_frames],
            sorted({frame.frame_number for frame in source.camera_frames}),
        )
        for actual, expected in zip(written.camera_frames, source.camera_frames):
            self.assertAlmostEqual(actual.distance, expected.distance, places=3)
            for value, source_value in zip(actual.position, expected.position):
                self.assertAlmostEqual(value, source_value, places=3)
        export_vmd(self._path("camera.vmd"))
        self.assertTrue(parse_mmd_file(str(self._path("camera.vmd"))).camera_frames)

    def test_failures_raise_with_the_reason(self):
        root = self._import()
        for call in (
            lambda: export_model("out.vmd", root),
            lambda: export_vmd("out.pmx", root),
            lambda: export_vpd("out.vmd", root),
        ):
            with self.assertRaisesRegex(MMDExportException, "file name"):
                call()
        for call in (
            lambda path: export_model(path("a.pmx"), "missing"),
            lambda path: export_vmd(path("a.vmd"), "missing"),
            lambda path: export_vpd(path("a.vpd"), "missing"),
            lambda path: export_vmd(path("a.vmd"), root, export_strategy="preserve_keys"),
            lambda path: export_vmd(path("a.vmd"), export_target="character"),
        ):
            with self.assertRaises(MMDExportException) as raised:
                call(self._path)
            self.assertFalse(raised.exception.result.succeeded)
            self.assertNotIn("acknowledge_warnings", str(raised.exception))
            reason = next(issue.reason for issue in raised.exception.result.issues if issue.blocking)
            self.assertIn(reason, str(raised.exception))

    def test_warnings_can_be_accepted(self):
        root = import_model(MODEL).model_root
        import_vmd(MOTION, root)
        # Joints without a rigid body, and a bone name that VMD cannot store.
        node = read_physics_joints(root)[0].rigid_body_a_node
        delete_rigid_body(root, next(body for body in read_rigid_bodies(root) if body.maya_node == node))
        editor = ModelEditor()
        editor.update_bone(root, replace(editor.read_bone(root, "左足ＩＫ"), name="\U0001f9b6"))
        for export, name, reason in ((export_model, "a.pmx", "missing rigid body"), (export_vmd, "a.vmd", "CP932")):
            with self.subTest(name):
                with self.assertRaisesRegex(MMDExportException, f"{reason}.*acknowledge_warnings=True") as raised:
                    export(self._path(name), root)
                self.assertFalse(raised.exception.result.succeeded)
                self.assertFalse(self._path(name).exists())
                self.assertTrue(export(self._path(name), root, acknowledge_warnings=True).succeeded)

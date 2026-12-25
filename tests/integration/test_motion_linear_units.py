"""Motion import and export must not depend on the scene's linear unit."""

from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_vmd_prepare_backend import create_maya_bake_timeline_vmd_action
from mmd_tools.converters.vmd_scene_collector import VmdSceneCollector
from mmd_tools.converters.vpd_scene_collector import VpdSceneCollector
from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.io.vpd_importer import import_vpd_file
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL = str(DATA / "mmt_test_model.pmx")
MOTION = str(DATA / "mmt_test_model_test_motion.vmd")
POSE = """Vocaloid Pose Data file

mmt_test_model.osm;
1;

Bone0{センター
  1.000000,2.000000,3.000000;
  0.000000,0.000000,0.000000,1.000000;
}
"""
CAMERA = str(DATA / "test_camera_light.vmd")


class TestMotionLinearUnits(MayaTestBase):
    """Compare each motion route between centimeter and meter scenes."""

    def _in_unit(self, unit, measure):
        cmds.file(new=True, force=True)
        previous = cmds.currentUnit(query=True, linear=True)
        cmds.currentUnit(linear=unit)
        try:
            return measure()
        finally:
            cmds.currentUnit(linear=previous)

    def _assert_unit_independent(self, measure):
        expected = self._in_unit("cm", measure)
        actual = self._in_unit("m", measure)
        self.assertTrue(expected)
        self.assertEqual(set(actual), set(expected))
        for key, values in expected.items():
            for value, target in zip(actual[key], values):
                self.assertAlmostEqual(value, target, delta=2e-3, msg=str(key))

    @staticmethod
    def _joints(root):
        return {
            cmds.getAttr(f"{joint}.mmd_bone_name"): joint
            for joint in cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
            if cmds.attributeQuery("mmd_bone_name", node=joint, exists=True)
        }

    def _measure_vmd(self, control_rig):
        root = import_mmd_file(MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig})
        options = {"target_model": root, "pmx_path": MODEL, "create_mmd_control_rig": control_rig}
        import_mmd_file(MOTION, options=options)
        output = self.get_temp_filename("out.vmd")
        result = create_maya_bake_timeline_vmd_action().execute_one_shot(
            {
                "file_path": output,
                "options": {
                    "target_model": root,
                    "current_model_root": root,
                    "frame_range": (0, 30),
                    "export_strategy": "bake_timeline",
                },
            },
            acknowledge_warnings=True,
            write_report=False,
        )
        self.assertTrue(result.succeeded, result.error)
        frames = {
            (frame.bone_name, frame.frame_number): tuple(frame.position)
            for frame in parse_mmd_file(output).bone_frames
        }
        self.assertTrue(any(abs(value) > 0.1 for position in frames.values() for value in position))
        return frames

    def test_vmd_export_from_native_rig(self):
        self._assert_unit_independent(lambda: self._measure_vmd(False))

    def test_vmd_export_from_control_rig(self):
        self._assert_unit_independent(lambda: self._measure_vmd(True))

    def _measure_vpd(self, authored):
        root = import_mmd_file(MODEL, options={"setup_rig": False})
        joints = self._joints(root)
        if authored:
            # Models authored in Maya only carry the PMX rest position.
            for joint in joints.values():
                cmds.deleteAttr(f"{joint}.mmd_vmd_bind_translate")
        path = Path(self.get_temp_filename("pose.vpd"))
        path.write_bytes(POSE.replace("\n", "\r\n").encode("cp932"))
        import_vpd_file(parse_mmd_file(str(path)), str(path), {"target_model": root})
        values = {
            name: cmds.getAttr(f"{joint}.worldMatrix[0]")[12:15] for name, joint in joints.items()
        }
        payload = VpdSceneCollector().collect({"target_model": root})
        for bone in payload["bones"]:
            values["export", bone["name"]] = bone["translation"]
        moved = values["export", "センター"]
        for value, target in zip(moved, (1.0, 2.0, 3.0)):
            self.assertAlmostEqual(value, target, places=3)
        return values

    def test_vpd_round_trip(self):
        for authored in (False, True):
            with self.subTest(authored=authored):
                self._assert_unit_independent(lambda: self._measure_vpd(authored))

    def _measure_camera(self):
        import_mmd_file(CAMERA, options={})
        cameras = [
            cmds.listRelatives(shape, parent=True, fullPath=True)[0]
            for shape in cmds.ls(type="camera", long=True)
            if not cmds.camera(shape, query=True, startupCamera=True)
        ]
        frames = VmdSceneCollector().collect_camera_frames(cameras, 0, 10000)
        return {frame["frame_number"]: (frame["distance"], *frame["position"]) for frame in frames}

    def test_camera_export(self):
        self._assert_unit_independent(self._measure_camera)

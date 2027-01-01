"""VPD poses on a model whose IK and append solvers drive the joints."""

from pathlib import Path

from maya import cmds

from mmd_tools.converters.vpd_scene_collector import VpdSceneCollector
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.core.mmd_control_rig_motion import restore_mmd_control_rig, setup_mmd_control_rig
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.io.vpd_importer import import_vpd
from tests.common.maya_test_base import MayaTestBase

MODEL = str(Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx")


class TestVpdRiggedModel(MayaTestBase):
    """Bones driven by a solver hold their own motion in a VPD."""

    def setUp(self):
        super().setUp()
        self.root = import_mmd_file(MODEL, options={"setup_rig": True, "import_physics": False})
        self.joints = {
            cmds.getAttr(f"{joint}.mmd_bone_name"): joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
            if cmds.attributeQuery("mmd_bone_name", node=joint, exists=True)
        }

    def _driver(self, name):
        plugs = [f"{self.joints[name]}.rotate{axis}" for axis in ("", "X")]
        return cmds.nodeType(cmds.listConnections(plugs, source=True, destination=False)[0])

    def _drop(self, pose, **options):
        lines = ["Vocaloid Pose Data file", "", "model.osm;", f"{len(pose)};", ""]
        for index, (name, (position, rotation)) in enumerate(pose.items()):
            lines += [
                f"Bone{index}{{{name}",
                "  " + ",".join(f"{value:.6f}" for value in position) + ";",
                "  " + ",".join(f"{value:.6f}" for value in rotation) + ";",
                "}",
                "",
            ]
        path = Path(self.get_temp_filename("pose.vpd"))
        path.write_bytes("\r\n".join(lines).encode("cp932"))
        self.assertEqual(import_vpd(str(path), self.root, **options), len(pose))

    def _exported(self):
        payload = VpdSceneCollector().collect({"target_model": self.root})
        return {bone["name"]: (bone["translation"], bone["rotation"]) for bone in payload["bones"]}

    def _assert_pose(self, pose):
        rest = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        for name, (position, rotation) in self._exported().items():
            expected_position, expected_rotation = pose.get(name, rest)
            with self.subTest(bone=name):
                for value, target in zip(position, expected_position):
                    self.assertAlmostEqual(value, target, delta=1e-3)
                dot = sum(a * b for a, b in zip(rotation, expected_rotation))
                self.assertAlmostEqual(abs(dot), 1.0, delta=1e-5)

    def test_pose_round_trips_through_solver_inputs(self):
        self.assertEqual(self._driver("左ひざ"), "mmdCcdIk")
        self.assertEqual(self._driver("左足D"), "mmdAppend")
        pose = {
            "センター": ((1.0, -2.0, 0.5), (0.0, 0.0, 0.0, 1.0)),
            "左足ＩＫ": ((0.5, 1.0, -1.0), (0.0, 0.0, 0.0, 1.0)),
            "左足": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926)),
            "左ひざ": ((0.0, 0.0, 0.0), (0.258819, 0.0, 0.0, 0.965926)),
            "左足D": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.173648, 0.984808)),
        }
        self._drop(pose)
        self._assert_pose(pose)
        cmds.currentTime(20)
        self._assert_pose(pose)
        self._drop(pose)
        self._assert_pose(pose)
        for name in ("左足", "右足", "左足D", "右足D"):
            self.assertIn(self._driver(name), {"mmdCcdIk", "mmdAppend"}, name)

    def test_export_leaves_out_the_append_motion(self):
        cmds.setAttr(f"{self.joints['センター']}.translateY", cmds.getAttr(f"{self.joints['センター']}.translateY") - 3)
        self.assertGreater(abs(cmds.getAttr(f"{self.joints['左ひざD']}.rotateX")), 5.0)
        _position, rotation = self._exported()["左ひざD"]
        self.assertAlmostEqual(abs(rotation[3]), 1.0, delta=1e-5)

    def test_pose_without_keys_is_one_undo_step(self):
        before = self._exported()
        pose = {"センター": ((1.0, -2.0, 0.5), (0.0, 0.0, 0.0, 1.0)),
                "左足": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926))}
        cmds.undoInfo(state=True)
        self._drop(pose, create_keyframe=False)
        self._assert_pose(pose)
        self.assertFalse(cmds.ls(type=("animCurve", "animLayer")))
        cmds.undo()
        self.assertEqual(self._exported(), before)

    def test_pose_is_refused_while_a_control_rig_drives_the_model(self):
        setup_mmd_control_rig(self.root)
        before = set(cmds.ls())
        with self.assertRaisesRegex(MMDImportException, "Control Rig"):
            self._drop({"首": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926))})
        self.assertEqual(set(cmds.ls()), before)
        restore_mmd_control_rig(self.root)
        self._drop({"首": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926))})

"""VPD poses on a model whose IK and append solvers drive the joints."""

from pathlib import Path

from maya import cmds

from mmd_tools.converters.vpd_scene_collector import VpdSceneCollector
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.control_rig.motion import restore_mmd_control_rig, setup_mmd_control_rig
from mmd_tools.io.mmd_importer import import_mmd_file, import_vmd
from mmd_tools.io.vpd_importer import import_vpd
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL = str(DATA / "yw_test_model.pmx")
MOTION = str(DATA / "yw_test_model_control_rig_bone_morph.vmd")


class TestVpdRiggedModel(MayaTestBase):
    """Bones driven by a solver hold their own motion in a VPD."""

    def setUp(self):
        super().setUp()
        self._import()

    def _import(self, **options):
        self.root = import_mmd_file(MODEL, options={"setup_rig": True, "import_physics": False, **options})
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

    def test_pose_movement_follows_the_import_scale(self):
        cmds.file(new=True, force=True)
        self._import(scale=0.1)
        center = f"{self.joints['センター']}.translate"
        rest = cmds.getAttr(center)[0]
        pose = {
            "センター": ((1.0, -2.0, 0.5), (0.0, 0.0, 0.0, 1.0)),
            "左足ＩＫ": ((0.5, 1.0, -1.0), (0.0, 0.0, 0.0, 1.0)),
        }
        self._drop(pose)
        for value, start, moved in zip(cmds.getAttr(center)[0], rest, (0.1, -0.2, -0.05)):
            self.assertAlmostEqual(value - start, moved, places=5)
        self._assert_pose(pose)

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

    def _world_matrices(self, frames):
        result = {}
        for frame in frames:
            cmds.currentTime(frame)
            result[frame] = {joint: cmds.getAttr(f"{joint}.worldMatrix[0]") for joint in self.joints.values()}
        return result

    def test_pose_changes_only_its_frame_of_a_motion(self):
        pose = {
            "センター": ((1.0, -2.0, 0.5), (0.0, 0.0, 0.0, 1.0)),
            "左足ＩＫ": ((0.5, 1.0, -1.0), (0.0, 0.0, 0.0, 1.0)),
            "首": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926)),
        }
        frames = (0, 2, 3, 4, 6, 7, 8, 10)
        for use_layers in (False, True):
            with self.subTest(use_layers=use_layers):
                cmds.file(new=True, force=True)
                self.setUp()
                import_vmd(MOTION, self.root, pmx_path=MODEL, use_animation_layers=use_layers)
                before = self._world_matrices(frames)
                # Neighbouring frames share a guard key, and the last one fills a gap between posed frames.
                for frame in (7, 8, 3):
                    cmds.currentTime(frame)
                    self._drop(pose)
                after = self._world_matrices(frames)
                for frame in frames:
                    change = max(
                        abs(a - b)
                        for joint, matrix in before[frame].items()
                        for a, b in zip(matrix, after[frame][joint])
                    )
                    if frame in (3, 7, 8):
                        self.assertGreater(change, 0.5, frame)
                        cmds.currentTime(frame)
                        exported = self._exported()
                        for name, (position, rotation) in pose.items():
                            for value, target in zip(exported[name][0], position):
                                self.assertAlmostEqual(value, target, delta=1e-3)
                            dot = sum(a * b for a, b in zip(exported[name][1], rotation))
                            self.assertAlmostEqual(abs(dot), 1.0, delta=1e-5)
                    else:
                        self.assertLess(change, 1e-3, frame)

    def test_pose_is_refused_while_a_control_rig_drives_the_model(self):
        setup_mmd_control_rig(self.root)
        before = set(cmds.ls())
        with self.assertRaisesRegex(MMDImportException, "Control Rig") as raised:
            self._drop({"首": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926))})
        self.assertEqual(raised.exception.reason_code, "vpd_control_rig")
        self.assertEqual(set(cmds.ls()), before)
        restore_mmd_control_rig(self.root)
        self._drop({"首": ((0.0, 0.0, 0.0), (0.0, 0.258819, 0.0, 0.965926))})

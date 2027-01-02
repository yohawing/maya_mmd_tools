"""Reading motions again must give the same result as reading them once."""

import math
import struct
from pathlib import Path
from unittest.mock import patch

from maya import cmds

from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.core.vmd_data import VmdBoneFrame, VmdData, VmdMorphFrame
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.control_rig.builder import MmdControlRigBuildError
from mmd_tools.control_rig.motion import (
    read_mmd_control_rig_metadata,
    restore_and_remove_mmd_control_rig,
    restore_mmd_control_rig,
    setup_mmd_control_rig,
)
from mmd_tools.io.mmd_importer import import_mmd_file, import_vmd
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL = str(DATA / "mmt_test_model.pmx")
MOTION = str(DATA / "mmt_test_model_test_motion.vmd")
MORPH_MODEL = str(DATA / "for_unit_test" / "test_vmd_morph_real_gate.pmx")
MORPH_MOTION = str(DATA / "for_unit_test" / "test_vmd_morph_real_gate.vmd")
RIG_MORPH_MODEL = str(DATA / "yw_test_model_control_rig_bone_morph.pmx")
RIG_MORPH_MOTION = str(DATA / "yw_test_model_control_rig_bone_morph.vmd")


class TestVmdReimport(MayaTestBase):
    """Import motions repeatedly on one model and compare the evaluated pose."""

    def _pose(self, root, frame):
        cmds.currentTime(frame)
        return {
            joint.rsplit("|", 1)[-1]: cmds.getAttr(f"{joint}.worldMatrix[0]")
            for joint in cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
        }

    def _assert_same_pose(self, actual, expected):
        self.assertEqual(set(actual), set(expected))
        for joint, matrix in expected.items():
            for value, target in zip(actual[joint], matrix):
                self.assertAlmostEqual(value, target, delta=1e-3, msg=joint)

    def test_same_motion_without_layers_keeps_rotations(self):
        for control_rig in (False, True):
            for clear in (False, True):
                with self.subTest(control_rig=control_rig, clear=clear):
                    cmds.file(new=True, force=True)
                    root = import_mmd_file(MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig})
                    options = {
                        "target_model": root,
                        "pmx_path": MODEL,
                        "use_mmd_control_rig": control_rig,
                        "use_animation_layers": False,
                        "clear_existing_motion": clear,
                    }
                    import_mmd_file(MOTION, options=dict(options))
                    expected = self._pose(root, 5)
                    import_mmd_file(MOTION, options=dict(options))
                    self._assert_same_pose(self._pose(root, 5), expected)

    def test_replacing_a_layered_motion_with_morphs_keeps_one_layer(self):
        """The layer that drives the morph controller survives clearing and is keyed again."""
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                cmds.file(new=True, force=True)
                root = import_mmd_file(
                    RIG_MORPH_MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig}
                )
                options = {
                    "pmx_path": RIG_MORPH_MODEL,
                    "use_mmd_control_rig": control_rig,
                    "use_animation_layers": True,
                }
                rest = self._pose(root, 0)
                import_vmd(RIG_MORPH_MOTION, root, **options)
                end = cmds.playbackOptions(query=True, max=True)
                expected = [self._pose(root, frame) for frame in (0, end / 2, end)]
                self.assertNotEqual(expected[1], rest)
                layers = cmds.ls(type="animLayer")
                import_vmd(RIG_MORPH_MOTION, root, clear_existing_motion=True, **options)
                for frame, pose in zip((0, end / 2, end), expected):
                    self._assert_same_pose(self._pose(root, frame), pose)
                self.assertEqual(cmds.ls(type="animLayer"), layers)

    def _other_motion(self):
        """Write a motion whose bones, IK switches and key times differ from RIG_MORPH_MOTION."""
        motion = VmdData().parse_file(RIG_MORPH_MOTION)
        for frame in motion.bone_frames:
            frame.position = tuple(value * 0.5 for value in frame.position)
            x, y, z, w = frame.rotation
            frame.rotation = (-x, -y, -z, w)
            frame.frame_number += 2 if frame.frame_number else 0
        path = self.get_temp_filename("other.vmd")
        motion.write_file(path)
        return path

    def _import_rig_model(self):
        cmds.file(new=True, force=True)
        return import_mmd_file(RIG_MORPH_MODEL, options={"setup_rig": True})

    def test_motion_replaced_under_a_control_rig_stays_after_deleting_the_rig(self):
        """The rig shows the new motion, and the bones keep it without the rig."""
        other = self._other_motion()
        frames = (0, 3, 7, 20, 30)
        for layers in (True, False):
            options = {"pmx_path": RIG_MORPH_MODEL, "use_animation_layers": layers}
            root = self._import_rig_model()
            import_vmd(other, root, **options)
            expected = [self._pose(root, frame) for frame in frames]
            for restored_first in (False, True):
                with self.subTest(layers=layers, restored_first=restored_first):
                    root = self._import_rig_model()
                    import_vmd(RIG_MORPH_MOTION, root, **options)
                    setup_mmd_control_rig(root)
                    if restored_first:
                        restore_mmd_control_rig(root)
                    import_vmd(other, root, clear_existing_motion=True, **options)
                    self.assertEqual(
                        read_mmd_control_rig_metadata(root)["state"], "ATTACHED" if restored_first else "EDIT"
                    )
                    if restored_first:
                        setup_mmd_control_rig(root)
                    for frame, pose in zip(frames, expected):
                        self._assert_same_pose(self._pose(root, frame), pose)
                    restore_and_remove_mmd_control_rig(root)
                    for frame, pose in zip(frames, expected):
                        self._assert_same_pose(self._pose(root, frame), pose)

    def test_failed_replacement_reconnects_the_control_rig(self):
        """A late failure must not leave the rig in the scene without driving the model."""
        root = self._import_rig_model()
        import_vmd(RIG_MORPH_MOTION, root, pmx_path=RIG_MORPH_MODEL)
        setup_mmd_control_rig(root)
        with patch.object(VmdConverter, "_convert_morph_animation", side_effect=RuntimeError("forced")):
            with self.assertRaises(MMDImportException):
                import_vmd(self._other_motion(), root, pmx_path=RIG_MORPH_MODEL, clear_existing_motion=True)
        self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "EDIT")

    def test_rig_can_leave_after_motion_was_replaced_on_its_controls(self):
        """Importing straight onto the rig deletes the curves that Setup recorded."""
        for layers in (True, False):
            with self.subTest(layers=layers):
                root = self._import_rig_model()
                options = {"pmx_path": RIG_MORPH_MODEL, "use_animation_layers": layers}
                import_vmd(RIG_MORPH_MOTION, root, **options)
                setup_mmd_control_rig(root)
                import_vmd(
                    self._other_motion(), root, clear_existing_motion=True, use_mmd_control_rig=True, **options
                )
                self.assertTrue(restore_and_remove_mmd_control_rig(root))

    def test_layered_motion_is_replaced_directly_onto_a_new_rig(self):
        """Clearing keeps the morph layer, whose bone channels then have no curves."""
        poses, other = [], self._other_motion()
        for rig_first in (True, False):
            root = self._import_rig_model()
            options = {"pmx_path": RIG_MORPH_MODEL, "use_animation_layers": True}
            import_vmd(RIG_MORPH_MOTION, root, **options)
            before = self._pose(root, 20)
            if rig_first:
                setup_mmd_control_rig(root)
            import_vmd(other, root, clear_existing_motion=True, use_mmd_control_rig=True, **options)
            self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "EDIT")
            poses.append(self._pose(root, 20))
            self.assertNotEqual(poses[-1], before)
        self._assert_same_pose(poses[1], poses[0])

    def test_stacked_motions_are_all_cleared(self):
        """Setup names the layers as its reason to refuse, and clearing removes each of them."""
        other = self._other_motion()
        root = self._import_rig_model()
        import_vmd(other, root, pmx_path=RIG_MORPH_MODEL)
        expected = self._pose(root, 20)
        root = self._import_rig_model()
        import_vmd(RIG_MORPH_MOTION, root, pmx_path=RIG_MORPH_MODEL)
        import_vmd(other, root, pmx_path=RIG_MORPH_MODEL)
        stacked, nodes = self._pose(root, 20), set(cmds.ls())
        with self.assertRaises(MmdControlRigBuildError) as refused:
            setup_mmd_control_rig(root)
        self.assertEqual(refused.exception.reason_code, "rig_layer")
        self.assertEqual(set(cmds.ls()), nodes)
        self._assert_same_pose(self._pose(root, 20), stacked)

        import_vmd(other, root, pmx_path=RIG_MORPH_MODEL, clear_existing_motion=True)
        self._assert_same_pose(self._pose(root, 20), expected)
        self.assertEqual(cmds.ls(type="animLayer"), ["BaseAnimation", "VMD_Motion"])
        self.assertEqual(len(cmds.ls(type="mmdMorphController")), 1)
        setup_mmd_control_rig(root)

    def test_ik_switches_step_again_after_replacing_a_motion(self):
        """VMD holds the IK state until its next key, on a reused curve as well."""
        for control_rig in (False, True):
            for layers in (False, True):
                with self.subTest(control_rig=control_rig, layers=layers):
                    cmds.file(new=True, force=True)
                    root = import_mmd_file(
                        RIG_MORPH_MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig}
                    )
                    options = {
                        "pmx_path": RIG_MORPH_MODEL,
                        "use_mmd_control_rig": control_rig,
                        "use_animation_layers": layers,
                    }

                    def states(frames=(0, 5, 6, 10, 11, 12, 19, 20)):
                        return {
                            cmds.getAttr(f"{node}.mmd_ik_bone_name"): [
                                bool(cmds.getAttr(f"{node}.enabled", time=frame)) for frame in frames
                            ]
                            for node in cmds.ls(type="mmdCcdIk")
                        }

                    import_vmd(RIG_MORPH_MOTION, root, **options)
                    expected = states()
                    self.assertEqual(expected["右足ＩＫ"], [True] * 5 + [False] * 3)
                    import_vmd(RIG_MORPH_MOTION, root, clear_existing_motion=True, **options)
                    self.assertEqual(states(), expected)

                    # A motion without IK keys leaves every IK on.
                    still = VmdData()
                    frame = VmdBoneFrame()
                    frame.bone_name, frame.position, frame.rotation = "センター", (0.0,) * 3, (0.0, 0.0, 0.0, 1.0)
                    still.bone_frames.append(frame)
                    path = self.get_temp_filename("still.vmd")
                    still.write_file(path)
                    cmds.currentTime(20)
                    import_vmd(path, root, clear_existing_motion=True, **options)
                    self.assertEqual(states((20,)), {name: [True] for name in expected})

    def _renamed_model(self, source, names):
        """Copy a PMX and replace length-prefixed names."""
        data = Path(source).read_bytes()
        encoding = "utf-8" if data[9] else "utf-16-le"
        for old, new in names.items():
            old_bytes, new_bytes = (
                struct.pack("<i", len(name.encode(encoding))) + name.encode(encoding) for name in (old, new)
            )
            self.assertIn(old_bytes, data)
            data = data.replace(old_bytes, new_bytes, 1)
        path = self.get_temp_filename("renamed.pmx")
        Path(path).write_bytes(data)
        return path

    def test_track_names_cut_to_fifteen_bytes_reach_long_morph_names(self):
        name = "とても長い表情の名前"
        model = self._renamed_model(MORPH_MODEL, {"vertex_leaf": name})
        root = import_mmd_file(model, options={"setup_rig": True, "import_morphs": True})
        motion = VmdData()
        for number, value in ((0, 0.0), (10, 1.0)):
            frame = VmdMorphFrame()
            frame.morph_name, frame.frame_number, frame.value = name, number, value
            motion.morph_frames.append(frame)
        path = self.get_temp_filename("morph.vmd")
        motion.write_file(path)
        import_mmd_file(path, options={"target_model": root, "pmx_path": model})
        controller = cmds.listConnections(f"{root}.mmd_morph_controller", source=True, destination=False)[0]
        cmds.currentTime(10)
        weights = cmds.getAttr(f"{controller}.inputWeight", multiIndices=True) or []
        self.assertIn(1.0, [cmds.getAttr(f"{controller}.inputWeight[{index}]") for index in weights])

    def test_cleared_layer_import_keeps_morph_weights(self):
        root = import_mmd_file(MORPH_MODEL, options={"setup_rig": True, "import_morphs": True})
        options = {
            "target_model": root,
            "pmx_path": MORPH_MODEL,
            "use_animation_layers": True,
            "clear_existing_motion": True,
        }
        controller = cmds.listConnections(f"{root}.mmd_morph_controller", source=True, destination=False)[0]
        # A non-zero expression on the current frame must not become the base of the new motion.
        cmds.currentTime(10)
        for _ in range(3):
            import_mmd_file(MORPH_MOTION, options=dict(options))
            cmds.currentTime(10)
            self.assertAlmostEqual(cmds.getAttr(f"{controller}.inputWeight[0]"), 0.75, places=5)

    def _bone_motion(self, filename, bone, position, half_angle, base=None):
        """Write a motion that moves one bone from rest, on top of an optional motion."""
        motion = VmdData().parse_file(base) if base else VmdData()
        axis = math.sin(half_angle) / math.sqrt(3.0)
        for number, value, rotation in (
            (0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
            (10, position, (axis, axis, axis, math.cos(half_angle))),
        ):
            frame = VmdBoneFrame()
            frame.bone_name, frame.frame_number = bone, number
            frame.position, frame.rotation = value, rotation
            motion.bone_frames.append(frame)
        path = self.get_temp_filename(filename)
        motion.write_file(path)
        return path

    def test_cleared_layer_import_keeps_bone_morph_rotations(self):
        motion = self._bone_motion("turn.vmd", "gate_bone", (0.0, 0.0, 0.0), 0.6, base=MORPH_MOTION)
        root = import_mmd_file(MORPH_MODEL, options={"setup_rig": True, "import_morphs": True})
        options = {
            "target_model": root,
            "pmx_path": MORPH_MODEL,
            "use_animation_layers": True,
            "clear_existing_motion": True,
        }
        import_mmd_file(motion, options=dict(options))
        expected = self._pose(root, 10)
        import_mmd_file(motion, options=dict(options))
        self._assert_same_pose(self._pose(root, 10), expected)

    def test_cleared_bone_morph_joint_returns_to_rest(self):
        first = self._bone_motion("first.vmd", "gate_bone", (1.0, 2.0, 3.0), 0.6)
        second = self._bone_motion("second.vmd", "root", (0.0, 0.0, 0.0), 0.0)
        for layers in (False, True):
            with self.subTest(use_animation_layers=layers):
                cmds.file(new=True, force=True)
                root = import_mmd_file(MORPH_MODEL, options={"setup_rig": True, "import_morphs": True})
                expected = self._pose(root, 10)
                options = {
                    "target_model": root,
                    "pmx_path": MORPH_MODEL,
                    "use_animation_layers": layers,
                    "clear_existing_motion": True,
                }
                import_mmd_file(first, options=dict(options))
                import_mmd_file(second, options=dict(options))
                self._assert_same_pose(self._pose(root, 10), expected)

    def test_motion_without_matching_tracks_keeps_the_existing_motion(self):
        other = self._bone_motion("other.vmd", "存在しない骨", (1.0, 0.0, 0.0), 0.3)
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                cmds.file(new=True, force=True)
                root = import_mmd_file(MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig})
                options = {"pmx_path": MODEL, "use_mmd_control_rig": control_rig}
                import_vmd(MOTION, root, **options)
                expected = self._pose(root, 5)
                with self.assertRaises(MMDImportException) as caught:
                    import_vmd(other, root, clear_existing_motion=True, **options)
                self.assertEqual(caught.exception.reason_code, "vmd_no_matching_tracks")
                self._assert_same_pose(self._pose(root, 5), expected)

    def test_bone_names_longer_than_fifteen_bytes_are_reported(self):
        name = "とても長いボーン名前"
        model = self._renamed_model(MODEL, {"左ダミー": name})
        motion = self._bone_motion("long.vmd", name, (3.0, 0.0, 0.0), 0.0)
        for control_rig in (False, True):
            with self.subTest(control_rig=control_rig):
                cmds.file(new=True, force=True)
                root = import_mmd_file(model, options={"setup_rig": True, "create_mmd_control_rig": control_rig})
                result = import_vmd(motion, root, pmx_path=model, use_mmd_control_rig=control_rig)
                reported = [item["bones"] for item in result.warnings if item["code"] == "vmd_bone_name_too_long"]
                self.assertEqual(reported, [[name]])

    def test_clearing_on_a_moved_frame_returns_every_bone_to_rest(self):
        still = self._bone_motion("still.vmd", "センター", (0.0, 0.0, 0.0), 0.0)
        for control_rig in (False, True):
            for layers in (False, True):
                with self.subTest(control_rig=control_rig, use_animation_layers=layers):
                    cmds.file(new=True, force=True)
                    root = import_mmd_file(MODEL, options={"setup_rig": True, "create_mmd_control_rig": control_rig})
                    expected = self._pose(root, 5)
                    options = {
                        "target_model": root,
                        "pmx_path": MODEL,
                        "use_mmd_control_rig": control_rig,
                        "use_animation_layers": layers,
                        "clear_existing_motion": True,
                    }
                    import_mmd_file(MOTION, options=dict(options))
                    cmds.currentTime(5)
                    import_mmd_file(still, options=dict(options))
                    self._assert_same_pose(self._pose(root, 5), expected)

"""Reading motions again must give the same result as reading them once."""

import struct
from pathlib import Path

from maya import cmds

from mmd_tools.core.vmd_data import VmdData, VmdMorphFrame
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL = str(DATA / "mmt_test_model.pmx")
MOTION = str(DATA / "mmt_test_model_test_motion.vmd")
MORPH_MODEL = str(DATA / "for_unit_test" / "test_vmd_morph_real_gate.pmx")
MORPH_MOTION = str(DATA / "for_unit_test" / "test_vmd_morph_real_gate.vmd")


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
                        "create_mmd_control_rig": control_rig,
                        "use_animation_layers": False,
                        "clear_existing_motion": clear,
                    }
                    import_mmd_file(MOTION, options=dict(options))
                    expected = self._pose(root, 5)
                    import_mmd_file(MOTION, options=dict(options))
                    self._assert_same_pose(self._pose(root, 5), expected)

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

"""Clear Existing Motion must leave only the newly imported motion."""

from pathlib import Path

from maya import cmds

from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MORPH_MODEL = str(DATA / "yw_test_model_control_rig_bone_morph.pmx")
MORPH_MOTION = str(DATA / "yw_test_model_control_rig_bone_morph.vmd")


class TestVmdLayerReplace(MayaTestBase):
    """Replace motions that were imported on animation layers."""

    def _import_motion(self, path, model, root, clear=False):
        import_mmd_file(path, options={
            "target_model": root, "pmx_path": model, "use_animation_layers": True, "clear_existing_motion": clear,
        })

    def _pose(self, root, frame=10):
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

    def _replace_with_same_motion(self, frame):
        """Re-import a motion at one current frame and compare with the first import."""
        cmds.currentTime(frame)
        root = import_mmd_file(MORPH_MODEL, options={"setup_rig": True, "import_morphs": True})
        self._import_motion(MORPH_MOTION, MORPH_MODEL, root)
        expected = self._pose(root)
        cmds.currentTime(frame)
        self._import_motion(MORPH_MOTION, MORPH_MODEL, root, clear=True)
        self.assertEqual(len(cmds.ls("VMD_Motion*", type="animLayer")), 1)
        self._assert_same_pose(self._pose(root), expected)

    def test_reused_layer_keeps_rotations(self):
        # The motion's morph weights are zero at frame 0.
        self._replace_with_same_motion(0)

    def test_reused_layer_keeps_morph_weights_at_any_current_frame(self):
        self._replace_with_same_motion(10)

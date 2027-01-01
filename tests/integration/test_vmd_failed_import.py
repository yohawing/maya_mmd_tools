"""A VMD import that fails after clearing must leave the previous motion in place."""

from pathlib import Path
from unittest import mock

from maya import cmds

from mmd_tools.control_rig.motion import (
    mmd_control_rig_driving_controls,
    release_mmd_control_rig_motion,
    setup_mmd_control_rig,
)
from mmd_tools.converters import vmd_converter
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL = str(DATA / "yw_test_model_control_rig_bone_morph.pmx")
FIRST_MOTION = str(DATA / "yw_test_model_control_rig_bone_morph.vmd")
SECOND_MOTION = str(DATA / "yw_test_model_control_rig_vmd.vmd")


class TestVmdFailedImport(MayaTestBase):
    """Fail a replacing import at its last step and compare the scene with the one before."""

    def _pose(self, root):
        pose = {}
        for frame in (0, 10, 20, 30):
            cmds.currentTime(frame)
            for joint in cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True):
                pose[frame, joint] = cmds.getAttr(f"{joint}.worldMatrix[0]")
        return pose

    def _curves(self):
        return {
            curve: (cmds.keyframe(curve, query=True, timeChange=True), cmds.keyTangent(curve, query=True, inAngle=True))
            for curve in cmds.ls(type="animCurve")
        }

    def _check(self, rig=False, layers=False, direct=False, prepare=None, clear=True, failure=None):
        options = {"pmx_path": MODEL, "use_animation_layers": layers}
        root = import_mmd_file(MODEL, options={"setup_rig": True, "import_physics": False})
        import_mmd_file(FIRST_MOTION, options={"target_model": root, **options})
        if rig:
            setup_mmd_control_rig(root)
            # An edit that exists only on the rig.
            control = next(
                name for name in mmd_control_rig_driving_controls(root)
                if cmds.listConnections(f"{name}.rotateX", destination=False)
            )
            cmds.setKeyframe(control, attribute="rotateX", time=10, value=17)
        if prepare:
            prepare(root)
        pose, curves = self._pose(root), self._curves()
        layer_names = cmds.ls(type="animLayer")

        failure = failure or mock.patch.object(
            VmdConverter, "_convert_scene_channels", side_effect=RuntimeError("injected"))
        with failure:
            with self.assertRaises(MMDImportException):
                import_mmd_file(SECOND_MOTION, options={
                    "target_model": root, "clear_existing_motion": clear, "use_mmd_control_rig": direct, **options,
                })

        after = self._pose(root)
        self.assertEqual(pose.keys(), after.keys())
        for key, matrix in pose.items():
            for value, expected in zip(after[key], matrix):
                self.assertAlmostEqual(value, expected, delta=1e-4, msg=str(key))
        self.assertEqual(curves, self._curves())
        self.assertEqual(layer_names, cmds.ls(type="animLayer"))
        self.assertEqual(rig, bool(mmd_control_rig_driving_controls(root)))

    def test_bones(self):
        self._check()

    def test_layers(self):
        self._check(layers=True)

    def test_control_rig(self):
        self._check(rig=True)

    def test_control_rig_layers(self):
        self._check(rig=True, layers=True)

    def test_releasing_the_control_rig_fails(self):
        def release(root):
            release_mmd_control_rig_motion(root)
            raise RuntimeError("injected")

        self._check(rig=True, failure=mock.patch.object(
            vmd_converter, "release_mmd_control_rig_motion", side_effect=release))

    def test_reconnecting_the_control_rig_fails_once(self):
        results = [RuntimeError("injected"), mock.DEFAULT]
        self._check(rig=True, failure=mock.patch.object(
            vmd_converter, "setup_mmd_control_rig", wraps=setup_mmd_control_rig, side_effect=results))

    def test_direct_control_rig_import_without_clearing(self):
        for layers in (False, True):
            with self.subTest(layers=layers):
                cmds.file(new=True, force=True)
                self._check(rig=True, layers=layers, direct=True, clear=False)

    def test_direct_control_rig_import(self):
        self._check(rig=True, direct=True)

    def test_direct_control_rig_import_onto_bones(self):
        self._check(direct=True)

    def test_direct_control_rig_import_layers(self):
        self._check(rig=True, layers=True, direct=True)

    def test_keys_below_and_on_a_users_layer(self):
        def add_keys(root):
            joint = next(
                joint for joint in cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
                if "VMD_Motion" in (cmds.animLayer([f"{joint}.rotateX"], query=True, affectedLayers=True) or [])
            )
            cmds.animLayer("Adjust", weight=0.5)
            cmds.animLayer("Adjust", edit=True, attribute=f"{joint}.rotateX")
            for layer, value in (("BaseAnimation", 5), ("Adjust", 20)):
                for time in (0, 20):
                    cmds.setKeyframe(joint, attribute="rotateX", time=time, value=value + time, animLayer=layer)

        self._check(layers=True, prepare=add_keys)

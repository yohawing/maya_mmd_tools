"""Return to the rest pose after motion, for imported and authored bones."""

import logging
from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.converters.vmd_import_state import (
    _capture_fallback_rest_translates,
    _restore_joints_to_rest,
)
from mmd_tools.converters.vmd_redirected_authoring_proxy import authoring_proxy_channel
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.ui.presenters.animation_presenter import AnimationPresenter
from mmd_tools.ui.rest_pose_transaction import ResetPoseTransaction
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"


class TestRestPoseAfterMotion(MayaTestBase):
    def _authored_joints(self):
        """Create a parent and child bone that only carry PMX rest positions."""
        joints = []
        cmds.select(clear=True)
        for name, rest in (("a", (0.0, 5.0, 0.0)), ("b", (1.0, 8.0, 2.0))):
            joint = cmds.ls(cmds.joint(name=name), long=True)[0]
            cmds.addAttr(joint, longName="mmd_pmx_rest_position", attributeType="double3")
            for axis in "XYZ":
                cmds.addAttr(
                    joint,
                    longName=f"mmd_pmx_rest_position{axis}",
                    attributeType="double",
                    parent="mmd_pmx_rest_position",
                )
            cmds.setAttr(f"{joint}.mmd_pmx_rest_position", *rest)
            joints.append(joint)
        cmds.setAttr(f"{joints[0]}.translate", 0, 5, 0)
        cmds.setAttr(f"{joints[1]}.translate", 1, 3, -2)
        return cmds.ls(joints, long=True)

    def test_clear_restores_joints_outside_the_bind_pose(self):
        first, second = self._authored_joints()
        cmds.select(first, replace=True)
        cmds.dagPose(first, save=True, bindPose=True, selection=True)
        for joint in (first, second):
            cmds.setAttr(f"{joint}.translate", 9, 9, 9)
            cmds.setAttr(f"{joint}.rotate", 10, 20, 30)
        logger = logging.getLogger(__name__)

        fallback = _capture_fallback_rest_translates([first, second], logger)
        _restore_joints_to_rest([first, second], fallback, logger)

        for joint, translate in ((first, (0, 5, 0)), (second, (1, 3, -2))):
            for actual, expected in zip(cmds.getAttr(f"{joint}.translate")[0], translate):
                self.assertAlmostEqual(actual, expected, places=6)
            for actual in cmds.getAttr(f"{joint}.rotate")[0]:
                self.assertAlmostEqual(actual, 0.0, places=6)

    def test_picker_reads_rest_translation_of_authored_bones(self):
        _first, second = self._authored_joints()
        presenter = AnimationPresenter.__new__(AnimationPresenter)
        presenter.maya_adapter = MayaCmdsAdapter()

        self.assertEqual(presenter._mirror_bind_translation(second), (1.0, 3.0, -2.0))
        self.assertEqual(
            presenter._selected_bind_translations([second]), {second: (1.0, 3.0, -2.0)}
        )

    def test_reset_pose_follows_keys_moved_to_the_authoring_proxy(self):
        import_mmd_file(str(DATA / "yw_test_model.pmx"), options={"setup_rig": True, "import_physics": False})
        root = cmds.ls("*.mmd_model_name", objectsOnly=True, long=True)[0]
        import_mmd_file(
            str(DATA / "yw_test_model_control_rig_vmd.vmd"),
            options={"pmx_path": str(DATA / "yw_test_model.pmx"), "bake_mode": False, "target_model": root},
        )
        proxied = [
            destination
            for proxy in cmds.ls("*.mmd_vmd_authoring_proxy", objectsOnly=True)
            for axis in "XYZ"
            for destination in cmds.listConnections(f"{proxy}.rotate{axis}", source=False, plugs=True) or []
            if "inputRotateElement" in destination
        ]
        self.assertTrue(proxied)
        target = cmds.ls(type="joint", long=True)[0]
        cmds.currentTime(15)

        ResetPoseTransaction(
            MayaCmdsAdapter(),
            model_root=root,
            model_uuid=cmds.ls(root, uuid=True)[0],
            targets=[target],
            authored_plugs_by_target={target: tuple(proxied)},
        ).apply()

        for plug in proxied:
            self.assertAlmostEqual(cmds.getAttr(authoring_proxy_channel(plug)), 0.0, places=5)
            self.assertAlmostEqual(cmds.getAttr(plug), 0.0, places=5)

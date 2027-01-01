"""How a VMD export evaluates and watches the scene."""

import unittest

import maya.api.OpenMaya as om
from maya import cmds

from mmd_tools.adapters.maya_vmd_prepare_backend import _evaluate_on_demand
from mmd_tools.services.scene_revision_service import SceneRevisionService
from tests.common.maya_test_base import MayaTestBase


class TestVmdExportEvaluation(MayaTestBase):
    def test_evaluation_mode_is_restored_after_a_failure(self):
        original = cmds.evaluationManager(query=True, mode=True)[0]
        try:
            for mode in ("parallel", "serial", "off"):
                cmds.evaluationManager(mode=mode)
                with self.assertRaises(ValueError):
                    with _evaluate_on_demand(cmds):
                        self.assertEqual(cmds.evaluationManager(query=True, mode=True)[0], "off")
                        raise ValueError
                self.assertEqual(cmds.evaluationManager(query=True, mode=True)[0], mode)
        finally:
            cmds.evaluationManager(mode=original)

    def test_native_watch_reports_edits_but_not_evaluation(self):
        if not hasattr(cmds, "mmdAttributeWatch"):
            self.skipTest("the loaded C++ plug-in has no mmdAttributeWatch")
        source = cmds.createNode("transform", name="source")
        target = cmds.createNode("transform", name="target")
        cmds.setKeyframe(source, attribute="translateX", time=0, value=0)
        cmds.setKeyframe(source, attribute="translateX", time=10, value=5)
        cmds.connectAttr(f"{source}.translateX", f"{target}.translateX")
        nodes = [om.MGlobal.getSelectionListByName(name).getDependNode(0) for name in (source, target)]

        def evaluate():
            for time in range(5):
                cmds.currentTime(time)
                cmds.getAttr(f"{target}.worldMatrix[0]")

        for expected, edit in (
            (False, evaluate),
            (True, lambda: cmds.setAttr(f"{target}.translateY", 3)),
            (True, lambda: cmds.connectAttr(f"{source}.translateY", f"{target}.scaleX")),
            (True, lambda: cmds.addAttr(target, longName="extra")),
        ):
            service = SceneRevisionService()
            watch = service.arm(nodes)
            try:
                self.assertIsNotNone(watch._attribute_watch_id)
                revision = service.current_revision()
                edit()
                self.assertEqual(service.current_revision() != revision, expected)
                self.assertEqual(watch.usable, not expected)
            finally:
                watch.close()


if __name__ == "__main__":
    unittest.main()

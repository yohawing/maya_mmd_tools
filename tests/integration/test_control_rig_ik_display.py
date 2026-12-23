"""Check evaluated curve points independently of the editable IK inputs."""
from maya import cmds
from maya.api import OpenMaya as om

from mmd_tools.core.mmd_control_rig_arm_ik import enable_arm_ik
from tests.common.maya_test_base import MayaTestBase
from tests.integration.test_control_rig_arm_ik import ROOT, create_arm_case
from tests.integration.test_control_rig_leg_bake import _leg_case


def _points(control, space):
    inverse = om.MMatrix(cmds.getAttr(space + ".worldInverseMatrix[0]"))
    points = []
    for shape in cmds.listRelatives(control, shapes=True, noIntermediate=True, fullPath=True):
        selection = om.MSelectionList()
        selection.add(shape)
        curve = om.MFnNurbsCurve(selection.getDagPath(0))
        points.extend(p * inverse for p in curve.cvPositions(om.MSpace.kWorld))
    return points


class TestControlRigIkDisplay(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def _assert_points(self, expected, actual):
        self.assertEqual(len(expected), len(actual))
        for old, new in zip(expected, actual):
            self.assertLess(old.distanceTo(new), 1e-5)

    def _check_follow(self, control, joint, move):
        points = _points(control, joint)
        self.assertTrue(points)
        rotation = cmds.getAttr(control + ".rotate")
        before = cmds.getAttr(joint + ".worldMatrix[0]")
        move()
        self.assertNotEqual(before, cmds.getAttr(joint + ".worldMatrix[0]"))
        self.assertEqual(rotation, cmds.getAttr(control + ".rotate"))
        self.assertTrue(cmds.getAttr(control + ".rotateX", settable=True))
        self._assert_points(points, _points(control, joint))
        cmds.setAttr(control + ".rotateX", rotation[0][0] + 10)
        self.assertAlmostEqual(cmds.getAttr(control + ".rotateX"), rotation[0][0] + 10)
        self._assert_points(points, _points(control, joint))
        self.assertFalse(cmds.cycleCheck(all=True, list=True))

    def test_upper_arm_follows_wrist(self):
        root, _, joints = create_arm_case()
        row = enable_arm_ik(root, "right")
        self._check_follow(row["direction"], joints[0],
                           lambda: cmds.move(0, 1, 1, row["target"], relative=True))

    def test_thigh_follows_animated_foot_and_releases_in_fk(self):
        _, controls, joints = _leg_case("left", ik=True)
        control = controls["leg"]
        self._check_follow(control, joints[0], lambda: cmds.currentTime(7, update=True))
        expected = _points(control, joints[0])
        scene = self.get_temp_filename("ik_follow.ma")
        cmds.file(rename=scene)
        cmds.file(save=True, type="mayaAscii", force=True)
        cmds.file(scene, open=True, force=True)
        for frame in (4, 7, 1, 7):
            cmds.currentTime(frame, update=True)
            self._assert_points(expected, _points(control, joints[0]))
        cmds.setAttr(controls["foot_ik"] + ".ikEnabled", False)
        points = _points(control, control)
        cmds.rotate(15, 0, 0, control, relative=True, objectSpace=True)
        self._assert_points(points, _points(control, control))

"""Rest positions of joints built in Maya, with oriented axes and any scene unit."""

import logging
from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_authoring_factory import build_maya_authoring_composition
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.converters.vmd_import_state import (
    _capture_fallback_rest_translates,
    _restore_joints_to_rest,
    resolve_bind_translate,
)
from tests.common.maya_plugin_setup import load_mmd_tools_plugin
from tests.common.maya_test_base import MayaTestBase


class TestAuthoredRestPosition(MayaTestBase):
    def _in_each_unit(self, check):
        previous = cmds.currentUnit(query=True, linear=True)
        self.addCleanup(cmds.currentUnit, linear=previous)
        for unit, scale in (("cm", 1.0), ("m", 0.01)):
            with self.subTest(unit=unit):
                cmds.file(new=True, force=True)
                cmds.currentUnit(linear=unit)
                load_mmd_tools_plugin(Path(__file__).resolve().parents[2], cmds_module=cmds)
                check(scale)

    @staticmethod
    def _create(template):
        root = MayaModelTemplateInitializer(MayaCmdsAdapter(cmds_module=cmds)).create(
            template, "静止位置", "Rest"
        ).root
        return root, build_maya_authoring_composition(cmds).coordinator

    def _assert_vector(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for value, target in zip(actual, expected):
            self.assertAlmostEqual(value, target, places=5)

    def _assert_bones_match_the_scene(self, bones):
        """Rest positions are internal units and reproduce the unrotated translate."""
        for bone in bones:
            x, y, z = cmds.getAttr(f"{bone.binding_identity}.worldMatrix[0]")[12:15]
            self._assert_vector(bone.rest_position, (x, y, -z))
            self._assert_vector(
                resolve_bind_translate(bone.binding_identity),
                cmds.getAttr(f"{bone.binding_identity}.translate")[0],
            )

    def test_template_size_does_not_depend_on_the_scene_unit(self):
        def check(_scale):
            root, coordinator = self._create("pmx20-semistandard-v1")
            bones = coordinator.read_spec(root).bones
            self.assertGreater(max(bone.rest_position[1] for bone in bones), 5.0)
            self._assert_bones_match_the_scene(bones)

        self._in_each_unit(check)

    def test_oriented_joints_keep_their_place(self):
        def check(scale):
            root, coordinator = self._create("pmx20-basic-v1")
            cmds.select(coordinator.read_spec(root).bones[0].binding_identity)
            chain = [
                cmds.joint(position=[value * scale for value in position])
                for position in ((0, 12, 0), (3, 14, 1), (4, 14, 0))
            ]
            cmds.joint(chain[0], edit=True, orientJoint="xyz", secondaryAxisOrient="yup", children=True)

            coordinator.reset_bones(root, coordinator.plan_bone_reset(root))
            self._assert_bones_match_the_scene(coordinator.read_spec(root).bones)

            cmds.select(chain[1])
            single = cmds.ls(cmds.joint(position=(3 * scale, 16 * scale, 0)), long=True)[0]
            self._assert_bones_match_the_scene([coordinator.register_selected_joint(root, single)])

        self._in_each_unit(check)

    def test_clearing_motion_keeps_joints_that_are_not_mmd_bones(self):
        root, coordinator = self._create("pmx20-basic-v1")
        bone = coordinator.read_spec(root).bones[0].binding_identity
        cmds.dagPose(bone, save=True, bindPose=True, selection=True)
        cmds.select(bone)
        prop = cmds.ls(cmds.joint(name="prop"), long=True)[0]
        cmds.setAttr(f"{prop}.rotate", 10, 20, 30)
        logger = logging.getLogger(__name__)

        joints = [bone, prop]
        _restore_joints_to_rest(joints, _capture_fallback_rest_translates(joints, logger), logger)

        self._assert_vector(cmds.getAttr(f"{prop}.rotate")[0], (10, 20, 30))

"""Real PMX Control Rig animLayer ownership roundtrip coverage."""

import tempfile
from pathlib import Path
from unittest import mock

from maya import cmds

from mmd_tools.core.constants import ATTR_MMD_CONTROL_RIG_JSON
from mmd_tools.control_rig.anim_layers import (
    capture_mmd_control_rig_anim_layers,
)
from mmd_tools.control_rig.builder import (
    MmdControlRigBuildError,
    build_mmd_control_rig,
    read_mmd_control_rig_metadata,
    resolve_mmd_control_rig_binding_joint,
)
from mmd_tools.control_rig.motion import (
    bake_mmd_control_rig,
    activate_mmd_control_rig,
    _plug_reaches_control,
    resolve_control_rig_direct_vmd_export_routes,
    restore_mmd_control_rig_attached,
)
from mmd_tools.converters.vmd_scene_collector import VmdSceneCollector
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.io.mmd_importer import import_mmd_file, import_vmd
from mmd_tools.services.settings_service import SettingsService
from tests.common.maya_test_base import MayaTestBase


_ROOT = Path(__file__).resolve().parents[2]
_PMX_PATH = str(_ROOT / "tests" / "data" / "mmt_test_model.pmx")


class TestMmdControlRigAnimLayerRoundtrip(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        plugin = _ROOT / "mmd_tools" / "plugin_main.py"
        if not cmds.pluginInfo(str(plugin), query=True, loaded=True):
            cmds.loadPlugin(str(plugin), quiet=True)
            cls.plugins_loaded.append(str(plugin))

    def _scene(self):
        root = import_mmd_file(
            _PMX_PATH,
            options={
                "setup_rig": True,
                "setup_bone_orientation": True,
                "import_physics": False,
            },
        )
        rig = build_mmd_control_rig(root)
        metadata = read_mmd_control_rig_metadata(root)
        binding = metadata["bindings"]["center"]
        joint = resolve_mmd_control_rig_binding_joint(cmds, binding)
        layer = cmds.animLayer("cr061_real_exclusive_layer", override=False, weight=1.0)
        cmds.animLayer(layer, edit=True, attribute=f"{joint}.translateX")
        cmds.setKeyframe(joint, attribute="translateX", time=2.0, value=1.25, animLayer=layer)
        cmds.animLayer(layer, edit=True, weight=0.7, selected=True, preferred=True)
        return root, rig, joint, layer

    def test_one_key_vmd_rotation_survives_edit_and_restore(self):
        """Rerouting X, Y and Z one by one must not leave stale curve outputs."""
        root = import_mmd_file(
            _PMX_PATH,
            options={"setup_rig": True, "setup_bone_orientation": True, "import_physics": False},
        )
        frame = VmdBoneFrame()
        frame.bone_name = "左人指１"
        frame.rotation = (0.0718, 0.5392, 0.2662, 0.7958)
        motion = VmdData()
        motion.bone_frames.append(frame)
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "one_key.vmd")
            motion.write_file(path)
            import_vmd(path, **SettingsService({}).build_vmd_import_options(root))
        joint = "left_finger_index_1"
        expected = cmds.getAttr(f"{joint}.rotate")[0]
        self.assertGreater(max(map(abs, expected)), 10.0)

        build_mmd_control_rig(root)
        for transition in (activate_mmd_control_rig, restore_mmd_control_rig_attached):
            transition(root)
            actual = cmds.getAttr(f"{joint}.rotate")[0]
            for value, reference in zip(actual, expected):
                self.assertAlmostEqual(value, reference, places=4)

    def test_target_exclusive_layer_survives_edit_bake_restore_and_failure(self):
        root, _rig, joint, layer = self._scene()
        before = capture_mmd_control_rig_anim_layers(cmds, root, None)
        route_before = before["routes"][f"{joint}.translateX"]
        curve_uuid = route_before["curveRef"]["nodeUuid"]

        edited = activate_mmd_control_rig(root)
        layer_row = next(
            row
            for row in edited["journal"]["channels"]
            if row.get("layerRoute")
        )
        self.assertEqual(layer_row["layerRoute"]["curveRef"]["nodeUuid"], curve_uuid)
        # Translate-authorable layer curves keep the original C source
        # untouched and drive the controller through an owned delta duplicate
        # D plus an additive baseline helper into inputB.
        self.assertNotEqual(
            layer_row["controlSource"].split(".", 1)[0],
            route_before["curve"].split(".", 1)[0],
        )
        self.assertTrue(cmds.isConnected(layer_row["controlSource"], layer_row["control"]))
        self.assertTrue(
            cmds.isConnected(
                layer_row["translateBaselineOutput"],
                route_before["blend"],
            )
        )
        self.assertFalse(cmds.isConnected(route_before["curve"], route_before["blend"]))

        restore_mmd_control_rig_attached(root)
        restored = capture_mmd_control_rig_anim_layers(cmds, root, None)
        self.assertEqual(restored, before)
        self.assertEqual(cmds.animLayer(layer, query=True, weight=True), 0.7)
        self.assertTrue(cmds.animLayer(layer, query=True, selected=True))
        self.assertTrue(cmds.animLayer(layer, query=True, preferred=True))

        edited = activate_mmd_control_rig(root)
        bake_mmd_control_rig(root)
        baked = capture_mmd_control_rig_anim_layers(cmds, root, None)
        self.assertEqual(baked, before)
        self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "BAKED")

        restore_mmd_control_rig_attached(root)
        self.assertEqual(capture_mmd_control_rig_anim_layers(cmds, root, None), before)

        metadata_before_failure = cmds.getAttr(f"{root}.{ATTR_MMD_CONTROL_RIG_JSON}")
        original_connect = cmds.connectAttr
        failures = [RuntimeError("animLayer route rollback")]

        def fail_once(*args, **kwargs):
            if failures:
                raise failures.pop()
            return original_connect(*args, **kwargs)

        with mock.patch.object(cmds, "connectAttr", side_effect=fail_once):
            with self.assertRaisesRegex(RuntimeError, "animLayer route rollback"):
                activate_mmd_control_rig(root)
        self.assertEqual(cmds.getAttr(f"{root}.{ATTR_MMD_CONTROL_RIG_JSON}"), metadata_before_failure)
        self.assertEqual(capture_mmd_control_rig_anim_layers(cmds, root, None), before)

    def test_layer_channels_without_keys_can_be_edited_and_baked(self):
        for channel in ("translate", "rotate"):
            with self.subTest(channel=channel):
                cmds.file(new=True, force=True)
                root = import_mmd_file(_PMX_PATH, options={"setup_rig": True, "import_physics": False})
                build_mmd_control_rig(root)
                metadata = read_mmd_control_rig_metadata(root)
                joint = resolve_mmd_control_rig_binding_joint(cmds, metadata["bindings"]["center"])
                layer = cmds.animLayer("without_keys")
                cmds.animLayer(layer, edit=True, attribute=[f"{joint}.{channel}{axis}" for axis in "XYZ"])
                before = cmds.getAttr(f"{joint}.worldMatrix[0]")
                activate_mmd_control_rig(root)
                for value, expected in zip(cmds.getAttr(f"{joint}.worldMatrix[0]"), before):
                    self.assertAlmostEqual(value, expected, places=4)
                cmds.setAttr(f"{cmds.ls(metadata['controls']['center'], long=True)[0]}.{channel}X", 2)
                edited = cmds.getAttr(f"{joint}.worldMatrix[0]")
                self.assertNotEqual(edited, before)
                bake_mmd_control_rig(root)
                for value, expected in zip(cmds.getAttr(f"{joint}.worldMatrix[0]"), edited):
                    self.assertAlmostEqual(value, expected, places=4)

    def test_direct_export_samples_a_layer_on_a_bone_without_a_controller(self):
        root = import_mmd_file(_PMX_PATH, options={
            "setup_rig": True, "setup_bone_orientation": True, "import_physics": False,
        })
        build_mmd_control_rig(root)
        bindings = read_mmd_control_rig_metadata(root)["bindings"].values()
        bound = {resolve_mmd_control_rig_binding_joint(cmds, binding) for binding in bindings}
        joint = next(
            node for node in cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
            if node not in bound and not cmds.listConnections(node, source=True, destination=False)
        )
        activate_mmd_control_rig(root)
        other = cmds.createNode("transform", name="other_model")
        for layer in ("VMD_Motion", "fix_layer"):
            cmds.animLayer(layer)
            for attribute in (group + axis for group in ("translate", "rotate") for axis in "XYZ"):
                cmds.animLayer(layer, edit=True, attribute=[f"{joint}.{attribute}", f"{other}.{attribute}"])
                cmds.setKeyframe(joint, attribute=attribute, time=1, value=2, animLayer=layer)

        plan = VmdSceneCollector()._control_rig_direct_export_plan(root, [joint])

        self.assertEqual(plan["diagnostics"]["selected"]["dependency_baked"], [joint])

    def test_direct_export_accepts_only_the_controls_own_translate_axis(self):
        root, rig, joint, _layer = self._scene()
        control = rig.controls["center"]
        activate_mmd_control_rig(root)

        routes = resolve_control_rig_direct_vmd_export_routes(root)
        self.assertIn(joint, routes["candidates"])

        baseline = next(
            node
            for node in cmds.listConnections(f"{control}.translate", source=False, destination=True)
            if cmds.nodeType(node) == "plusMinusAverage"
        )
        translate_x = next(
            plug
            for plug in cmds.listConnections(f"{baseline}.output3Dx", source=False, destination=True, plugs=True)
        )
        cmds.connectAttr(f"{baseline}.output3Dy", translate_x, force=True)
        with self.assertRaisesRegex(MmdControlRigBuildError, "Control Rig writer mismatch"):
            resolve_control_rig_direct_vmd_export_routes(root)

        cmds.connectAttr(f"{baseline}.output3Dx", translate_x, force=True)
        resolve_control_rig_direct_vmd_export_routes(root)
        other = rig.controls["upper_body"]
        cmds.connectAttr(f"{other}.translate", f"{baseline}.input3D[0]", force=True)
        with self.assertRaisesRegex(MmdControlRigBuildError, "Control Rig writer mismatch"):
            resolve_control_rig_direct_vmd_export_routes(root)

    def test_control_search_does_not_walk_the_rig_behind_other_inputs(self):
        control = cmds.createNode("transform", name="ctl")
        blend = cmds.createNode("addDoubleLinear")
        source = blend + ".input1"
        for _ in range(40):
            node = cmds.createNode("addDoubleLinear")
            cmds.connectAttr(node + ".output", source)
            source = node + ".input1"
        cmds.connectAttr(control + ".translateX", blend + ".input2")
        original = cmds.listConnections
        with mock.patch.object(cmds, "listConnections", side_effect=original) as connections:
            self.assertTrue(_plug_reaches_control(cmds, blend + ".output", control + ".translateX"))
        self.assertLess(connections.call_count, 5)
        self.assertFalse(_plug_reaches_control(cmds, blend + ".output", control + ".translateY"))


if __name__ == "__main__":
    import unittest

    unittest.main()

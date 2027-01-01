"""Real Maya coverage for secondary controls added after layered VMD authoring."""

import json
import struct
import tempfile
from pathlib import Path
from unittest.mock import patch

from maya import cmds

from mmd_tools.converters.vmd_bone_animation import set_bone_keyframes
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.converters.vmd_redirected_authoring_proxy import (
    ensure_redirected_authoring_proxy,
    resolve_redirected_authoring_proxy_authority,
)
from mmd_tools.converters.vmd_scene_collector import VmdSceneCollector
from mmd_tools.core import mmd_control_rig_range
from mmd_tools.core import physics_controls as controls
from mmd_tools.core.physics import set_physics_enabled
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase


class SecondaryControlsVmdTests(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        plugin = Path(__file__).resolve().parents[2] / "mmd_tools" / "plugin_main.py"
        cls.load_plugin(str(plugin))

    def test_reload_motion_after_building_secondary_controls(self):
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig
        from mmd_tools.core.mmd_control_rig_motion import activate_mmd_control_rig
        from tests.integration.test_ik_animation_layers import samples, samples_delta

        data = Path(__file__).resolve().parents[1] / "data"
        model = data / "yw_test_model.pmx"
        original = (data / "yw_test_model_control_rig_vmd.vmd").read_bytes()
        for secondary in (False, True):
            with self.subTest(secondary=secondary), tempfile.TemporaryDirectory() as folder:
                cmds.file(new=True, force=True)
                root = import_mmd_file(str(model), options={
                    "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
                })
                rows, world = controls._plan(cmds, root)
                cmds.setAttr(world + ".enable", False)
                joint = next(row["joint"] for row in rows if "rotateX" in row["channels"])
                name = cmds.getAttr(joint + ".mmd_bone_name")
                motion = Path(folder) / "motion.vmd"
                keys = b"".join(
                    struct.pack("<15sI7f", bone.encode("cp932"), frame, x, 0, 0, rx, 0, 0, w)
                    + original[101:165]
                    for bone in ("センター", "左腕", "左足", name)
                    for frame, x, rx, w in ((0, 0, 0, 1), (10, 2, 0.28, 0.96))
                )
                motion.write_bytes(original[:50] + struct.pack("<I", 8) + keys + bytes(20))
                options = dict(target_model=root, pmx_path=str(model), use_animation_layers=True,
                               clear_existing_motion=False, bake_motion=False, start_frame=1)
                self.assertTrue(import_mmd_file(str(motion), options=options))
                build_mmd_control_rig(root)
                if secondary:
                    activate_mmd_control_rig(root)
                    state = controls.build_physics_controls(root)
                    control = next(item["control"] for item in state["controls"] if item["joint"] == joint)
                    self.assertNotAlmostEqual(cmds.getAttr(control + ".rotateX", time=11), 0)
                    layer = cmds.animLayer("VMD_Motion_user", override=False)
                    cmds.animLayer(layer, edit=True, attribute=control + ".rotateX")
                    cmds.setKeyframe(control, attribute="rotateX", time=6, value=17, animLayer=layer)
                    curve, = cmds.animLayer(layer, query=True, animCurves=True)
                    values = cmds.keyframe(curve, query=True, valueChange=True)
                frames = range(1, 12)
                layers = set(cmds.ls(type="animLayer"))
                before = samples(root, frames)
                self.assertTrue(import_mmd_file(str(motion), options=options))
                after = samples(root, frames)
                delta = samples_delta(before, after)
                if secondary:
                    self.assertEqual(set(cmds.ls(type="animLayer")), layers)
                    self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [6.0])
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), values)
                    self.assertLess(delta, 1e-5)
                else:
                    self.assertEqual(len(set(cmds.ls(type="animLayer")) - layers), 1)
                    self.assertGreater(delta, 1e-5)

    def test_new_motion_on_a_moving_rig_matches_a_plain_import(self):
        """Setup on a moving model shifts the controllers' zero; a new motion must still land."""
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig
        from mmd_tools.core.mmd_control_rig_motion import activate_mmd_control_rig
        from tests.integration.test_ik_animation_layers import samples, samples_delta

        data = Path(__file__).resolve().parents[1] / "data"
        model = data / "yw_test_model.pmx"
        original = (data / "yw_test_model_control_rig_vmd.vmd").read_bytes()
        frames = range(1, 12, 2)
        with tempfile.TemporaryDirectory() as folder:
            motions = []
            for sign in (1, -1):
                keys = b"".join(
                    struct.pack("<15sI7f", bone.encode("cp932"), frame, x * sign, 0, 0, rx * sign, 0, 0, w)
                    + original[101:165]
                    for bone in ("センター", "左腕", "左足", "左足ＩＫ")
                    for frame, x, rx, w in ((0, 1, 0, 1), (10, 2, 0.28, 0.96))
                )
                motions.append(Path(folder) / f"motion{sign}.vmd")
                motions[-1].write_bytes(original[:50] + struct.pack("<I", 8) + keys + bytes(20))
            results = []
            for rigged in (False, True):
                cmds.file(new=True, force=True)
                root = import_mmd_file(str(model), options={
                    "import_physics": False, "create_mmd_shaders": False, "setup_rig": True,
                })
                options = dict(target_model=root, pmx_path=str(model), use_animation_layers=False,
                               clear_existing_motion=False, bake_motion=False, start_frame=1)
                if rigged:
                    self.assertTrue(import_mmd_file(str(motions[0]), options=options))
                    build_mmd_control_rig(root)
                    activate_mmd_control_rig(root)
                self.assertTrue(import_mmd_file(str(motions[1]), options=options))
                results.append(samples(root, frames))
        self.assertLess(samples_delta(*results), 1e-4)

    def test_duplicate_cannot_remove_original_secondary_controls(self):
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig

        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        root = import_mmd_file(str(fixture), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        build_mmd_control_rig(root)
        original = controls.build_physics_controls(root)
        duplicate = cmds.duplicate(root, name="duplicateModel")[0]
        with self.assertRaisesRegex(ValueError, "belongs to another model"):
            controls.remove_physics_controls(duplicate)
        self.assertTrue(all(cmds.objExists(node) for node in original["nodes"]))
        self.assertTrue(controls.inspect_physics_controls(root)["exists"])

    def test_deleting_the_control_rig_removes_physics_controls_and_keeps_keys(self):
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig, read_mmd_control_rig_metadata
        from mmd_tools.core.mmd_control_rig_motion import (
            activate_mmd_control_rig,
            restore_and_remove_mmd_control_rig,
        )

        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        root = import_mmd_file(str(fixture), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        build_mmd_control_rig(root)
        activate_mmd_control_rig(root)
        state = controls.build_physics_controls(root)
        row = next(item for item in state["controls"]
                   if not cmds.getAttr(f"{item['control']}.rotateX", lock=True))
        for frame, value in ((1, 0.0), (10, 20.0)):
            cmds.setKeyframe(f"{row['control']}.rotateX", time=frame, value=value)
        destination = row["destinations"]["rotateX"]
        expected = cmds.getAttr(destination, time=5)
        self.assertNotEqual(expected, 0.0)

        self.assertTrue(restore_and_remove_mmd_control_rig(root))
        self.assertIsNone(read_mmd_control_rig_metadata(root))
        self.assertFalse(controls.inspect_physics_controls(root)["exists"])
        self.assertFalse([node for node in state["nodes"] if cmds.objExists(node)])
        self.assertAlmostEqual(cmds.getAttr(destination, time=5), expected)
        # A removed rig must leave nothing that blocks the next setup.
        build_mmd_control_rig(root)

    def test_build_accepts_a_physics_bone_whose_vmd_proxy_feeds_ik(self):
        """Hair IK links keep VMD rotation on the IK input, not on the driver."""
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig

        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        root = import_mmd_file(str(fixture), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        rows, world = controls._plan(cmds, root)
        cmds.setAttr(f"{world}.enable", False)
        row = next(item for item in rows if "rotateX" in item["channels"])
        joint, driver = row["joint"], row["driver"]
        solver = cmds.createNode("mmdCcdIk")
        destinations = {
            f"{kind}{axis}": (driver, controls._pre(driver, f"{kind}{axis}").split(".", 1)[1])
            if kind == "translate" else (solver, f"inputRotate[0].inputRotateElement{axis}")
            for kind in ("translate", "rotate") for axis in "XYZ"
        }
        proxy = ensure_redirected_authoring_proxy(joint, destinations)["rotateX"][0]
        cmds.setKeyframe(proxy, attribute="rotateX", time=1, value=12.0)
        cmds.currentTime(1, edit=True)
        build_mmd_control_rig(root)

        state = controls.build_physics_controls(root)
        control = next(item for item in state["controls"] if item["joint"] == joint)["control"]
        rotation = f"{solver}.inputRotate[0].inputRotateElementX"
        self.assertAlmostEqual(cmds.getAttr(rotation), 12.0, places=4)
        cmds.setKeyframe(control, attribute="rotateX", time=1, value=30.0)
        cmds.currentTime(1, edit=True)
        self.assertAlmostEqual(cmds.getAttr(rotation), 30.0, places=4)
        routes = {joint: {
            f"{kind}{axis}": controls.secondary_control_input_route(driver, joint, f"{kind}{axis}")
            or destinations[f"{kind}{axis}"]
            for kind in ("translate", "rotate") for axis in "XYZ"
        }}
        VmdSceneCollector()._merge_redirected_authoring_proxy_routes([joint], routes)
        self.assertEqual(cmds.ls(routes[joint]["translateX"][0], long=True), [control])
        self.assertEqual(routes[joint]["rotateX"], (proxy, "rotateX"))
        controls.remove_physics_controls(root)
        self.assertAlmostEqual(cmds.getAttr(f"{proxy}.rotateX"), 30.0, places=4)
        self.assertEqual(resolve_redirected_authoring_proxy_authority(joint)[1], destinations)

    def _physics_with_ik(self, *, all_links=False):
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig

        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        root = import_mmd_file(str(fixture), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        rows, world = controls._plan(cmds, root)
        cmds.setAttr(f"{world}.enable", False)
        self.assertGreater(len(rows), 1)
        for row in rows if all_links else rows[-1:]:
            driver = row["driver"]
            ik = cmds.createNode("mmdCcdIk")
            cmds.setAttr(f"{ik}.chainJson", json.dumps({
                "bones": [{"rest_position": position, "parent_slot": parent}
                          for position, parent in [([1, 1, 0], -1), ([0, 0, 0], -1), ([0, 1, 0], 1)]],
                "controllerBoneSlot": 0, "targetBoneSlot": 2, "links": [{"bone_slot": 1}],
                "iterationCount": 10, "limitAngle": 1.0,
            }), type="string")
            cmds.setAttr(f"{ik}.inputTranslate[0]", 1, 1, 0)
            cmds.setAttr(f"{ik}.inputTranslate[2]", 0, 1, 0)
            destinations = {channel: (driver, controls._pre(driver, channel).split(".", 1)[1])
                            if channel.startswith("translate") else (ik, "inputRotate[1].inputRotateElement" + channel[-1])
                            for channel in controls._CHANNELS}
            proxy = ensure_redirected_authoring_proxy(row["joint"], destinations)["rotateX"][0]
            for axis in "XYZ":
                cmds.connectAttr(f"{ik}.outputRotate[0].outputRotateElement{axis}", f"{driver}.inPreRotate{axis}")
            cmds.setKeyframe(proxy, attribute="rotateX", time=2, value=12)
            cmds.setAttr(f"{ik}.enabled", True)
        cmds.currentTime(1)
        build_mmd_control_rig(root)
        state = controls.build_physics_controls(root)
        set_physics_enabled(root, True)
        return root, state["controls"], ik

    def _animation(self, row):
        control = row["control"]
        keys = {curve: (cmds.keyframe(curve, query=True, timeChange=True),
                        cmds.keyframe(curve, query=True, valueChange=True))
                for curve in cmds.listConnections(control, source=True, destination=False, type="animCurve") or []}
        connections = [sorted(cmds.listConnections(node, plugs=True, connections=True) or [])
                       for node in (control, row["destinations"]["rotateX"].split(".")[0], row["driver"])]
        return keys, connections

    def test_mixed_bake_keeps_ik_animation_and_reproduces_physics(self):
        from mmd_tools.core.physics_preroll import run_physics_preroll

        root, rows, ik = self._physics_with_ik()
        link, ordinary = rows[-1], rows[0]
        before = self._animation(link)
        self.assertIn([2.0], [times for times, _ in before[0].values()])
        self.assertTrue(cmds.getAttr(f"{ik}.enabled"))
        self.assertAlmostEqual(cmds.getAttr(f"{ik}.inputRotate[1].inputRotateElementX"), 12)
        world = controls.inspect_physics_controls(root)["world"]
        solvers = sorted({cmds.listConnections(row["driver"] + ".inSolverBoneMatrices")[0] for row in rows})
        run_physics_preroll(world, solvers, maya_cmds=cmds)

        def pose(row):
            return [cmds.getAttr(row["joint"] + "." + channel) for channel in controls._CHANNELS]

        simulated = {}
        for frame in range(1, 6):
            cmds.currentTime(frame)
            simulated[frame] = pose(ordinary), pose(link)
        result = controls.bake_physics_controls(root, frame_range=(1, 5))
        self.assertEqual(self._animation(link), before)
        self.assertEqual(result["skipped_ik_bones"], [link["joint"].split("|")[-1].split(":")[-1]])
        self.assertFalse(result["physics_enabled"])
        changes = []
        for frame, (normal_pose, link_pose) in simulated.items():
            cmds.currentTime(frame)
            for actual, expected in zip(pose(ordinary), normal_pose):
                self.assertAlmostEqual(actual, expected, delta=0.01)
            for channel, actual, previous in zip(controls._CHANNELS, pose(link), link_pose):
                self.assertAlmostEqual(actual, cmds.getAttr(controls._pre(link["driver"], channel)), delta=0.01)
                changes.append(abs(actual - previous))
        self.assertGreater(max(changes), 0.01)

    def test_all_links_refuse_without_changing_scene(self):
        root, rows, _ = self._physics_with_ik(all_links=True)
        cmds.currentTime(3)
        before = [self._animation(row) for row in rows]
        with self.assertRaises(ValueError) as caught:
            controls.bake_physics_controls(root, frame_range=(1, 5))
        self.assertEqual(caught.exception.reason_code, "secondary_all_ik_links")
        self.assertTrue(controls.inspect_physics_controls(root)["physics_enabled"])
        self.assertEqual(cmds.currentTime(query=True), 3)
        self.assertEqual([self._animation(row) for row in rows], before)

    def test_disabled_ik_link_is_baked(self):
        root, rows, ik = self._physics_with_ik()
        cmds.setAttr(f"{ik}.enabled", False)
        result = controls.bake_physics_controls(root, frame_range=(1, 5))
        self.assertEqual(result, controls.inspect_physics_controls(root))
        self.assertEqual(cmds.keyframe(rows[-1]["control"], attribute="rotateX", query=True, timeChange=True),
                         [1, 2, 3, 4, 5])

    def test_bake_keys_the_sampled_pose_over_vmd_rotation_curves(self):
        """VMD rotation curves are linked quaternions, with a retimed input when eased."""
        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig

        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        for layered, eased in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(layered=layered, eased=eased):
                cmds.file(new=True, force=True)
                root = import_mmd_file(str(fixture), options={
                    "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
                })
                build_mmd_control_rig(root)
                state = controls.build_physics_controls(root)
                control = next(item for item in state["controls"] if "rotateX" in item["channels"])["control"]
                converter = VmdConverter()
                converter.use_quaternion_interpolation = True
                converter.use_vmd_rotation_time_curve = eased
                if layered:
                    converter.anim_layer = cmds.animLayer("VMD_Motion", override=False)
                converter._bone_bind_poses["bone"] = (0.0, 0.0, 0.0)
                frames = []
                for number, rotation in ((0, (0.0, 0.0, 0.0, 1.0)), (20, (0.1, 0.2, 0.3, 0.927))):
                    frame = VmdBoneFrame()
                    frame.bone_name, frame.frame_number, frame.rotation = "bone", number, rotation
                    if eased:
                        frame.interpolation = bytes([100] * 4 + [10] * 4 + [120] * 4 + [60] * 4) * 4
                    frames.append(frame)
                set_physics_enabled(root, False)
                set_bone_keyframes(converter._bone_animation_context(), control, frames, "bone", {
                    "attr_targets": {channel: (control, channel) for channel in controls._CHANNELS},
                    "secondary_control_channels": controls._CHANNELS,
                    "quaternion_interpolation_safe": True,
                })
                set_physics_enabled(root, True)
                expected = {}
                real = mmd_control_rig_range.key_samples

                def record(module, samples):
                    # Physics may leave an axis at zero; make every axis visible.
                    for channel, first, step in (("rotateX", -5, -1), ("rotateY", 2, 1), ("rotateZ", 19, -1)):
                        plug = f"{control}.{channel}"
                        samples[plug] = [(time, first + step * time) for time, _ in samples[plug]]
                        expected[plug] = list(samples[plug])
                    real(module, samples)

                outside = [cmds.getAttr(f"{control}.rotateY", time=time) for time in (2, 16)]
                with patch.object(mmd_control_rig_range, "key_samples", side_effect=record):
                    result = controls.bake_physics_controls(root, frame_range=(5, 12))
                self.assertEqual(result, controls.inspect_physics_controls(root))
                for plug, values in expected.items():
                    self.assertEqual(len(values), 8)
                    for time, value in values:
                        cmds.currentTime(time, edit=True)
                        self.assertAlmostEqual(cmds.getAttr(plug), value, places=3, msg=f"{plug} at {time}")
                for time, value in zip((2, 16), outside if eased else ()):
                    cmds.currentTime(time, edit=True)
                    self.assertAlmostEqual(cmds.getAttr(f"{control}.rotateY"), value, places=3)

    def test_build_import_remove_preserves_owned_proxy_and_layered_pose(self):
        fixture = Path(__file__).resolve().parents[1] / "data" / "yw_test_model.pmx"
        root = import_mmd_file(str(fixture), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        rows, world = controls._plan(cmds, root)
        cmds.setAttr(f"{world}.enable", False)
        row = rows[0]
        joint, driver = row["joint"], row["driver"]
        destinations = {channel: (driver, controls._pre(driver, channel).split(".", 1)[1])
                        for channel in controls._CHANNELS}
        proxy_routes = ensure_redirected_authoring_proxy(joint, destinations)
        proxy = proxy_routes["rotateX"][0]
        layer = cmds.animLayer("VMD_Motion_secondary_existing", override=False)
        for channel in ("translateX", "rotateX"):
            cmds.animLayer(layer, edit=True, attribute=f"{proxy}.{channel}")
            for frame, value in ((1, 2.0), (5, 12.0)):
                cmds.setKeyframe(proxy, attribute=channel, time=frame, value=value, animLayer=layer)

        def sample():
            values = []
            for frame in (1, 3, 5, 7, 9):
                cmds.currentTime(frame, edit=True)
                values.append(tuple(cmds.getAttr(controls._pre(driver, channel)) for channel in controls._CHANNELS))
            return values

        from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig
        build_mmd_control_rig(root)
        expected = sample()
        state = controls.build_physics_controls(root)
        built = next(item for item in state["controls"] if item["joint"] == joint)
        control = built["control"]
        self.assertEqual(sample(), expected)
        memberships = cmds.animLayer(layer, query=True, attribute=True) or []
        self.assertIn(f"{control.rsplit('|', 1)[-1]}.rotateX", memberships)
        self.assertTrue(resolve_redirected_authoring_proxy_authority(joint)[2])
        for channel in controls._CHANNELS:
            source, attribute = controls.secondary_control_input_route(driver, joint, channel)
            self.assertEqual(cmds.ls(source, long=True), [control])
            self.assertEqual(attribute, channel)

        cmds.setKeyframe(control, attribute="rotateX", time=7, value=20.0, animLayer=layer)
        cmds.currentTime(7, edit=True)
        self.assertAlmostEqual(cmds.getAttr(controls._pre(driver, "rotateX")), 20.0)
        converter = VmdConverter()
        converter.anim_layer = cmds.animLayer("VMD_Motion_secondary_new", override=False)
        converter._bone_bind_poses["bone"] = (0.0, 0.0, 0.0)
        frame = VmdBoneFrame()
        frame.bone_name, frame.frame_number = "bone", 9
        frame.position, frame.rotation = (4.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
        set_bone_keyframes(converter._bone_animation_context(), joint, [frame], "bone", {
            "attr_targets": {channel: (control, channel) for channel in controls._CHANNELS},
            "secondary_control_channels": controls._CHANNELS,
            "quaternion_interpolation_safe": True,
        })
        cmds.currentTime(9, edit=True)
        self.assertAlmostEqual(cmds.getAttr(controls._pre(driver, "translateX")), 4.0)
        before_remove = sample()
        controls.remove_physics_controls(root)
        self.assertEqual(sample(), before_remove)
        self.assertTrue(cmds.objExists(proxy))
        self.assertTrue(cmds.objExists(layer))
        self.assertIn(f"{proxy}.rotateX", cmds.animLayer(layer, query=True, attribute=True) or [])
        resolved, authority, claimed = resolve_redirected_authoring_proxy_authority(joint)
        self.assertTrue(claimed)
        self.assertEqual(authority, destinations)
        self.assertEqual(set(resolved), set(controls._CHANNELS))

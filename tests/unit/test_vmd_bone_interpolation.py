"""VMD bone interpolation regression tests."""

import json
from pathlib import Path
from unittest.mock import patch

import maya.api.OpenMaya as om
import maya.cmds as cmds

from mmd_tools.converters import vmd_bezier_tangent, vmd_profile
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.converters.vmd_context import VmdImportStateContext
from mmd_tools.converters.vmd_import_state import clear_existing_motion, _delete_layer_preserving_static_bases
from mmd_tools.converters.vmd_redirected_authoring_proxy import (
    resolve_redirected_authoring_proxy_authority,
)
from mmd_tools.core.constants import ATTR_MMD_BONE_NAME
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase
from tests.common.test_fixture_provider import TestFixtureProvider


def _bone_interp_bytes_by_channel(**overrides):
    """Build VMD bone interpolation bytes from per-channel control points."""
    default_points = (20, 20, 107, 107)
    channels = ("translate_x", "translate_y", "translate_z", "rotation")
    points_by_channel = {channel: overrides.get(channel, default_points) for channel in channels}
    data = bytearray(64)
    for index, channel in enumerate(channels):
        x1, y1, x2, y2 = points_by_channel[channel]
        data[index] = x1
        data[4 + index] = y1
        data[8 + index] = x2
        data[12 + index] = y2
    return bytes(data)


class TestVmdBoneInterpolation(MayaTestBase):
    """Bone interpolation and tangent regression tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        plugin_path = Path(__file__).resolve().parents[2] / "mmd_tools" / "plugin_main.py"
        if not cmds.pluginInfo(str(plugin_path), query=True, loaded=True):
            cls.plugins_loaded.extend(cmds.loadPlugin(str(plugin_path), quiet=True) or [])

    def setUp(self):
        super().setUp()
        self.converter = VmdConverter()
        self.fixture_provider = TestFixtureProvider()

    def tearDown(self):
        super().tearDown()
        self.fixture_provider.cleanup_temp_files()

    @staticmethod
    def _rotation_frames(bone_name):
        """Return a two-key, nonlinear VMD rotation fixture."""
        frame0 = VmdBoneFrame()
        frame0.bone_name = bone_name
        frame0.frame_number = 0
        frame0.rotation = (0.0, 0.0, 0.0, 1.0)

        frame10 = VmdBoneFrame()
        frame10.bone_name = bone_name
        frame10.frame_number = 10
        frame10.rotation = (0.0, 0.70710678, 0.0, 0.70710678)
        # A strongly nonlinear segment: an accidental dense bake creates keys
        # at frames 1..9, while a live rig must retain only authored keys.
        frame10.interpolation = _bone_interp_bytes_by_channel(rotation=(0, 20, 107, 127))
        return [frame0, frame10]

    @staticmethod
    def _assert_authored_key_times(test_case, plug):
        """Assert that a destination plug contains exactly the VMD key times."""
        times = [float(time) for time in (cmds.keyframe(plug, query=True, timeChange=True) or [])]
        test_case.assertEqual(times, [0.0, 10.0], plug)
        count = cmds.keyframe(plug, query=True, keyframeCount=True) or 0
        if isinstance(count, (list, tuple)):
            count = count[0] if count else 0
        test_case.assertEqual(int(count), 2, plug)
        for frame in range(1, 10):
            intermediate_count = cmds.keyframe(
                plug,
                query=True,
                time=(frame, frame),
                keyframeCount=True,
            ) or 0
            if isinstance(intermediate_count, (list, tuple)):
                intermediate_count = intermediate_count[0] if intermediate_count else 0
            test_case.assertEqual(int(intermediate_count), 0, f"{plug} unexpectedly keyed at {frame}")

    def test_non_linear_rotation_preserves_authored_keys_on_all_live_rig_routes(self):
        """Live rig routes keep the two authored VMD keys and never dense-bake."""
        ordinary_joint = cmds.joint(name="sparse_ordinary_joint")
        append_joint = cmds.joint(name="sparse_append_joint")
        ik_joint = cmds.joint(name="sparse_ik_link_joint")
        cmds.select(clear=True)

        append_node = cmds.createNode("transform", name="sparse_append_route")
        for attr in ("baseRotateX", "baseRotateY", "baseRotateZ"):
            cmds.addAttr(append_node, longName=attr, attributeType="double", keyable=True)

        ik_node = cmds.createNode("mmdCcdIk", name="sparse_ik_solver")
        chain_json = {
            "bones": [{"rest_position": [0, 0, 0], "parent_slot": -1} for _ in range(3)],
            "controllerBoneSlot": -1,
            "targetBoneSlot": 0,
            "links": [{"bone_slot": 2}],
            "iterationCount": 1,
            "limitAngle": 0.1,
        }
        cmds.setAttr(f"{ik_node}.chainJson", json.dumps(chain_json), type="string")
        cmds.connectAttr(f"{ik_node}.outputRotate[0]", f"{ik_joint}.rotate", force=True)

        self.converter.use_animation_layers = False
        self.converter.set_bone_name_mapping(
            {
                "通常": ordinary_joint,
                "付与": append_joint,
                "IKリンク": ik_joint,
            }
        )
        self.converter._bone_bind_poses = {
            "通常": (0.0, 0.0, 0.0),
            "付与": (0.0, 0.0, 0.0),
            "IKリンク": (0.0, 0.0, 0.0),
        }
        append_info = {
            append_joint: {
                "node": append_node,
                "attr_map": {
                    "rotateX": "baseRotateX",
                    "rotateY": "baseRotateY",
                    "rotateZ": "baseRotateZ",
                },
            }
        }
        frames = (
            self._rotation_frames("通常")
            + self._rotation_frames("付与")
            + self._rotation_frames("IKリンク")
        )

        # API 2.0 batch keying is required for this regression fixture.  If a
        # route reintroduces the slow fallback it must fail loudly.
        with patch(
            "mmd_tools.converters.vmd_bone_animation.cmds.setKeyframe",
            side_effect=AssertionError("sparse rig route used cmds.setKeyframe fallback"),
        ), patch.object(self.converter, "_collect_append_info", return_value=append_info):
            self.assertTrue(self.converter._convert_bone_animation(frames))

        for attr in ("rotateX", "rotateY", "rotateZ"):
            self._assert_authored_key_times(self, f"{ordinary_joint}.{attr}")
            self.assertIsNone(cmds.keyframe(f"{append_joint}.{attr}", query=True, timeChange=True))
            self.assertIsNone(cmds.keyframe(f"{ik_joint}.{attr}", query=True, timeChange=True))
        proxy_route, authority, claimed = resolve_redirected_authoring_proxy_authority(
            append_joint
        )
        self.assertTrue(claimed)
        for axis in "XYZ":
            channel = f"rotate{axis}"
            self.assertEqual(
                authority[channel], (append_node, f"baseRotate{axis}")
            )
            proxy, proxy_attr = proxy_route[channel]
            self._assert_authored_key_times(self, f"{proxy}.{proxy_attr}")
            self.assertIsNone(
                cmds.keyframe(
                    f"{append_node}.baseRotate{axis}",
                    query=True,
                    timeChange=True,
                )
            )

        # IK link FK input is authored through the same Transform proxy as
        # append, so registered imports can give it a quaternion track.
        chain_slot = 2
        proxy_route, authority, claimed = resolve_redirected_authoring_proxy_authority(
            ik_joint
        )
        self.assertTrue(claimed)
        for axis in "XYZ":
            channel = f"rotate{axis}"
            solver_attr = f"inputRotate[{chain_slot}].inputRotateElement{axis}"
            self.assertEqual(authority[channel], (ik_node, solver_attr))
            proxy, proxy_attr = proxy_route[channel]
            self._assert_authored_key_times(self, f"{proxy}.{proxy_attr}")
            self.assertIsNone(
                cmds.keyframe(f"{ik_node}.{solver_attr}", query=True, timeChange=True)
            )

    def test_redirected_tangents_advance_past_duplicate_and_linear_keys(self):
        node = cmds.createNode("transform")
        self.converter.fps = 60
        for attr in ("translateX", "translateY", "rotateZ"):
            for time in (0, 10, 20):
                cmds.setKeyframe(node, attribute=attr, time=time, value=time)
            cmds.keyTangent(node + "." + attr, edit=True, weightedTangents=False)

        controls = _bone_interp_bytes_by_channel(translate_x=(20, 100, 100, 20), rotation=(5, 40, 90, 110))
        frames = [
            {"frame_number": 0},
            {"frame_number": 5, "interpolation": _bone_interp_bytes_by_channel()},
            {"frame_number": 5, "interpolation": controls},
            {"frame_number": 10, "interpolation": controls},
        ]
        targets = {"x": (node, "translateX"), "y": (node, "translateY"), "roll": (node, "rotateZ")}
        channels = {"x": "translate_x", "y": "translate_y", "roll": "rotation"}
        with patch.object(
            self.converter, "vmd_frame_to_maya_time", wraps=self.converter.vmd_frame_to_maya_time
        ) as convert:
            vmd_bezier_tangent.apply_vmd_bezier_tangents(self.converter, "source", frames, targets, channels)
        self.assertEqual(convert.call_count, len(frames))
        self.assertEqual(cmds.keyTangent(node + ".translateX", q=True, time=(10, 10), ott=True), ["fixed"])
        self.assertEqual(cmds.keyTangent(node + ".translateX", q=True, time=(20, 20), itt=True), ["fixed"])
        self.assertEqual(cmds.keyTangent(node + ".rotateZ", q=True, time=(10, 10), ott=True), ["fixed"])
        self.assertEqual(cmds.keyTangent(node + ".translateY", q=True, weightedTangents=True), [False])

    def test_bone_bezier_tangents_use_api_on_animation_layer(self):
        """大量 model VMD の tangent 適用で cmds.keyTangent hot path に落ちない。"""
        joint = cmds.joint(name="api_tangent_center")
        self.converter.bone_name_mapping = {"センター": joint}
        self.converter._bone_bind_poses = {"センター": (0.0, 0.0, 0.0)}
        self.converter.anim_layer = cmds.animLayer("api_tangent_layer", override=False, weight=1.0)
        frame0 = VmdBoneFrame()
        frame0.bone_name = "センター"
        frame0.frame_number = 0
        frame0.position = (0.0, 0.0, 0.0)
        frame0.rotation = (0.0, 0.0, 0.0, 1.0)
        frame1 = VmdBoneFrame()
        frame1.bone_name = "センター"
        frame1.frame_number = 10
        frame1.position = (10.0, 0.0, 0.0)
        frame1.rotation = (0.0, 0.0, 0.0, 1.0)
        frame1.interpolation = _bone_interp_bytes_by_channel(translate_x=(20, 100, 100, 20))

        with patch.object(vmd_bezier_tangent.cmds, "keyTangent", side_effect=AssertionError("cmds tangent path")):
            self.converter._set_bone_keyframes(joint, [frame0, frame1], "センター")

        out_type = cmds.keyTangent(
            f"{joint}.translateX",
            query=True,
            time=(0, 0),
            outTangentType=True,
        )
        self.assertEqual(out_type, ["fixed"])

    def test_ik_link_vmd_rotation_yields_to_base_at_layer_weight_zero(self):
        """An IK link's solver input must follow its VMD layer weight."""
        joint = cmds.joint(name="layered_ik_link_joint")
        solver = cmds.createNode("mmdCcdIk", name="layered_ik_solver")
        cmds.connectAttr(f"{solver}.outputRotate[0]", f"{joint}.rotate", force=True)
        baseline = 2.0
        plug = f"{solver}.inputRotate[0].inputRotateElementY"
        cmds.setAttr(plug, baseline)
        manual_layer = cmds.animLayer("manual_ik_layer", override=False, weight=1.0)
        cmds.animLayer(manual_layer, edit=True, attribute=plug)
        cmds.setKeyframe(plug, time=10, value=5.0, animLayer=manual_layer)
        cmds.animLayer(manual_layer, edit=True, selected=False)
        layer = cmds.animLayer("layered_ik_vmd", override=False, weight=1.0)
        self.converter.anim_layer = layer
        self.converter.use_animation_layers = True
        self.converter._bone_bind_poses = {"IKリンク": (0.0, 0.0, 0.0)}
        route = {"skip_rotate": True, "ik_solver_rotate": {"solver": solver, "slot": 0}}

        self.converter._set_bone_keyframes(
            joint, self._rotation_frames("IKリンク"), "IKリンク", route
        )
        cmds.currentTime(10, edit=True)
        self.assertNotAlmostEqual(cmds.getAttr(plug), 5.0, places=3)
        cmds.animLayer(layer, edit=True, weight=0.0)
        self.assertAlmostEqual(cmds.getAttr(plug), 5.0, places=3)
        cmds.animLayer(manual_layer, edit=True, weight=0.0)
        self.assertAlmostEqual(cmds.getAttr(plug), baseline, places=3)

        # The opt-in cmds fallback accepts absolute values, unlike API curve
        # insertion, which receives additive layer deltas.
        cmds.animLayer(manual_layer, edit=True, weight=1.0)
        cmds.animLayer(layer, edit=True, weight=1.0)
        with patch.object(vmd_profile, "allow_setkeyframe_fallback", return_value=True), patch.object(
            self.converter, "_batch_key_scalar_channels", return_value=False
        ):
            self.converter._set_bone_keyframes(
                joint, self._rotation_frames("IKリンク"), "IKリンク", route
            )
        self.assertAlmostEqual(cmds.getAttr(plug), -90.0, places=3)
        cmds.animLayer(layer, edit=True, weight=0.0)
        self.assertAlmostEqual(cmds.getAttr(plug), 5.0, places=3)

    def test_replacement_layer_retains_parent_and_sibling_slot(self):
        for nested, has_successor in ((False, True), (True, True), (True, False)):
            with self.subTest(nested=nested, has_successor=has_successor):
                cmds.file(new=True, force=True)
                parent = cmds.animLayer("manual_parent") if nested else None
                layer = cmds.animLayer("replacement_vmd")
                if parent:
                    cmds.animLayer(layer, edit=True, parent=parent)
                parent = cmds.animLayer(layer, query=True, parent=True)
                if has_successor:
                    successor = cmds.animLayer("manual_override", override=True, weight=0.6)
                    cmds.animLayer(successor, edit=True, parent=parent)
                expected = cmds.animLayer(parent, query=True, children=True)
                with patch("mmd_tools.converters.vmd_converter.clear_existing_motion", side_effect=lambda *args, **kw: cmds.delete(layer)):
                    self.converter._clear_existing_motion(layer, authored_routes={})
                replacement = cmds.animLayer(layer)
                self.converter._restore_cleared_anim_layer_position(replacement)
                self.assertEqual(cmds.animLayer(replacement, query=True, parent=True), parent)
                self.assertEqual(cmds.animLayer(parent, query=True, children=True), expected)
                if has_successor:
                    self.assertAlmostEqual(cmds.getAttr(successor + ".weight"), 0.6)
                    self.assertTrue(cmds.getAttr(successor + ".override"))

    def test_delete_vmd_layer_preserves_surviving_static_and_keyed_bases(self):
        for keyed_base, channel in ((keyed, attr) for keyed in (False, True) for attr in ("rotateZ", "translateX")):
            with self.subTest(keyed_base=keyed_base, channel=channel):
                cmds.file(new=True, force=True)
                target = cmds.createNode("transform", name="layer_base_target")
                plug = target + "." + channel
                cmds.setAttr(plug, 7.0)
                if keyed_base:
                    cmds.setKeyframe(plug, time=0, value=7.0)
                    cmds.setKeyframe(plug, time=10, value=12.0)
                vmd = cmds.animLayer("replacement_vmd")
                cmds.animLayer(vmd, edit=True, attribute=plug)
                cmds.setKeyframe(plug, time=0, value=20.0, animLayer=vmd)
                cmds.setKeyframe(plug, time=10, value=40.0, animLayer=vmd)
                manual = cmds.animLayer("manual_layer")
                cmds.animLayer(manual, edit=True, attribute=plug)
                cmds.setKeyframe(plug, time=0, value=23.0, animLayer=manual)
                cmds.setKeyframe(plug, time=10, value=45.0, animLayer=manual)
                retained = (cmds.animLayer(manual, query=True, animCurves=True) or []) + (
                    cmds.animLayer(cmds.animLayer(query=True, root=True), query=True, animCurves=True) or []
                )
                curves = {curve: cmds.keyframe(curve, query=True, valueChange=True) for curve in retained}
                cmds.setAttr(vmd + ".mute", True)
                expected = [cmds.getAttr(plug, time=frame) for frame in (0, 10)]
                cmds.setAttr(vmd + ".mute", False)
                cmds.currentTime(10)
                original = cmds.getAttr(plug)
                cmds.undoInfo(openChunk=True)
                try:
                    _delete_layer_preserving_static_bases(vmd)
                finally:
                    cmds.undoInfo(closeChunk=True)
                for frame, value in zip((0, 10), expected):
                    self.assertAlmostEqual(cmds.getAttr(plug, time=frame), value, places=6)
                self.assertEqual(curves, {curve: cmds.keyframe(curve, query=True, valueChange=True) for curve in retained})
                cmds.undo()
                self.assertTrue(cmds.objExists(vmd))
                self.assertAlmostEqual(cmds.getAttr(plug), original, places=6)

    def test_clear_layered_ik_input_preserves_base_and_undo(self):
        """Clear removes the VMD solver layer without deleting manual base keys."""
        root = cmds.group(empty=True, name="clear_layered_ik_root")
        cmds.select(clear=True)
        joint = cmds.joint(name="clear_layered_ik_joint")
        joint = cmds.parent(joint, root)[0]
        solver = cmds.createNode("mmdCcdIk", name="clear_layered_ik_solver")
        cmds.connectAttr(f"{solver}.outputRotate[0]", f"{joint}.rotate", force=True)
        plug = f"{solver}.inputRotate[0].inputRotateElementY"
        cmds.setKeyframe(plug, time=10, value=5.0)
        manual_layer = cmds.animLayer("clear_layered_ik_manual", override=False, weight=1.0)
        cmds.animLayer(manual_layer, edit=True, attribute=plug)
        cmds.setKeyframe(plug, time=10, value=10.0, animLayer=manual_layer)
        cmds.animLayer(manual_layer, edit=True, selected=False)
        layer = cmds.animLayer("clear_layered_ik_vmd", override=False, weight=1.0)
        cmds.animLayer(layer, edit=True, attribute=plug)
        cmds.setKeyframe(plug, time=10, value=-90.0, animLayer=layer)
        cmds.setKeyframe(solver, attribute="enabled", time=10, value=0)
        cmds.animLayer(layer, edit=True, attribute=f"{solver}.enabled")
        cmds.setKeyframe(solver, attribute="enabled", time=10, value=1, animLayer=layer)
        cmds.currentTime(10, edit=True)
        self.assertAlmostEqual(cmds.getAttr(plug), -90.0, places=3)
        self.assertTrue(cmds.getAttr(f"{solver}.enabled"))
        context = VmdImportStateContext(
            logger=self.converter.logger,
            bone_name_mapping={"IKリンク": joint},
            bone_bind_poses={},
            morph_name_mapping={},
            collect_append_info=lambda: {},
            iter_morph_mappings=self.converter._iter_morph_mappings,
            set_refresh_suspended=self.converter._set_vmd_import_refresh_suspended,
        )

        cmds.undoInfo(openChunk=True)
        try:
            clear_existing_motion(context, layer, target_model=root)
        finally:
            cmds.undoInfo(closeChunk=True)
        self.assertFalse(cmds.objExists(layer))
        self.assertTrue(cmds.objExists(manual_layer))
        self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), [10.0])
        self.assertAlmostEqual(cmds.getAttr(plug), 10.0, places=3)
        self.assertFalse(cmds.getAttr(f"{solver}.enabled"))
        cmds.undo()
        self.assertTrue(cmds.objExists(layer))
        self.assertAlmostEqual(cmds.getAttr(plug), -90.0, places=3)
        self.assertTrue(cmds.getAttr(f"{solver}.enabled"))

    def test_bone_interpolation_fixture_matches_mmd_anim_midframe_oracle(self):
        """Rig import 後の中間フレーム translate が mmd-anim oracle と大きくズレない。"""
        from mmd_tools.core.native.mmd_anim_runtime import (
            MmdRuntimeClip,
            MmdRuntimeInstance,
            MmdRuntimeModel,
            is_mmd_runtime_available,
        )

        if not is_mmd_runtime_available():
            self.skipTest("mmd-anim native runtime is unavailable")

        pmx_path = self.fixture_provider.get_pmx_file("mmt_test_model")
        vmd_path = self.fixture_provider.get_vmd_file("bone_interp_ease_center")
        oracle_x = self._mmd_anim_oracle_world_x(
            pmx_path,
            vmd_path,
            bone_index=2,
            frame=5.0,
            runtime_model_cls=MmdRuntimeModel,
            runtime_clip_cls=MmdRuntimeClip,
            runtime_instance_cls=MmdRuntimeInstance,
        )

        root = import_mmd_file(
            pmx_path,
            options={"setup_rig": True, "setup_bone_orientation": True},
        )
        self.assertIsNotNone(root, "PMX import failed")
        self.assertTrue(
            import_mmd_file(vmd_path, options={"target_model": root, "pmx_path": pmx_path}),
            "VMD import failed",
        )

        center_joint = self._find_joint_by_mmd_bone_name("センター")
        self.assertIsNotNone(center_joint, "センター joint が見つかりません")
        cmds.currentTime(5, edit=True)
        cmds.refresh(force=True)
        maya_x = float(cmds.xform(center_joint, query=True, worldSpace=True, translation=True)[0])

        self.assertGreater(abs(oracle_x - 5.0), 0.25, "fixture must use non-linear interpolation")
        self.assertAlmostEqual(maya_x, oracle_x, delta=0.15)

    @staticmethod
    def _find_joint_by_mmd_bone_name(bone_name: str):
        for joint in cmds.ls(type="joint") or []:
            if not cmds.attributeQuery(ATTR_MMD_BONE_NAME, node=joint, exists=True):
                continue
            if cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_NAME}") == bone_name:
                return joint
        return None

    def _mmd_anim_oracle_world_x(
        self,
        pmx_path,
        vmd_path,
        *,
        bone_index: int,
        frame: float,
        runtime_model_cls,
        runtime_clip_cls,
        runtime_instance_cls,
    ) -> float:
        """Return mmd-anim runtime world X converted to Maya coordinates."""
        with open(pmx_path, "rb") as file:
            pmx_bytes = file.read()
        with open(vmd_path, "rb") as file:
            vmd_bytes = file.read()

        model = runtime_model_cls.from_pmx_bytes(pmx_bytes)
        if model is None:
            self.skipTest("mmd-anim runtime could not create model")
        clip = None
        instance = None
        try:
            clip = runtime_clip_cls.from_vmd_bytes_for_model(model, vmd_bytes)
            if clip is None:
                self.skipTest("mmd-anim runtime could not create VMD clip")
            instance = runtime_instance_cls.for_model(model)
            if instance is None:
                self.skipTest("mmd-anim runtime could not create instance")
            if not instance.evaluate_clip_frame(clip, float(frame)):
                self.fail(f"mmd-anim runtime evaluate_clip_frame({frame}) failed")
            world_matrices = instance.get_world_matrices() or []
            if bone_index >= len(world_matrices):
                self.fail(f"mmd-anim runtime did not return bone index {bone_index}")
            maya_matrix = om.MMatrix(
                self.converter._convert_mmd_world_matrix_to_maya(list(world_matrices[bone_index]))
            )
            pos = om.MTransformationMatrix(maya_matrix).translation(om.MSpace.kWorld)
            return float(pos.x)
        finally:
            if instance is not None:
                instance.free()
            if clip is not None:
                clip.free()
            model.free()

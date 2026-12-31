"""VMD light animation tests.

These tests exercise scene-editing light conversion behavior separately from
the broad VmdConverter test module.
"""

from unittest.mock import patch

import maya.cmds as cmds

import mmd_tools.converters.vmd_light_animation as vmd_light_animation_module
from mmd_tools.converters.light_converter import (
    MMD_SELF_SHADOW_DISTANCE_ATTR,
    MMD_SELF_SHADOW_MODE_ATTR,
    create_mmd_light_controller,
)
from mmd_tools.converters.vmd_context import VmdLightAnimationContext
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.converters.vmd_light_animation import convert_light_animation
from mmd_tools.core.constants import DEFAULT_LIGHT_NAME
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.core.vmd_data.light_frame import VmdLightFrame
from mmd_tools.core.vmd_data.shadow_frame import VmdShadowFrame
from tests.common.maya_test_base import MayaTestBase


def _light_frame(frame_number: int, position, color) -> VmdLightFrame:
    frame = VmdLightFrame()
    frame.frame_number = frame_number
    frame.position = position
    frame.color = color
    return frame


def _shadow_frame(frame_number: int, mode: int, distance: float) -> VmdShadowFrame:
    frame = VmdShadowFrame()
    frame.frame_number = frame_number
    frame.mode = mode
    frame.distance = distance
    return frame


class TestVmdLightAnimation(MayaTestBase):
    """VMD light conversion tests."""

    def setUp(self):
        super().setUp()
        self.converter = VmdConverter()

    def tearDown(self):
        if cmds.objExists(DEFAULT_LIGHT_NAME):
            cmds.delete(DEFAULT_LIGHT_NAME)
        for layer in cmds.ls(type="animLayer"):
            if layer != "BaseAnimation":
                try:
                    cmds.delete(layer)
                except Exception:
                    pass
        super().tearDown()

    def test_convert_light_animation(self):
        """Light conversion creates color and rotate keys."""
        light_frames = [
            _light_frame(i * 10, (0.5, -1.0, 1.0), (1.0 - i * 0.1, 1.0 - i * 0.1, 1.0 - i * 0.1))
            for i in range(3)
        ]

        result = self.converter._convert_light_animation(light_frames)
        self.assertTrue(result)
        self.assertTrue(cmds.objExists(DEFAULT_LIGHT_NAME))

        for attr in ("rotateX", "rotateY", "rotateZ"):
            keys = cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.{attr}", query=True, timeChange=True)
            self.assertIsNotNone(keys, f"{attr} に keyframe がありません")
            self.assertEqual(len(keys), 3, f"{attr} の keyframe 数が期待と異なります")

    def test_convert_light_animation_zero_vector_skips_rotation(self):
        """Zero-vector light frames keep color keys but skip rotation keys."""
        light_frames = [
            _light_frame(0, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),
            _light_frame(10, (0.5, -0.5, 1.0), (0.5, 0.5, 0.5)),
        ]

        result = self.converter._convert_light_animation(light_frames)
        self.assertTrue(result)
        self.assertTrue(cmds.objExists(DEFAULT_LIGHT_NAME))

        color_keys = cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.colorR", query=True, timeChange=True)
        self.assertEqual(len(color_keys), 2)
        self.assertIn(0.0, color_keys)
        self.assertIn(10.0, color_keys)

        rot_keys = cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.rotateX", query=True, timeChange=True)
        self.assertEqual(len(rot_keys), 1)
        self.assertIn(10.0, rot_keys)
        self.assertNotIn(0.0, rot_keys)

    def test_runtime_light_sampling_dense_keys_maya_frames(self):
        """Runtime light samples are keyed on dense Maya frames."""
        frame0 = _light_frame(0, (0.0, -1.0, 0.0), (1.0, 1.0, 1.0))
        frame1 = _light_frame(2, (1.0, -1.0, 0.0), (0.0, 0.5, 1.0))
        samples = [
            {"color": [1.0, 1.0, 1.0], "position": [0.0, -1.0, 0.0]},
            {"color": [0.5, 0.75, 1.0], "position": [0.5, -1.0, 0.0]},
            {"color": [0.0, 0.5, 1.0], "position": [1.0, -1.0, 0.0]},
        ]

        with patch.object(vmd_light_animation_module, "sample_vmd_light_frames", return_value=samples) as sampler:
            self.assertTrue(self.converter._convert_light_animation([frame0, frame1], vmd_bytes=b"vmd"))

        sampler.assert_called_once_with(b"vmd", 0.0, 1.0, 3)
        light_shape = cmds.listRelatives(DEFAULT_LIGHT_NAME, shapes=True, type="directionalLight")[0]
        self.assertEqual(cmds.keyframe(f"{light_shape}.colorR", query=True, timeChange=True), [0.0, 1.0, 2.0])
        self.assertEqual(cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.rotateX", query=True, timeChange=True), [0.0, 1.0, 2.0])
        cmds.currentTime(1, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{light_shape}.colorR"), 0.5, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{light_shape}.colorG"), 0.75, places=6)

    def test_convert_light_animation_uses_batch_keying_with_anim_layer(self):
        """Light color and rotation channels use batch keying on animLayers."""
        frames = [
            _light_frame(frame_number, (0.5, -1.0, 1.0), (color_r, color_r, color_r))
            for frame_number, color_r in ((0, 1.0), (10, 0.5))
        ]

        self.converter.anim_layer = cmds.animLayer("light_batch_layer", override=False, weight=1.0)

        with patch.object(
            self.converter,
            "_batch_key_scalar_channels",
            wraps=self.converter._batch_key_scalar_channels,
        ) as batch_key:
            self.assertTrue(self.converter._convert_light_animation(frames))

        self.assertTrue(cmds.objExists(DEFAULT_LIGHT_NAME))
        light_shape = cmds.listRelatives(DEFAULT_LIGHT_NAME, shapes=True, type="directionalLight")[0]
        batch_nodes = [call.args[0] for call in batch_key.call_args_list]
        self.assertIn(light_shape, batch_nodes)
        self.assertIn(DEFAULT_LIGHT_NAME, batch_nodes)

        layer_attrs = cmds.animLayer(self.converter.anim_layer, query=True, attribute=True) or []
        self.assertIn(f"{light_shape}.colorR", layer_attrs)
        self.assertIn(f"{DEFAULT_LIGHT_NAME}.rotateX", layer_attrs)

        cmds.currentTime(10, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{light_shape}.colorR"), 0.5, places=6)

    def test_convert_light_animation_accepts_direct_context(self):
        """Direct light contexts key through their provided collaborators."""
        frames = [_light_frame(0, (0.5, -1.0, 1.0), (0.25, 0.5, 0.75))]
        self.converter.anim_layer = cmds.animLayer("direct_light_context_layer", override=False, weight=1.0)
        captured = []

        def fake_batch_key_scalar_channels(node_name, channel_samples, animation_layer):
            captured.append((node_name, channel_samples, animation_layer))
            return True

        context = VmdLightAnimationContext(
            logger=self.converter.logger,
            anim_layer=self.converter.anim_layer,
            use_animation_layers=True,
            get_or_create_light=self.converter._get_or_create_light,
            vmd_frame_to_maya_time=self.converter.vmd_frame_to_maya_time,
            maya_time_to_vmd_frame=self.converter.maya_time_to_vmd_frame,
            add_attrs_to_anim_layer=self.converter._add_attrs_to_anim_layer,
            samples_as_anim_layer_deltas=self.converter._samples_as_anim_layer_deltas,
            batch_key_scalar_channels=fake_batch_key_scalar_channels,
        )

        self.assertTrue(convert_light_animation(context, frames))

        self.assertEqual(len(captured), 2)
        self.assertTrue(cmds.objExists(DEFAULT_LIGHT_NAME))
        self.assertEqual(captured[0][2], self.converter.anim_layer)
        self.assertEqual(captured[1][2], self.converter.anim_layer)

    def test_convert_light_animation_drives_mmd_light_controller_color(self):
        """PMX light controllers receive shader-facing color keys."""
        controller = create_mmd_light_controller()
        frame = _light_frame(10, (0.5, -1.0, 1.0), (0.25, 0.5, 0.75))

        self.assertTrue(self.converter._convert_light_animation([frame]))

        self.assertEqual(
            cmds.keyframe(f"{controller}.mmd_light_colorR", query=True, timeChange=True),
            [10.0],
        )
        cmds.currentTime(10, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{controller}.mmd_light_colorR"), 0.25, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{controller}.mmd_light_colorG"), 0.5, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{controller}.mmd_light_colorB"), 0.75, places=6)

    def test_convert_self_shadow_animation_keys_mode_and_distance(self):
        """Self-shadow mode is stepped while its raw distance stays linear."""
        self.converter.use_animation_layers = False
        controller = create_mmd_light_controller()
        cmds.setKeyframe(controller, attribute="rotateX", time=0, value=15.0)
        cmds.setKeyframe(controller, attribute="mmd_light_colorR", time=0, value=0.25)
        frames = [_shadow_frame(0, 1, 3.0), _shadow_frame(10, 2, 7.0)]

        with patch.object(
            vmd_light_animation_module.cmds,
            "keyTangent",
            wraps=cmds.keyTangent,
        ) as key_tangent:
            self.assertTrue(self.converter._convert_self_shadow_animation(frames))

        mode_plug = f"{controller}.{MMD_SELF_SHADOW_MODE_ATTR}"
        distance_plug = f"{controller}.{MMD_SELF_SHADOW_DISTANCE_ATTR}"
        edit_calls = [call for call in key_tangent.call_args_list if call.kwargs.get("edit")]
        self.assertEqual(len(edit_calls), 1)
        self.assertEqual(edit_calls[0].args[0].rsplit("|", 1)[-1], mode_plug.rsplit("|", 1)[-1])
        self.assertEqual(cmds.keyframe(mode_plug, query=True, timeChange=True), [0.0, 10.0])
        self.assertEqual(cmds.keyframe(distance_plug, query=True, timeChange=True), [0.0, 10.0])
        mode_curve = cmds.listConnections(mode_plug, source=True, destination=False, type="animCurve")[0]
        self.assertEqual(
            cmds.keyTangent(mode_curve, query=True, outTangentType=True),
            ["step", "step"],
        )

        cmds.currentTime(5, edit=True)
        self.assertEqual(cmds.getAttr(mode_plug), 1)
        self.assertAlmostEqual(cmds.getAttr(distance_plug), 5.0, places=6)
        self.assertEqual(cmds.keyframe(f"{controller}.rotateX", query=True, timeChange=True), [0.0])
        self.assertEqual(cmds.keyframe(f"{controller}.mmd_light_colorR", query=True, timeChange=True), [0.0])

    def test_convert_self_shadow_animation_resolves_anim_layer_curve(self):
        """Layered self-shadow keys use the layer curve for stepped tangents."""
        controller = create_mmd_light_controller()
        cmds.setAttr(f"{controller}.{MMD_SELF_SHADOW_MODE_ATTR}", 2)
        cmds.setAttr(f"{controller}.{MMD_SELF_SHADOW_DISTANCE_ATTR}", 0.9)
        self.converter.anim_layer = cmds.animLayer("shadow_layer", override=False, weight=1.0)
        frames = [_shadow_frame(0, 1, 3.0), _shadow_frame(10, 2, 7.0)]

        self.assertTrue(self.converter._convert_self_shadow_animation(frames))

        mode_plug = f"{controller}.{MMD_SELF_SHADOW_MODE_ATTR}"
        mode_curve = cmds.animLayer(
            self.converter.anim_layer,
            query=True,
            findCurveForPlug=mode_plug,
        )
        if isinstance(mode_curve, (list, tuple)):
            self.assertEqual(len(mode_curve), 1)
            mode_curve = mode_curve[0]
        self.assertTrue(mode_curve)
        self.assertEqual(
            cmds.keyTangent(mode_curve, query=True, outTangentType=True),
            ["step", "step"],
        )
        layer_attrs = cmds.animLayer(self.converter.anim_layer, query=True, attribute=True) or []
        controller_short = controller.rsplit("|", 1)[-1]
        self.assertIn(f"{controller_short}.{MMD_SELF_SHADOW_MODE_ATTR}", layer_attrs)
        self.assertIn(f"{controller_short}.{MMD_SELF_SHADOW_DISTANCE_ATTR}", layer_attrs)
        cmds.currentTime(0, edit=True)
        self.assertEqual(cmds.getAttr(mode_plug), 1)
        self.assertAlmostEqual(cmds.getAttr(f"{controller}.{MMD_SELF_SHADOW_DISTANCE_ATTR}"), 3.0, places=6)
        cmds.currentTime(5, edit=True)
        self.assertEqual(cmds.getAttr(mode_plug), 1)
        self.assertAlmostEqual(cmds.getAttr(f"{controller}.{MMD_SELF_SHADOW_DISTANCE_ATTR}"), 5.0, places=6)

    def test_clear_existing_light_motion_clears_controller_and_shape_color_keys(self):
        """Clearing light motion removes controller and legacy shape color keys."""
        controller = create_mmd_light_controller()
        light_shape = cmds.listRelatives(controller, shapes=True, type="directionalLight")[0]

        for source_plug in cmds.listConnections(f"{light_shape}.color", source=True, destination=False, plugs=True) or []:
            cmds.disconnectAttr(source_plug, f"{light_shape}.color")

        cmds.setKeyframe(controller, attribute="rotateX", time=3, value=20.0)
        cmds.setKeyframe(controller, attribute="mmd_light_colorR", time=3, value=0.4)
        cmds.setKeyframe(controller, attribute=MMD_SELF_SHADOW_MODE_ATTR, time=3, value=2)
        cmds.setKeyframe(controller, attribute=MMD_SELF_SHADOW_DISTANCE_ATTR, time=3, value=8.0)
        cmds.setKeyframe(light_shape, attribute="colorR", time=3, value=0.8)

        self.converter._clear_existing_light_motion()

        self.assertIsNone(cmds.keyframe(controller, attribute="rotateX", query=True, timeChange=True))
        self.assertIsNone(cmds.keyframe(controller, attribute="mmd_light_colorR", query=True, timeChange=True))
        self.assertIsNone(cmds.keyframe(controller, attribute=MMD_SELF_SHADOW_MODE_ATTR, query=True, timeChange=True))
        self.assertIsNone(
            cmds.keyframe(controller, attribute=MMD_SELF_SHADOW_DISTANCE_ATTR, query=True, timeChange=True)
        )
        self.assertIsNone(cmds.keyframe(light_shape, attribute="colorR", query=True, timeChange=True))

    def test_reimport_on_new_layer_does_not_keep_previous_layer_offset(self):
        """A second layered import plays the new light, not the sum of both."""
        controller = create_mmd_light_controller()
        frames = [_light_frame(0, (0.5, -1.0, 0.5), (0.2, 0.4, 0.6)), _light_frame(10, (-0.5, -1.0, 0.5), (0.8, 0.6, 0.4))]
        attrs = ("rotateX", "rotateY", "mmd_light_colorR", "mmd_light_colorG")
        results = []
        for name in ("first_layer", "second_layer"):
            cmds.currentTime(10, edit=True)
            self.converter._clear_existing_light_motion()
            self.converter.anim_layer = cmds.animLayer(name, override=False, weight=1.0)
            self.assertTrue(self.converter._convert_light_animation(frames))
            cmds.currentTime(0, edit=True)
            results.append([cmds.getAttr(f"{controller}.{attr}") for attr in attrs])

        for first, second in zip(*results):
            self.assertAlmostEqual(first, second, places=4)

    def test_clear_existing_shadow_motion_preserves_light_keys(self):
        """Shadow-only clearing preserves existing light direction and color keys."""
        controller = create_mmd_light_controller()
        cmds.setKeyframe(controller, attribute="rotateX", time=3, value=20.0)
        cmds.setKeyframe(controller, attribute="mmd_light_colorR", time=3, value=0.4)
        cmds.setKeyframe(controller, attribute=MMD_SELF_SHADOW_MODE_ATTR, time=3, value=2)
        cmds.setKeyframe(controller, attribute=MMD_SELF_SHADOW_DISTANCE_ATTR, time=3, value=8.0)

        self.converter._clear_existing_shadow_motion()

        self.assertEqual(cmds.keyframe(controller, attribute="rotateX", query=True, timeChange=True), [3.0])
        self.assertEqual(cmds.keyframe(controller, attribute="mmd_light_colorR", query=True, timeChange=True), [3.0])
        self.assertIsNone(cmds.keyframe(controller, attribute=MMD_SELF_SHADOW_MODE_ATTR, query=True, timeChange=True))
        self.assertIsNone(
            cmds.keyframe(controller, attribute=MMD_SELF_SHADOW_DISTANCE_ATTR, query=True, timeChange=True)
        )

    def test_convert_light_animation_via_convert(self):
        """convert() dispatches VMD light frames to light conversion."""
        vmd_data = VmdData()
        vmd_data.bone_frames = []
        vmd_data.morph_frames = []
        vmd_data.camera_frames = []
        vmd_data.light_frames = [_light_frame(0, (0.5, -1.0, 0.5), (0.8, 0.8, 0.8))]
        vmd_data.shadow_frames = []
        vmd_data.ik_show_hide_frames = []
        vmd_data.header.model_name = "TestLight"

        result = self.converter.convert(vmd_data, scene_animation_only=True)
        self.assertTrue(result)
        self.assertTrue(cmds.objExists(DEFAULT_LIGHT_NAME))

        color_keys = cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.colorR", query=True, timeChange=True)
        self.assertIsNotNone(color_keys)
        self.assertGreater(len(color_keys), 0)
        rot_keys = cmds.keyframe(f"{DEFAULT_LIGHT_NAME}.rotateX", query=True, timeChange=True)
        self.assertIsNotNone(rot_keys)
        self.assertGreater(len(rot_keys), 0)

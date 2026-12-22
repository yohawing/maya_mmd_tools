"""VMD bone keying and quaternion conversion tests."""

from array import array
import ctypes
import math
from unittest.mock import MagicMock, patch

import maya.api.OpenMaya as om
import maya.cmds as cmds

from mmd_tools.converters.vmd_bone_animation import convert_bone_animation, _sparse_rotation_by_time
from mmd_tools.converters import vmd_joint_rotation
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.converters.vmd_context import VmdBoneAnimationContext
from mmd_tools.converters.vmd_registered_sparse import RegisteredSparseBoneFrame
from mmd_tools.converters.vmd_runtime_channels import collect_native_channels
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.core.constants import ATTR_MMD_BONE_INDEX, ATTR_MMD_BONE_NAME
from tests.common.maya_test_base import MayaTestBase


def _bone_frame(bone_name, frame_number, position, rotation=(0.0, 0.0, 0.0, 1.0)):
    frame = VmdBoneFrame()
    frame.bone_name = bone_name
    frame.frame_number = frame_number
    frame.position = position
    frame.rotation = rotation
    return frame


class TestVmdBoneAnimation(MayaTestBase):
    """Bone keying and quaternion conversion tests."""

    def setUp(self):
        super().setUp()
        self.converter = VmdConverter()

    def test_layer_adds_existing_channels_together_and_skips_empty_requests(self):
        from mmd_tools.converters.vmd_anim_layer import add_existing_attrs_to_anim_layer

        joint = cmds.createNode("joint")
        layer = cmds.animLayer("motion")
        with patch.object(cmds, "animLayer", wraps=cmds.animLayer) as edit:
            add_existing_attrs_to_anim_layer(layer, joint, ["missing"])
            add_existing_attrs_to_anim_layer(layer, joint, iter(["translateX", "missing", "rotateZ"]))
            edit.assert_called_once()
        self.assertEqual(cmds.animLayer(layer, query=True, attribute=True),
                         [joint + ".translateX", joint + ".rotateZ"])

    def test_secondary_layer_samples_only_connected_channels_at_each_key(self):
        from mmd_tools.converters import vmd_bone_animation as animation

        control = cmds.createNode("transform")
        cmds.setAttr(control + ".translateY", 3.0)
        for frame in (1, 5):
            cmds.setKeyframe(control, attribute="translateX", time=frame, value=frame)
        self.converter.anim_layer = cmds.animLayer("secondary", override=False)
        self.converter._bone_bind_poses["bone"] = (0.0, 0.0, 0.0)
        channels = ("translateX", "translateY", "translateZ")
        frames = [_bone_frame("bone", frame, (4.0, 7.0, 0.0)) for frame in (1, 5)]
        with patch.object(animation, "_base_ui_value_at_frame", wraps=animation._base_ui_value_at_frame) as read:
            animation.set_bone_keyframes(self.converter._bone_animation_context(), control, frames, "bone", {
                "attr_targets": {channel: (control, channel) for channel in channels},
                "secondary_control_channels": channels,
                "skip_rotate": True,
            })
        self.assertEqual([call.args[1] for call in read.call_args_list], ["translateX", "translateX"])
        for frame in (1, 5):
            self.assertAlmostEqual(cmds.getAttr(control + ".translateX", time=frame), 4.0)
            self.assertAlmostEqual(cmds.getAttr(control + ".translateY", time=frame), 7.0)

    def test_secondary_unlock_preparation_failure_restores_prior_locks(self):
        from mmd_tools.converters.vmd_bone_animation import set_bone_keyframes

        control = cmds.createNode("transform", name="secondary_unlock_failure")
        channels = ("rotateX", "rotateY")
        for channel in channels:
            cmds.setAttr(f"{control}.{channel}", lock=True, keyable=False)
        get_attr = cmds.getAttr

        def fail_second_lock(plug, **kwargs):
            if plug == f"{control}.rotateY" and kwargs.get("lock"):
                raise RuntimeError("injected lock query failure")
            return get_attr(plug, **kwargs)

        with patch.object(cmds, "getAttr", side_effect=fail_second_lock):
            with self.assertRaisesRegex(RuntimeError, "injected lock query failure"):
                set_bone_keyframes(
                    self.converter._bone_animation_context(), control, [], "bone",
                    {"attr_targets": {channel: (control, channel) for channel in channels},
                     "secondary_control_channels": channels},
                )
        for channel in channels:
            self.assertTrue(cmds.getAttr(f"{control}.{channel}", lock=True))
            self.assertFalse(cmds.getAttr(f"{control}.{channel}", keyable=True))

    def test_secondary_locked_channels_import_and_restore_locks(self):
        from mmd_tools.converters.vmd_bone_animation import set_bone_keyframes

        joint = cmds.joint(name="secondary_source")
        control = cmds.createNode("transform", name="secondary_control")
        channels = tuple(f"{family}{axis}" for family in ("translate", "rotate") for axis in "XYZ")
        for channel in channels:
            cmds.setAttr(f"{control}.{channel}", lock=True, keyable=False)
        self.converter._bone_bind_poses["bone"] = (2.0, 0.0, 0.0)
        set_bone_keyframes(
            self.converter._bone_animation_context(), joint,
            [_bone_frame("bone", 10, (3.0, 0.0, 0.0))], "bone",
            {"attr_targets": {channel: (control, channel) for channel in channels},
             "secondary_control_channels": channels},
        )
        for channel in channels:
            self.assertTrue(cmds.getAttr(f"{control}.{channel}", lock=True))
            self.assertFalse(cmds.getAttr(f"{control}.{channel}", keyable=True))
        cmds.currentTime(10, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{control}.translateX"), 5.0)

    def test_rotation_bind_terms_are_reused_only_within_keying_context(self):
        """A later keying batch must observe rebuilt bind maps, including JO/order."""
        joint = cmds.joint(name="cached_rotation_joint")
        cmds.setAttr(f"{joint}.jointOrient", 15.0, 30.0, -20.0)
        self.converter.bone_index_to_joint = {1: joint}
        self.converter._bone_parent_map = {1: 0}
        parent = om.MTransformationMatrix()
        parent.setRotation(om.MEulerRotation(.2, -.3, .1).asQuaternion())
        child = om.MTransformationMatrix()
        child.setRotation(om.MEulerRotation(.4, .1, -.2).asQuaternion())
        self.converter._runtime_bind_world_matrices = {0: parent.asMatrix(), 1: child.asMatrix()}
        self.converter._runtime_no_orient_bind_world_matrices = {0: om.MMatrix(), 1: om.MMatrix()}
        samples = [(0., 0., 0., 1.), (.1, .2, .3, math.sqrt(.86)), (-.3, .1, .2, math.sqrt(.86))]
        for order in range(6):
            cmds.setAttr(f"{joint}.rotateOrder", order)
            self.converter._joint_orient_cache = {}
            expected = [self.converter._convert_vmd_quat_to_joint_rotate(joint, *q) for q in samples]
            convert = self.converter._bone_animation_context().convert_vmd_quat_to_joint_rotate
            with patch.object(vmd_joint_rotation, "_bind_space_terms", wraps=vmd_joint_rotation._bind_space_terms) as prepare:
                actual = [convert(joint, *q) for q in samples]
                self.assertEqual(prepare.call_count, 1)
            for actual_rotation, expected_rotation in zip(actual, expected):
                for value, target in zip(actual_rotation, expected_rotation):
                    self.assertAlmostEqual(value, target, places=10)

        child.setRotation(om.MEulerRotation(-.5, .3, .2).asQuaternion())
        self.converter._runtime_bind_world_matrices[1] = child.asMatrix()
        expected = self.converter._convert_vmd_quat_to_joint_rotate(joint, *samples[1])
        new_convert = self.converter._bone_animation_context().convert_vmd_quat_to_joint_rotate
        self.assertNotEqual(convert(joint, *samples[1]), expected)
        for value, target in zip(new_convert(joint, *samples[1]), expected):
            self.assertAlmostEqual(value, target, places=10)

    def test_sparse_control_rotation_reads_orders_once_per_track(self):
        """Control basis conversion preserves samples without per-key scene reads."""
        joint = cmds.joint(name="basis_source_joint")
        control = cmds.createNode("transform", name="basis_destination_control")
        cmds.setAttr(f"{joint}.rotateOrder", 2)
        cmds.setAttr(f"{control}.rotateOrder", 4)
        context = self.converter._bone_animation_context()
        frames = [_bone_frame("bone", i, (0., 0., 0.)) for i in range(5)]
        route = {"authoring_basis": (0., 0., 0., 1.), "attr_targets": {"rotateX": (control, "rotateX")}}
        # Prime the existing JO cache so this count concerns only the basis conversion.
        self.converter._get_joint_orient_cache(joint)
        with patch.object(cmds, "getAttr", wraps=cmds.getAttr) as get_attr:
            samples = _sparse_rotation_by_time(context, joint, frames, route)
        self.assertEqual(samples, {float(i): (0., 0., 0.) for i in range(5)})
        self.assertEqual(get_attr.call_count, 2)

    def test_solver_rotation_orders_maya_times_and_keeps_last_duplicate(self):
        from mmd_tools.converters.vmd_bone_animation import _set_bone_keyframes_impl

        context = MagicMock(use_animation_layers=False, motion_scale=1.0, bone_bind_poses={})
        context.vmd_frame_to_maya_time.side_effect = lambda t: t * 0.5
        context.convert_vmd_quat_to_joint_rotate.side_effect = lambda joint, x, y, z, w: (x, y, z)
        frames = [_bone_frame("bone", t, (0, 0, 0), (x, 0, 0, 1)) for t, x in [(4, 1), (2, 2), (4, 3)]]
        route = {"skip_rotate": True, "ik_solver_rotate": {"solver": "ik", "slot": 0}}
        _set_bone_keyframes_impl(context, "joint", frames, "bone", route)
        node, samples = context.batch_key_scalar_channels.call_args.args
        self.assertEqual(node, "ik")
        self.assertEqual(samples["inputRotate[0].inputRotateElementX"], [(1., 2.), (2., 3.)])

    def test_legacy_vmd_layer_weight_zero_restores_preimport_joint_value(self):
        """An authored VMD layer must yield to the joint baseline at weight zero."""
        joint = cmds.joint(name="vmd_layer_weight_zero_joint")
        cmds.setAttr(f"{joint}.translateX", 2.0)
        layer = cmds.animLayer("vmd_weight_zero_layer", override=False, weight=1.0)
        self.converter.anim_layer = layer
        self.converter.bone_name_mapping = {"センター": joint}
        self.converter._bone_bind_poses["センター"] = (2.0, 0.0, 0.0)

        self.assertTrue(
            self.converter._convert_bone_animation(
                [_bone_frame("センター", 10, (3.0, 0.0, 0.0))]
            )
        )
        cmds.currentTime(10, edit=True)
        self.assertNotAlmostEqual(cmds.getAttr(f"{joint}.translateX"), 2.0)
        cmds.animLayer(layer, edit=True, weight=0.0)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateX"), 2.0)

    def test_registered_semantic_rotation_drives_layer_quaternion_time(self):
        """Compiled semantic rotation uses Bezier-warped slerp on an animLayer."""
        joint = cmds.joint(name="registered_semantic_layer_joint")
        cmds.select(clear=True)
        layer = cmds.animLayer("registered_semantic_layer", override=False, weight=1.0)
        self.converter.use_animation_layers = True
        self.converter.anim_layer = layer
        self.converter.bone_name_mapping = {"回転": joint}
        self.converter.bone_index_to_joint = {0: joint}
        self.converter._bone_bind_poses["回転"] = (0.0, 0.0, 0.0)
        linear = (0.0, 0.0, 1.0, 1.0)
        nonlinear = (0.4, 0.0, 0.55, 1.0)
        semantic_start = {
            "translate_x": linear,
            "translate_y": linear,
            "translate_z": linear,
            "rotation": linear,
        }
        semantic_end = {**semantic_start, "rotation": nonlinear}
        half_sqrt = math.sqrt(0.5)
        frames = [
            RegisteredSparseBoneFrame(
                "回転",
                0,
                0,
                (0.0, 0.0, 0.0),
                (0.0, 0.0, 0.0, 1.0),
                semantic_start,
            ),
            RegisteredSparseBoneFrame(
                "回転",
                0,
                10,
                (0.0, 0.0, 0.0),
                (-half_sqrt, 0.0, 0.0, half_sqrt),
                semantic_end,
            ),
        ]

        self.assertTrue(self.converter._convert_bone_animation(frames))

        time_curves = cmds.ls(type="animCurveTT") or []
        self.assertEqual(len(time_curves), 1)
        cmds.currentTime(5, edit=True)
        time_value = float(cmds.getAttr(f"{time_curves[0]}.output"))
        self.assertNotAlmostEqual(time_value, 5.0, places=3)

        low, high = 0.0, 1.0
        for _ in range(50):
            u = (low + high) * 0.5
            inv = 1.0 - u
            x = 3 * inv * inv * u * nonlinear[0] + 3 * inv * u * u * nonlinear[2] + u**3
            if x < 0.5:
                low = u
            else:
                high = u
        u = (low + high) * 0.5
        inv = 1.0 - u
        expected_time = 10.0 * (
            3 * inv * inv * u * nonlinear[1]
            + 3 * inv * u * u * nonlinear[3]
            + u**3
        )
        self.assertAlmostEqual(time_value, expected_time, places=5)
        for axis in "XYZ":
            curves = cmds.keyframe(
                f"{joint}.rotate{axis}", query=True, name=True
            ) or []
            self.assertEqual(len(curves), 1)
            self.assertEqual(
                cmds.rotationInterpolation(curves[0], query=True),
                "quaternionSlerp",
            )

    def test_bone_animation_context_exposes_legacy_keying_state(self):
        """Legacy bone helper state is passed through an explicit context object."""
        self.converter.bone_name_mapping["センター"] = "center_joint"
        self.converter._bone_bind_poses["センター"] = (1.0, 2.0, 3.0)
        self.converter._failed_bones.add("missing")

        context = self.converter._bone_animation_context()

        self.assertIsInstance(context, VmdBoneAnimationContext)
        self.assertIs(context.bone_name_mapping, self.converter.bone_name_mapping)
        self.assertIs(context.bone_bind_poses, self.converter._bone_bind_poses)
        self.assertIs(context.failed_bones, self.converter._failed_bones)
        self.assertEqual(context.motion_scale, self.converter.motion_scale)
        self.assertEqual(context.vmd_frame_to_maya_time(30), self.converter.vmd_frame_to_maya_time(30))

    def test_missing_bone_detail_is_debug_while_converted_aggregate_is_info(self):
        """Per-missing-bone detail is DEBUG; Converted aggregate stays INFO."""
        logger_mock = MagicMock()
        self.converter.logger = logger_mock
        self.converter.bone_name_mapping = {}
        self.converter._failed_bones = set()
        self.converter.use_animation_layers = False

        frames = [_bone_frame("存在しないボーン", 0, (1.0, 2.0, 3.0))]
        result = convert_bone_animation(self.converter._bone_animation_context(), frames)

        self.assertFalse(result)
        self.assertIn("存在しないボーン", self.converter._failed_bones)

        debug_msgs = [call[0][0] for call in logger_mock.debug.call_args_list if call[0]]
        info_msgs = [call[0][0] for call in logger_mock.info.call_args_list if call[0]]
        missing_detail = "Bone '存在しないボーン' not found"
        self.assertIn(missing_detail, debug_msgs)
        self.assertNotIn(missing_detail, info_msgs)
        self.assertTrue(
            any(
                isinstance(msg, str) and msg.startswith("Converted ") and "bone animations" in msg
                for msg in info_msgs
            ),
            "expected INFO aggregate Converted log, got %r" % (info_msgs,),
        )
        self.assertFalse(
            any(
                isinstance(msg, str) and msg.startswith("Converted ") and "bone animations" in msg
                for msg in debug_msgs
            ),
            "Converted aggregate must remain INFO, not DEBUG",
        )

    def test_legacy_bone_keyframes_use_bind_pose_without_accumulation(self):
        """レガシー VMD パスは現在フレーム値ではなく bind pose + VMD offset を key する。"""
        joint = cmds.joint(name="legacy_bind_pose_joint")
        cmds.setAttr(f"{joint}.translate", 100.0, 100.0, 100.0, type="double3")
        self.converter.use_animation_layers = False
        self.converter._bone_bind_poses["センター"] = (3.0, 4.0, 5.0)

        frames = [
            _bone_frame("センター", 0, (1.0, 2.0, 3.0)),
            _bone_frame("センター", 10, (2.0, 3.0, 4.0)),
        ]
        self.converter._set_bone_keyframes(joint, frames, "センター")

        cmds.currentTime(0, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateX"), 4.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateY"), 6.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateZ"), 2.0, places=6)

        cmds.currentTime(10, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateX"), 5.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateY"), 7.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateZ"), 1.0, places=6)

        cmds.delete(joint)

    def test_split_translation_route_only_removes_the_control_owned_baseline(self):
        joint = cmds.joint(name="split_joint")
        control = cmds.createNode("transform", name="split_control")
        self.converter.use_animation_layers = False
        self.converter._bone_bind_poses["bone"] = (10.0, 20.0, 30.0)
        route = {
            "attr_targets": {"translateY": (control, "translateX")},
            "control_owned_channels": ("translateY",),
            "skip_rotate": True,
        }
        frames = [_bone_frame("bone", t, (t, t + 1, t + 2)) for t in (0, 10)]
        self.converter._set_bone_keyframes(joint, frames, "bone", route)
        for plug, expected in ((joint + ".translateX", [10, 20]), (control + ".translateX", [1, 11]),
                               (joint + ".translateZ", [28, 18])):
            self.assertEqual(cmds.keyframe(plug, query=True, valueChange=True), expected)
        self.assertFalse(cmds.keyframe(joint + ".rotateX", query=True, keyframeCount=True))
        cmds.delete(joint, control)

    def test_control_owned_translate_keys_motion_delta_without_bind_duplication(self):
        """Control Rig translate baseline と VMD keyer で bind 値を二重加算しない。"""
        joint = cmds.joint(name="control_owned_translate_joint")
        control = cmds.createNode("transform", name="control_owned_translate_CTRL")
        self.converter.use_animation_layers = False
        self.converter._bone_bind_poses["センター"] = (3.0, 4.0, 5.0)
        route = {
            "attr_targets": {
                attr: (control, attr)
                for attr in ("translateX", "translateY", "translateZ")
            },
            "control_owned": True,
            "control_owned_channels": (
                "translateX",
                "translateY",
                "translateZ",
            ),
        }

        self.converter._set_bone_keyframes(
            joint,
            [_bone_frame("センター", 8, (1.0, 2.0, 3.0))],
            "センター",
            route,
        )

        cmds.currentTime(8, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{control}.translateX"), 1.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{control}.translateY"), 2.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{control}.translateZ"), -3.0, places=6)
        cmds.delete(joint, control)

    def test_namespace_less_duplicate_bones_key_only_explicit_target_root(self):
        """Same bone name/index on two roots keys only the explicitly selected model."""
        root_a = cmds.group(empty=True, name="bone_model_a_root")
        root_b = cmds.group(empty=True, name="bone_model_b_root")
        cmds.select(clear=True)
        joint_a = cmds.joint(name="bone_model_a_center")
        cmds.parent(joint_a, root_a)
        cmds.select(clear=True)
        joint_b = cmds.joint(name="bone_model_b_center")
        cmds.parent(joint_b, root_b)
        for joint in (joint_a, joint_b):
            cmds.addAttr(joint, longName=ATTR_MMD_BONE_NAME, dataType="string")
            cmds.addAttr(joint, longName=ATTR_MMD_BONE_INDEX, attributeType="long")
            cmds.setAttr(f"{joint}.{ATTR_MMD_BONE_NAME}", "センター", type="string")
            cmds.setAttr(f"{joint}.{ATTR_MMD_BONE_INDEX}", 0)

        self.converter.use_animation_layers = False
        self.converter._build_name_mappings(target_model=root_b)
        self.converter._bone_bind_poses["センター"] = (0.0, 0.0, 0.0)
        self.assertTrue(
            self.converter._convert_bone_animation(
                [_bone_frame("センター", 9, (1.0, 2.0, 3.0))]
            )
        )

        self.assertIsNone(cmds.keyframe(joint_a, query=True))
        self.assertIn(9.0, cmds.keyframe(joint_b, query=True, timeChange=True))

    def test_motion_scale_affects_bone_translate_offset_only(self):
        """motion_scale は bind pose ではなく VMD translate offset にだけ適用する。"""
        joint = cmds.joint(name="legacy_motion_scale_joint")
        self.converter.use_animation_layers = False
        self.converter.motion_scale = 2.0
        self.converter._bone_bind_poses["センター"] = (3.0, 4.0, 5.0)

        frames = [_bone_frame("センター", 12, (1.0, 2.0, 3.0))]
        self.converter._set_bone_keyframes(joint, frames, "センター")

        cmds.currentTime(12, edit=True)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateX"), 5.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateY"), 8.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.translateZ"), -1.0, places=6)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateX"), 0.0, places=6)

        cmds.delete(joint)

    def test_bone_motion_uses_motion_scale_only(self):
        self.converter.motion_scale = 1.5

        self.assertEqual(self.converter._bone_animation_context().motion_scale, 1.5)

    def test_fps_60_bone_keys_vmd_frame_30_at_maya_time_60(self):
        """60fps import では VMD frame 30 の bone key を Maya time 60 に置く。"""
        joint = cmds.joint(name="legacy_fps_60_joint")
        self.converter.use_animation_layers = False
        self.converter.fps = 60.0
        self.converter._bone_bind_poses["センター"] = (0.0, 0.0, 0.0)

        frames = [_bone_frame("センター", 30, (1.0, 2.0, 3.0))]
        self.converter._set_bone_keyframes(joint, frames, "センター")

        self.assertEqual(cmds.keyframe(joint, attribute="translateX", query=True, timeChange=True), [60.0])

        cmds.delete(joint)

    def test_motion_scale_affects_runtime_local_translate_delta_only(self):
        """runtime local values are not post-scaled after clip preparation."""
        joint = cmds.joint(name="runtime_motion_scale_joint")
        self.converter.motion_scale = 2.0
        self.converter.bone_index_to_joint = {0: joint}
        self.converter._bone_bind_poses[joint] = (3.0, 4.0, 5.0)
        channel_values = self.converter._create_runtime_joint_channel_arrays()
        static_state = self.converter._create_runtime_joint_channel_static_state()

        self.converter._append_bone_locals_to_channel_arrays(
            {0: (4.0, 6.0, 2.0, 10.0, 20.0, 30.0)},
            channel_values,
            static_state,
        )

        self.assertAlmostEqual(static_state[joint]["translateX"]["first"], 4.0, places=6)
        self.assertAlmostEqual(static_state[joint]["translateY"]["first"], 6.0, places=6)
        self.assertAlmostEqual(static_state[joint]["translateZ"]["first"], 2.0, places=6)
        self.assertAlmostEqual(static_state[joint]["rotateX"]["first"], math.radians(10.0), places=6)

        cmds.delete(joint)

    def test_native_channel_columns_match_streaming_static_prefix(self):
        joints = {i: cmds.joint(name="batch_{}".format(i)) for i in range(2)}
        self.converter.bone_index_to_joint = joints
        self.converter._static_eps_translate = 0.01
        self.converter._static_eps_rotate = math.radians(0.01)
        raw = []
        for i in range(12):
            delta = i * 0.001 if i != 9 else 2.0
            raw.extend((delta, 4.0, i, -delta, -0.0, 30.0, i, 0.0, -i, i, 0.0, i))
        data = (ctypes.c_float * len(raw))(*raw)
        batch = dict(local_channels=data, bone_count=2, frame_count=12, ordered_bone_indices=(1, 0))
        expected = self.converter._create_runtime_joint_channel_arrays()
        states = self.converter._create_runtime_joint_channel_static_state()
        for frame in range(12):
            row = self.converter._native_local_channel_batch_for_frame(batch, frame)
            self.converter._append_bone_locals_to_channel_arrays(row, expected, states)
        actual = self.converter._create_runtime_joint_channel_arrays()
        observed = self.converter._create_runtime_joint_channel_static_state()
        eps = (0.01, math.radians(0.01))
        self.assertFalse(collect_native_channels(batch, 12, {0: "same", 1: "same"}, eps, actual, observed))
        for buffer in (data, array("d", data)):
            batch["local_channels"] = buffer
            actual = self.converter._create_runtime_joint_channel_arrays()
            observed = self.converter._create_runtime_joint_channel_static_state()
            self.assertTrue(collect_native_channels(batch, 12, joints, eps, actual, observed))
            self.assertEqual(observed, states)
            for joint, channels in expected.items():
                for attr, values in channels.items():
                    if values is None:
                        self.assertIsNone(actual[joint][attr])
                    else:
                        self.assertEqual(list(actual[joint][attr]), list(values))

    def test_convert_vmd_quat_to_joint_rotate_keeps_rest_joint_orient(self):
        """Rig live 経路では VMD identity が JO 付き REST を壊さない。"""
        joint = cmds.joint(name="legacy_joint_orient_joint")
        cmds.setAttr(f"{joint}.jointOrient", 0.0, 0.0, 45.0)
        cmds.setAttr(f"{joint}.rotateOrder", 0)

        rx, ry, rz = self.converter._convert_vmd_quat_to_joint_rotate(
            joint,
            0.0,
            0.0,
            0.0,
            1.0,
        )

        self.assertAlmostEqual(rx, 0.0, places=6)
        self.assertAlmostEqual(ry, 0.0, places=6)
        self.assertAlmostEqual(rz, 0.0, places=6)

        cmds.delete(joint)

    def test_convert_vmd_quat_to_joint_rotate_matches_no_jo_skinning_delta(self):
        """非 identity VMD 回転は JO 付き joint.rotate 空間へ共役変換する。"""
        joint = cmds.joint(name="legacy_joint_orient_motion_joint")
        cmds.setAttr(f"{joint}.jointOrient", 0.0, 45.0, 0.0)
        cmds.setAttr(f"{joint}.rotateOrder", 0)

        bind_world = om.MMatrix(cmds.getAttr(f"{joint}.worldMatrix[0]"))
        q_maya = om.MEulerRotation(math.radians(90.0), 0.0, 0.0).asQuaternion()
        rx, ry, rz = self.converter._convert_vmd_quat_to_joint_rotate(
            joint,
            -q_maya.x,
            -q_maya.y,
            q_maya.z,
            q_maya.w,
        )
        cmds.setAttr(f"{joint}.rotate", rx, ry, rz, type="double3")

        actual_world = om.MMatrix(cmds.getAttr(f"{joint}.worldMatrix[0]"))
        actual_skinning = bind_world.inverse() * actual_world
        expected_tfm = om.MTransformationMatrix()
        expected_tfm.setRotation(q_maya)
        expected_skinning = expected_tfm.asMatrix()

        for i in range(16):
            self.assertAlmostEqual(actual_skinning[i], expected_skinning[i], places=5)

        cmds.delete(joint)

"""Tests for Experimental sparse VMD rotation time-curve authoring."""

from __future__ import annotations

import json
import math
from unittest.mock import patch

import maya.cmds as cmds

from mmd_tools.converters.vmd_scene_collector import VmdSceneCollector
from mmd_tools.converters.vmd_registered_sparse import RegisteredSparseBoneFrame
from mmd_tools.converters.vmd_rotation_time_curve import (
    _replace_time_keys_with_commands,
    _resolve_quaternion_curves,
    apply_vmd_rotation_time_curve,
    apply_vmd_scalar_rotation_time_curve,
    capture_vmd_rotation_time_curve_snapshot,
    commit_vmd_rotation_time_curve_disable,
    delete_vmd_rotation_time_curves_for_controls,
    detach_and_delete_vmd_rotation_time_curve,
    record_vmd_rotation_time_curve_metadata,
    restore_vmd_rotation_time_curve_snapshot,
    resolve_vmd_rotation_time_curve_record,
    stage_vmd_rotation_time_curve_disable,
)
from mmd_tools.core import mmd_control_rig_motion
from tests.common.maya_test_base import MayaTestBase


def _interpolation_bytes(rotation=(13, 102, 38, 127)) -> bytes:
    values = [20] * 64
    for index, value in zip((3, 7, 11, 15), rotation):
        values[index] = value
    return bytes(values)


class TestVmdRotationTimeCurve(MayaTestBase):
    def test_time_key_replacement_preserves_prior_lock_across_undo(self):
        curve = cmds.createNode("animCurveTT")
        for locked in (False, True):
            cmds.lockNode(curve, lockName=locked)
            _replace_time_keys_with_commands(curve, [0, 30])
            _replace_time_keys_with_commands(curve, [5, 20])
            cmds.undo()
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [0, 30])
            self.assertEqual(cmds.lockNode(curve, query=True, lockName=True), [locked])
            cmds.redo()
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [5, 20])
            self.assertEqual(cmds.lockNode(curve, query=True, lockName=True), [locked])
            with patch.object(cmds, "setKeyframe", side_effect=RuntimeError("forced write failure")):
                with self.assertRaisesRegex(RuntimeError, "forced write failure"):
                    _replace_time_keys_with_commands(curve, [10, 15])
            self.assertEqual(cmds.lockNode(curve, query=True, lockName=True), [locked])
            cmds.undo()
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [5, 20])

    def test_command_fallback_replaces_keys_without_deleting_time_curve(self):
        _, plugs = self._quaternion_control()

        def apply(times):
            frames = [{"frame_number": t, "interpolation": _interpolation_bytes()} for t in times]
            return apply_vmd_rotation_time_curve(frames, plugs, "bone")

        with patch.object(cmds, "mmdVmdTimeCurveKeys", None, create=True):
            record = apply([0, 10, 30])
            curve = cmds.ls(record["rotationTimeCurveUuid"])[0]
            outputs = cmds.listConnections(curve + ".output", destination=True, source=False, plugs=True)
            cmds.undoInfo(openChunk=True)
            try:
                updated = apply([0, 5, 5, 30])
            finally:
                cmds.undoInfo(closeChunk=True)
            self.assertEqual(updated["rotationTimeCurveUuid"], record["rotationTimeCurveUuid"])
            self.assertEqual(cmds.lockNode(curve, query=True, lockName=True), [False])
            self.assertEqual(cmds.listConnections(curve + ".output", destination=True, source=False, plugs=True), outputs)
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [0, 5, 30])
            cmds.undo()
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [0, 10, 30])
            cmds.redo()
            self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [0, 5, 30])

    def test_long_tracks_send_every_tangent_in_the_payload(self):
        """The -tangentHex flag is intermittently ignored by Maya, losing the VMD easing."""
        _, plugs = self._quaternion_control()
        frames = [
            {"frame_number": i * 3, "interpolation": {"rotation": (.2, .3 + i % 2 / 10, .8, .4)}} for i in range(60)
        ]
        calls = []

        def native(**kwargs):
            calls.append(kwargs)
            return 3

        with patch.object(cmds, "mmdVmdTimeCurveKeys", native, create=True):
            apply_vmd_rotation_time_curve(frames, plugs, "bone")
        (call,) = [kwargs for kwargs in calls if "payload" in kwargs]
        self.assertEqual(set(call), {"payload"})
        self.assertEqual(len(json.loads(call["payload"])["tangent_runs"]), 59)

    def test_split_marked_time_curves_are_rejected_before_editing(self):
        _, plugs = self._quaternion_control()
        frames = [{"frame_number": t, "interpolation": _interpolation_bytes()} for t in (0, 30)]
        record = apply_vmd_rotation_time_curve(frames, plugs, "bone")
        original = cmds.ls(record["rotationTimeCurveUuid"])[0]
        other = cmds.duplicate(original)[0]
        curve = cmds.ls(record["rotationCurveUuids"][1])[0]
        cmds.connectAttr(other + ".output", curve + ".input", force=True)
        with self.assertRaisesRegex(RuntimeError, "split time curves"):
            apply_vmd_rotation_time_curve(frames, plugs, "bone")
        self.assertTrue(cmds.isConnected(other + ".output", curve + ".input"))
        self.assertTrue(cmds.objExists(original))

    def test_batched_tangent_runs_match_individual_edits_and_undo(self):
        """Repeated handles, gaps and duplicate keys keep exact curve authoring."""
        control, plugs = self._quaternion_control()
        points = (.1, .8, .3, 1.)
        rows = [(i, points) for i in range(8)] + [(8, None), (9, points), (9, points), (11, points), (13, points)]
        frames = [
            {"frame_number": frame, "interpolation": {"rotation": handles} if handles else {}}
            for frame, handles in rows
        ]
        reference = cmds.createNode("animCurveTT")
        times = [frame * 1.25 + 2. for frame, _ in rows]
        for time in times:
            cmds.setKeyframe(reference, time=time, value=time)
        cmds.keyTangent(reference, edit=True, weightedTangents=True)
        for index in range(1, len(rows)):
            start, end = times[index - 1:index + 1]
            handles = rows[index][1]
            if end <= start or handles is None:
                continue
            x1, y1, x2, y2 = handles
            dt = end - start
            cmds.keyTangent(reference, edit=True, time=(start, start), lock=False, weightLock=False,
                            outTangentType="fixed", outAngle=math.degrees(math.atan2(y1, x1)),
                            outWeight=math.hypot(dt * x1, dt * y1))
            cmds.keyTangent(reference, edit=True, time=(end, end), lock=False, weightLock=False,
                            inTangentType="fixed", inAngle=math.degrees(math.atan2(1-y2, 1-x2)),
                            inWeight=math.hypot(dt * (1-x2), dt * (1-y2)))
        converted = []

        def convert(frame):
            converted.append(frame)
            return frame * 1.25 + 2.

        cmds.undoInfo(openChunk=True)
        try:
            record = apply_vmd_rotation_time_curve(frames, plugs, "bone", time_converter=convert)
        finally:
            cmds.undoInfo(closeChunk=True)
        self.assertEqual(converted, [frame for frame, _ in rows])
        curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        for flag in ("inTangentType", "outTangentType", "lock", "weightLock"):
            self.assertEqual(cmds.keyTangent(curve, query=True, **{flag: True}),
                             cmds.keyTangent(reference, query=True, **{flag: True}))
        for flag in ("inAngle", "outAngle", "inWeight", "outWeight"):
            for actual, expected in zip(cmds.keyTangent(curve, query=True, **{flag: True}),
                                        cmds.keyTangent(reference, query=True, **{flag: True})):
                self.assertAlmostEqual(actual, expected, places=8)
        sample_times = [i * .25 for i in range(80)]
        expected_values = [cmds.keyframe(reference, query=True, eval=True, time=(t,t))[0] for t in sample_times]
        for t, expected in zip(sample_times, expected_values):
            self.assertAlmostEqual(cmds.keyframe(curve, query=True, eval=True, time=(t,t))[0], expected, places=8)
        cmds.undo()
        self.assertFalse(cmds.objExists(curve))
        cmds.redo()
        for t, expected in zip(sample_times, expected_values):
            self.assertAlmostEqual(cmds.keyframe(curve, query=True, eval=True, time=(t,t))[0], expected, places=8)

    def test_anim_layer_resolution_uses_the_layer_owned_curve(self):
        """Layer resolution must not depend on keyframe name traversal."""
        cmds.namespace(add="Potez_Pautaine")
        control = cmds.createNode(
            "transform",
            name="Potez_Pautaine:Center_vmdAuthoring",
        )
        layer = cmds.animLayer("VMD_Motion_issue_162", override=False, weight=1.0)
        plugs = [f"{control}.rotate{axis}" for axis in "XYZ"]
        expected = []
        for index, plug in enumerate(plugs):
            cmds.animLayer(layer, edit=True, attribute=plug)
            cmds.setKeyframe(
                control,
                attribute=plug.rsplit(".", 1)[-1],
                time=0,
                value=float(index),
                animLayer=layer,
            )
            resolved = cmds.animLayer(layer, query=True, findCurveForPlug=plug) or []
            self.assertEqual(len(resolved), 1)
            expected.append(resolved[0])

        with patch(
            "mmd_tools.converters.vmd_rotation_time_curve.cmds.keyframe",
            return_value=[],
        ):
            curves = _resolve_quaternion_curves(
                plugs,
                animation_layer=layer,
                require_quaternion=False,
            )

        self.assertEqual(curves, expected)

    def _quaternion_control(self):
        control = cmds.createNode("transform", name="vmd_rotation_time_control")
        values = {"X": (179.0, -179.0), "Y": (20.0, -15.0), "Z": (-25.0, 30.0)}
        for axis in "XYZ":
            cmds.setKeyframe(
                control, attribute=f"rotate{axis}", time=0, value=values[axis][0]
            )
            cmds.setKeyframe(
                control, attribute=f"rotate{axis}", time=30, value=values[axis][1]
            )
        plugs = [f"{control}.rotate{axis}" for axis in "XYZ"]
        cmds.rotationInterpolation(*plugs, convert="quaternionSlerp")
        return control, plugs

    def test_sparse_time_curve_drives_quaternion_siblings(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        time_curve = (cmds.ls(record["rotationTimeCurveUuid"], long=True) or [None])[0]

        self.assertEqual(cmds.nodeType(time_curve), "animCurveTT")
        self.assertEqual(cmds.keyframe(time_curve, query=True, timeChange=True), [0.0, 30.0])
        self.assertEqual(record["keyCount"], 2)
        self.assertFalse(cmds.attributeQuery("mmdVmdRotationInterpolationJson", node=time_curve, exists=True))
        for plug in plugs:
            curve = cmds.listConnections(plug, source=True, destination=False)[0]
            self.assertEqual(
                cmds.listConnections(
                    f"{curve}.input", source=True, destination=False, plugs=True
                ),
                [f"{time_curve}.output"],
            )
            self.assertEqual(cmds.rotationInterpolation(curve, query=True), "quaternionSlerp")

        cmds.currentTime(3, edit=True)
        x1, y1, x2, y2 = (value / 127.0 for value in (13, 102, 38, 127))
        low, high = 0.0, 1.0
        for _ in range(50):
            u = (low + high) * 0.5
            inv = 1.0 - u
            x = (3 * inv * inv * u * x1) + (3 * inv * u * u * x2) + (u**3)
            if x < 0.1:
                low = u
            else:
                high = u
        u = (low + high) * 0.5
        inv = 1.0 - u
        expected = 30.0 * (
            (3 * inv * inv * u * y1) + (3 * inv * u * u * y2) + (u**3)
        )
        self.assertTrue(
            math.isclose(cmds.getAttr(f"{time_curve}.output"), expected, abs_tol=1.0e-5)
        )
        cmds.delete(control, time_curve)

    def test_registered_semantic_frames_do_not_store_source_payload(self):
        control, plugs = self._quaternion_control()
        semantic = {
            "translate_x": (0.0, 0.0, 1.0, 1.0),
            "translate_y": (0.0, 0.0, 1.0, 1.0),
            "translate_z": (0.0, 0.0, 1.0, 1.0),
            "rotation": tuple(value / 127.0 for value in (10, 80, 50, 120)),
        }
        frames = [
            RegisteredSparseBoneFrame(
                "下半身", 1, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0),
                semantic,
            )
            for frame in (0, 30)
        ]

        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")

        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        cmds.delete(control, time_curve)

    def test_time_curve_uses_maya_times_but_exports_vmd_frames(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(
            frames,
            plugs,
            "下半身",
            time_converter=lambda frame: frame * 2.0,
        )
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]

        self.assertEqual(
            cmds.keyframe(time_curve, query=True, timeChange=True),
            [0.0, 60.0],
        )
        cmds.delete(control, time_curve)

    def test_new_time_curve_is_deleted_when_authoring_fails(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        before = set(cmds.ls(type="animCurveTT") or [])

        with patch(
            "mmd_tools.converters.vmd_rotation_time_curve._set_marker",
            side_effect=RuntimeError("injected marker failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "injected marker failure"):
                apply_vmd_rotation_time_curve(frames, plugs, "下半身")

        self.assertEqual(set(cmds.ls(type="animCurveTT") or []), before)
        cmds.delete(control)

    def test_scalar_time_curve_drives_fixed_axis_twist(self):
        control = cmds.createNode("transform", name="vmd_fixed_twist_control")
        for time, value in ((0, 15.0), (30, 85.0)):
            cmds.setKeyframe(control, attribute="rotateZ", time=time, value=value)
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]

        record = apply_vmd_scalar_rotation_time_curve(
            frames, f"{control}.rotateZ", "右腕捩"
        )
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        rotate_curve = cmds.ls(record["rotationCurveUuids"][0], long=True)[0]

        self.assertEqual(len(record["rotationCurveUuids"]), 1)
        self.assertEqual(
            cmds.listConnections(
                f"{rotate_curve}.input", source=True, destination=False, plugs=True
            ),
            [f"{time_curve}.output"],
        )
        cmds.delete(control)

    def test_snapshot_restores_existing_curve_and_deletes_failed_new_curve(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        snapshot = capture_vmd_rotation_time_curve_snapshot(
            {"rotationTimeCurves": [record]}
        )
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        original_destinations = sorted(
            cmds.listConnections(
                f"{time_curve}.output",
                source=False,
                destination=True,
                plugs=True,
            )
            or []
        )
        cmds.setKeyframe(time_curve, time=15, value=2.0)
        stage_vmd_rotation_time_curve_disable(snapshot)
        restore_vmd_rotation_time_curve_snapshot(snapshot)
        self.assertEqual(cmds.keyframe(time_curve, query=True, timeChange=True), [0.0, 30.0])
        self.assertEqual(
            sorted(
                cmds.listConnections(
                    f"{time_curve}.output",
                    source=False,
                    destination=True,
                    plugs=True,
                )
                or []
            ),
            original_destinations,
        )

        second, second_plugs = self._quaternion_control()
        failed = apply_vmd_rotation_time_curve(frames, second_plugs, "上半身")
        failed_curve = cmds.ls(failed["rotationTimeCurveUuid"], long=True)[0]
        other, other_plugs = self._quaternion_control()
        unrelated = apply_vmd_rotation_time_curve(frames, other_plugs, "頭")
        unrelated_curve = cmds.ls(unrelated["rotationTimeCurveUuid"], long=True)[0]
        restore_vmd_rotation_time_curve_snapshot(snapshot, [failed])
        self.assertFalse(cmds.objExists(failed_curve))
        self.assertTrue(cmds.objExists(unrelated_curve))
        cmds.delete(control, second, other, time_curve, unrelated_curve)

    def test_metadata_records_uuid_owned_curves(self):
        existing = {
            "boneName": "上半身",
            "controlUuid": "existing-control-uuid",
            "rotationTimeCurveUuid": "existing-curve-uuid",
        }
        metadata = {
            "state": "EDIT",
            "owner": "CONTROL_OWNED",
            "rotationTimeCurves": [existing],
        }
        records = [
            {
                "boneName": "下半身",
                "controlUuid": "control-uuid",
                "rotationTimeCurveUuid": "curve-uuid",
            }
        ]
        with patch(
            "mmd_tools.core.mmd_control_rig_builder.read_mmd_control_rig_metadata",
            return_value=metadata,
        ), patch(
            "mmd_tools.core.mmd_control_rig_builder._write_metadata"
        ) as write_metadata:
            record_vmd_rotation_time_curve_metadata("|model", records)

        written = write_metadata.call_args.args[2]
        self.assertEqual(written["rotationInterpolationMode"], "vmd_time_curve_experimental")
        self.assertEqual(
            written["rotationTimeCurves"],
            [existing, records[0]],
        )

        with patch(
            "mmd_tools.core.mmd_control_rig_builder.read_mmd_control_rig_metadata",
            return_value=metadata,
        ), patch(
            "mmd_tools.core.mmd_control_rig_builder._write_metadata"
        ) as replace_metadata:
            record_vmd_rotation_time_curve_metadata(
                "|model", records, replace_existing=True
            )

        self.assertEqual(
            replace_metadata.call_args.args[2]["rotationTimeCurves"], records
        )

    def test_export_rejects_rewired_owned_sibling(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        curve = cmds.ls(record["rotationCurveUuids"][0], long=True)[0]
        cmds.disconnectAttr(f"{time_curve}.output", f"{curve}.input")
        cmds.connectAttr("time1.outTime", f"{curve}.input")

        with self.assertRaisesRegex(RuntimeError, "not driven"):
            resolve_vmd_rotation_time_curve_record(record)
        cmds.delete(control, time_curve)

    def test_sparse_bake_preserves_time_warped_pose(self):
        control, plugs = self._quaternion_control()
        joint = cmds.createNode("transform", name="vmd_rotation_time_joint")
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        sources = {}
        rows = []
        for axis, plug in zip("XYZ", plugs):
            control_source = cmds.listConnections(
                plug, source=True, destination=False, plugs=True
            )[0]
            target = f"{joint}.rotate{axis}"
            mmd_curve = cmds.createNode("animCurveTA")
            cmds.setKeyframe(mmd_curve, time=0, value=0.0)
            cmds.setKeyframe(mmd_curve, time=30, value=0.0)
            cmds.connectAttr(plug, target)
            sources[plug] = control_source
            rows.append(
                {
                    "control": plug,
                    "target": target,
                    "source": f"{mmd_curve}.output",
                    "controlSource": control_source,
                    "routeClass": mmd_control_rig_motion.ROUTE_SAME_BASIS,
                }
            )
        cmds.currentTime(3, edit=True)
        before = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        mmd_control_rig_motion._commit_control_rotation_group(cmds, rows, sources)
        after = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        self.assertLess(max(abs(a - b) for a, b in zip(before, after)), 1.0e-7)
        cmds.delete(control, joint)

    def test_sparse_bake_supports_partial_existing_destination_curves(self):
        control, plugs = self._quaternion_control()
        joint = cmds.createNode("transform", name="vmd_rotation_partial_joint")
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        sources = {}
        rows = []
        for index, (axis, plug) in enumerate(zip("XYZ", plugs)):
            control_source = cmds.listConnections(
                plug, source=True, destination=False, plugs=True
            )[0]
            target = f"{joint}.rotate{axis}"
            mmd_source = None
            if index < 2:
                mmd_curve = cmds.createNode("animCurveTA")
                cmds.setKeyframe(mmd_curve, time=0, value=0.0)
                cmds.setKeyframe(mmd_curve, time=30, value=0.0)
                mmd_source = f"{mmd_curve}.output"
            cmds.connectAttr(plug, target)
            sources[plug] = control_source
            rows.append(
                {
                    "control": plug,
                    "target": target,
                    "source": mmd_source,
                    "controlSource": control_source,
                    "routeClass": mmd_control_rig_motion.ROUTE_SAME_BASIS,
                }
            )

        mmd_control_rig_motion._commit_control_rotation_group(cmds, rows, sources)

        for axis in "XYZ":
            curve = cmds.listConnections(
                f"{joint}.rotate{axis}", source=True, destination=False
            )[0]
            self.assertEqual(
                cmds.listConnections(
                    f"{curve}.input", source=True, destination=False, plugs=True
                ),
                [f"{time_curve}.output"],
            )
        cmds.delete(control, joint, time_curve)

    def test_collector_generates_interpolation_from_current_curves(self):
        joint = cmds.joint(name="vmd_rotation_time_export_joint")
        cmds.addAttr(joint, longName="mmd_bone_name", dataType="string")
        cmds.setAttr(f"{joint}.mmd_bone_name", "下半身", type="string")
        for axis in "XYZ":
            cmds.setKeyframe(joint, attribute=f"rotate{axis}", time=0, value=0.0)
            cmds.setKeyframe(joint, attribute=f"rotate{axis}", time=30, value=10.0)
        frames = VmdSceneCollector().collect_bone_frames(
            [joint],
            time_converter=lambda value: value,
        )
        arriving = next(frame for frame in frames if frame["frame_number"] == 30)
        self.assertEqual(len(arriving["interpolation"]), 64)
        self.assertNotEqual(arriving["interpolation"], _interpolation_bytes())
        cmds.delete(joint)

    def test_removal_restores_default_time_input(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        driven_curves = [
            cmds.listConnections(plug, source=True, destination=False)[0]
            for plug in plugs
        ]

        detach_and_delete_vmd_rotation_time_curve(cmds, time_curve)

        self.assertFalse(cmds.objExists(time_curve))
        for curve in driven_curves:
            self.assertEqual(
                cmds.listConnections(
                    f"{curve}.input", source=True, destination=False, plugs=True
                ),
                ["time1.outTime"],
            )
        cmds.delete(control)

    def test_root_scoped_removal_deletes_only_matching_time_curve(self):
        control, plugs = self._quaternion_control()
        other, other_plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        other_record = apply_vmd_rotation_time_curve(frames, other_plugs, "上半身")
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]
        other_curve = cmds.ls(other_record["rotationTimeCurveUuid"], long=True)[0]

        deleted = delete_vmd_rotation_time_curves_for_controls([control])

        self.assertEqual(deleted, [time_curve.lstrip("|")])
        self.assertFalse(cmds.objExists(time_curve))
        self.assertTrue(cmds.objExists(other_curve))
        for plug in plugs:
            curve = cmds.listConnections(plug, source=True, destination=False)[0]
            self.assertEqual(
                cmds.listConnections(
                    f"{curve}.input", source=True, destination=False, plugs=True
                ),
                ["time1.outTime"],
            )
        cmds.delete(control, other, other_curve)

    def test_normal_mode_reimport_stages_and_commits_time_curve_removal(self):
        control, plugs = self._quaternion_control()
        frames = [
            {"frame_number": 0, "interpolation": _interpolation_bytes()},
            {"frame_number": 30, "interpolation": _interpolation_bytes()},
        ]
        record = apply_vmd_rotation_time_curve(frames, plugs, "下半身")
        snapshot = capture_vmd_rotation_time_curve_snapshot(
            {"rotationTimeCurves": [record]}
        )
        time_curve = cmds.ls(record["rotationTimeCurveUuid"], long=True)[0]

        staged = stage_vmd_rotation_time_curve_disable(snapshot)

        self.assertEqual(staged, [time_curve])
        for plug in plugs:
            curve = cmds.listConnections(plug, source=True, destination=False)[0]
            self.assertEqual(
                cmds.listConnections(
                    f"{curve}.input", source=True, destination=False, plugs=True
                ),
                ["time1.outTime"],
            )
        metadata = {
            "state": "EDIT",
            "rotationInterpolationMode": "vmd_time_curve_experimental",
            "rotationTimeCurves": [record],
        }
        with patch(
            "mmd_tools.core.mmd_control_rig_builder.read_mmd_control_rig_metadata",
            return_value=metadata,
        ), patch(
            "mmd_tools.core.mmd_control_rig_builder._write_metadata"
        ) as write_metadata:
            commit_vmd_rotation_time_curve_disable("|model", staged)

        written = write_metadata.call_args.args[2]
        self.assertNotIn("rotationInterpolationMode", written)
        self.assertNotIn("rotationTimeCurves", written)
        self.assertFalse(cmds.objExists(time_curve))
        cmds.delete(control)

    def test_curve_input_snapshot_restores_failed_rewire(self):
        control, plugs = self._quaternion_control()
        curve = cmds.listConnections(plugs[0], source=True, destination=False)[0]
        cmds.connectAttr("time1.outTime", f"{curve}.input", force=True)
        states = mmd_control_rig_motion._capture_curve_input_states(
            cmds, [f"{curve}.output"]
        )
        alternate_time = cmds.createNode("animCurveTT")
        cmds.connectAttr(f"{alternate_time}.output", f"{curve}.input", force=True)

        mmd_control_rig_motion._restore_curve_input_states(cmds, states)

        self.assertEqual(
            cmds.listConnections(
                f"{curve}.input", source=True, destination=False, plugs=True
            ),
            ["time1.outTime"],
        )
        cmds.delete(control, alternate_time)

"""Native TT insertion preserves time units, validation and Maya undo order."""

from array import array
import json
import math
import os
from pathlib import Path

from maya import cmds

from mmd_tools.converters.vmd_reduced_pose_adapter import _fit_scalar
from tests.common.maya_test_base import MayaTestBase


class TestVmdTimeCurveKeys(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(__file__).resolve().parents[2]
        version = str(cmds.about(version=True)).split()[0]
        config = os.environ.get("MMD_TOOLS_CPP_CONFIG", "Release")
        suffix = ".mll" if os.name == "nt" else ".bundle"
        cls.load_plugin(str(root / "plug-ins" / version / config / ("mmd_tools_cpp" + suffix)))
        if not callable(getattr(cmds, "mmdVmdTimeCurveKeys", None)):
            raise RuntimeError("Build the C++ plugin with mmdVmdTimeCurveKeys before testing")

    def test_scalar_fit_preserves_seed_priority_and_first_worst_sample(self):
        command = getattr(cmds, "mmdVmdScalarFit", None)
        if not command:
            self.skipTest("Requires mmdVmdScalarFit")
        times = [i * 1.25 - 5.5 for i in range(140)]
        for values in ([math.sin(i * 0.13) for i in range(140)], [0.0, 1.0, 0.0, -1.0] * 35):
            seeds = [21, 39, 57]
            keys, error, reason = _fit_scalar(times, values, seeds, 1e-4, max_iterations=280)
            self.assertIsNone(reason)
            actual = command(len(times), 1e-4, 280, *times, *values, *seeds)
            self.assertEqual(actual, [error] + [times.index(k.maya_time) for k in keys])
        with self.assertRaises(RuntimeError):
            command(2, 0.01, 4, 0., 1., 0., 1., 2)

    def test_native_matches_commands_and_restores_replaced_curve(self):
        old_unit = cmds.currentUnit(query=True, time=True)
        try:
            for unit in ("film", "ntsc", "ntscf"):
                with self.subTest(unit=unit):
                    cmds.currentUnit(time=unit)
                    curve = cmds.createNode("animCurveTT")
                    reference = cmds.createNode("animCurveTT")
                    times = [-2.5, 0., 1.25, 1.25, 9., 50.]
                    for time in times:
                        cmds.setKeyframe(reference, time=time, value=time)
                    cmds.setKeyframe(curve, time=7, value=13)
                    cmds.undoInfo(openChunk=True)
                    try:
                        cmds.mmdVmdTimeCurveKeys(payload=json.dumps({"curve": curve, "times": times}))
                    finally:
                        cmds.undoInfo(closeChunk=True)
                    expected = cmds.keyframe(reference, query=True, valueChange=True)
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), expected)
                    self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), sorted(set(times)))
                    for time in (-1., .5, 4., 21.):
                        self.assertAlmostEqual(cmds.keyframe(curve, query=True, eval=True, time=(time, time))[0],
                                               cmds.keyframe(reference, query=True, eval=True, time=(time, time))[0])
                    cmds.undo()
                    self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [7.])
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), [13.])
                    cmds.redo()
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), expected)
        finally:
            cmds.currentUnit(time=old_unit)

    def test_invalid_request_does_not_edit_curve(self):
        curve = cmds.createNode("animCurveTT")
        for times in ([2., 1.], [0., float("inf")], [0., "bad"]):
            with self.assertRaises(RuntimeError):
                cmds.mmdVmdTimeCurveKeys(payload=json.dumps({"curve": curve, "times": times}))
            self.assertEqual(cmds.keyframe(curve, query=True, keyframeCount=True), 0)
        curve = cmds.createNode("animCurveTU")
        cmds.setKeyframe(curve, time=1, value=5)
        with self.assertRaises(RuntimeError):
            cmds.mmdVmdTimeCurveKeys(payload=json.dumps({"curve": curve, "times": [1, 2]}))
        self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), [5.])

    def test_packed_tangents_match_json_and_reject_invalid_data_before_editing(self):
        command = cmds.mmdVmdTimeCurveKeys
        if command(version=True) < 3:
            self.skipTest("Requires packed VMD time curve tangents")
        times = [i * 1.25 for i in range(41)]
        runs = [(a, a, b, b, 0.2, 0.3, 0.5, 0.6) for a, b in zip(times, times[1:])]
        reference = cmds.createNode("animCurveTT")
        command(payload=json.dumps(dict(curve=reference, times=times, tangent_runs=runs)))
        curve = cmds.createNode("animCurveTT")
        payload = json.dumps(dict(curve=curve, times=times))
        values = array("d", (v for run in runs for v in run))
        packed = memoryview(values).hex()
        values[-1] = math.nan
        cmds.setKeyframe(curve, time=7, value=13)
        for invalid in (packed[:-2], packed[:-1] + "g", memoryview(values).hex()):
            with self.assertRaises(RuntimeError):
                command(payload=payload, tangentHex=invalid)
            self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), [13.0])

        command(payload=payload, tangentHex=packed)
        for flag in ("inAngle", "outAngle", "inWeight", "outWeight"):
            self.assertEqual(cmds.keyTangent(curve, query=True, **{flag: True}),
                             cmds.keyTangent(reference, query=True, **{flag: True}))
        cmds.undo()
        self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), [13.0])
        cmds.redo()
        self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), times)

    def test_native_tangents_match_commands_with_units_and_undo(self):
        from mmd_tools.converters.vmd_rotation_time_curve import _set_segment_tangents
        old_unit = cmds.currentUnit(query=True, time=True)
        try:
            for unit in ("film", "ntsc", "ntscf"):
                with self.subTest(unit=unit):
                    cmds.currentUnit(time=unit)
                    times = [0., 1.25, 2.5, 9., 9.]
                    runs = [[0., 1.25, 1.25, 2.5, .1, .8, .3, .15],
                            [2.5, 2.5, 9., 9., 3., .5, .01, 2.]]
                    reference = cmds.createNode("animCurveTT")
                    curve = cmds.createNode("animCurveTT")
                    for time in times:
                        cmds.setKeyframe(reference, time=time, value=time)
                    cmds.keyTangent(reference, edit=True, weightedTangents=True)
                    for a, b, c, d, *handles in runs:
                        _set_segment_tangents(reference, (a,b), (c,d), *handles)
                    cmds.setKeyframe(curve, time=7., value=13.)
                    cmds.mmdVmdTimeCurveKeys(payload=json.dumps({"curve":curve, "times":times, "tangent_runs":runs}))
                    def verify():
                        for time in (.125, .6, 1.5, 2.4, 3., 5., 8.5):
                            self.assertAlmostEqual(cmds.keyframe(curve, query=True, eval=True, time=(time,time))[0],
                                                   cmds.keyframe(reference, query=True, eval=True, time=(time,time))[0], places=6)
                        for flag in ("inAngle", "outAngle", "inWeight", "outWeight"):
                            actual = cmds.keyTangent(curve, query=True, **{flag:True})
                            expected = cmds.keyTangent(reference, query=True, **{flag:True})
                            for a,b in zip(actual,expected):
                                self.assertAlmostEqual(a,b,places=5)
                    verify()
                    cmds.undo()
                    self.assertEqual(cmds.keyframe(curve, query=True, timeChange=True), [7.])
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), [13.])
                    cmds.redo()
                    verify()
                    before = cmds.keyframe(curve, query=True, valueChange=True)
                    with self.assertRaises(RuntimeError):
                        cmds.mmdVmdTimeCurveKeys(payload=json.dumps({"curve":curve, "times":times,
                            "tangent_runs":[[0,0,100,100,1,1,1,1]]}))
                    self.assertEqual(cmds.keyframe(curve, query=True, valueChange=True), before)
        finally:
            cmds.currentUnit(time=old_unit)

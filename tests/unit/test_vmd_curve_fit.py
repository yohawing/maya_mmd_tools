"""Quantized interpolation must preserve sampled motion or fail explicitly."""

import math
import unittest

from mmd_tools.converters.vmd_curve_fit import (
    fit_scene_track, fit_step_track, validation_times, bezier_value, _slerp, _angle, _fit_progress, ROTATION_TOLERANCE,
)


class TestVmdCurveFit(unittest.TestCase):
    def test_ik_samples_merge_off_grid_events_once_in_time_order(self):
        seen = []

        def sample(t):
            seen.append(t)
            return [("leg", t >= 1)]

        rows = fit_step_track([1.1, 0.125, 0.123, 0.123, 0.5], sample)
        self.assertEqual(seen, sorted([i / 16.0 for i in range(33)] + [0.123, 1.1]))
        self.assertEqual([row["frame_number"] for row in rows], [0, 1])

    def test_validation_times_keep_fractional_keys_without_mutating_source(self):
        times = {0.0, 0.123, 0.5}
        # VMD time runs twice as fast and starts between integer frames.
        grid = [(i / 16.0 - 0.25) / 2 for i in range(33)]
        self.assertEqual(validation_times(times, lambda t: 2 * t + 0.25), sorted(grid + [0.123]))
        self.assertEqual(times, {0.0, 0.123, 0.5})

    def test_keys_before_frame_zero_are_explained(self):
        with self.assertRaisesRegex(ValueError, "before 0, but this motion starts at frame -5"):
            fit_scene_track("頭", [-5, 0], lambda t: ((0.,) * 3, (0., 0., 0., 1.)))

    def test_invalid_quaternions_are_rejected_before_interpolation(self):
        for q in ((), (1., 2., 3.), (0.,) * 4, (1.,) * 5, (math.inf, 0., 0., 1.)):
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, "invalid quaternion"):
                _slerp(q, (0., 0., 0., 1.), 0.5)

    def test_shortest_arc_with_negated_and_nearly_identical_endpoints(self):
        for angle in (.001, .8):
            with self.subTest(angle=angle):
                def sample(t):
                    sign = -1. if t == 4 else 1.
                    q = (0., sign * math.sin(angle*t/4), 0., sign * math.cos(angle*t/4))
                    return (0., 0., 0.), q

                frames = fit_scene_track("bone", [0, 4], sample)
                self.assertEqual([f["frame_number"] for f in frames], [0, 4])
                block = bytes([20] * 8 + [107] * 8)
                expected = b"".join(block[i:] + bytes(i) for i in range(4))
                self.assertEqual(frames[0]["interpolation"], expected)
                self.assertEqual(frames[1]["interpolation"], frames[0]["interpolation"])
                self.assertLess(frames[1]["rotation"][3], 0.)

    def test_nonlinear_position_and_rotation_are_fit_after_quantization(self):
        control = (13, 102, 38, 127)
        q1 = (0., math.sin(.4), 0., math.cos(.4))
        def sample(t):
            progress = bezier_value(control, t/30.)
            return (3*progress, 0., -progress), _slerp((0., 0., 0., 1.), q1, progress)
        frames = fit_scene_track("bone", [0, 30], sample)
        self.assertLess(len(frames), 31)
        for left, right in zip(frames, frames[1:]):
            raw = right["interpolation"]
            controls = [tuple(raw[axis+4*i] for i in range(4)) for axis in range(4)]
            for i in range(1, 100):
                x = i/100.
                t = left["frame_number"] + x*(right["frame_number"]-left["frame_number"])
                p, q = sample(t)
                actual = [left["position"][j]+(right["position"][j]-left["position"][j])*bezier_value(controls[j],x) for j in range(3)]
                self.assertLessEqual(math.dist(p, actual), .001)
                self.assertLessEqual(_angle(q, _slerp(left["rotation"],right["rotation"],bezier_value(controls[3],x))), ROTATION_TOLERANCE)

    def test_bone_fit_samples_ignore_neighboring_events_at_large_frame_numbers(self):
        start = 2**32 - 10
        end = start + 9

        def sample(t):
            progress = bezier_value((64, 0, 64, 127), (t - start) / 9)
            return (0., 3. * progress, -progress), (0., 0., 0., 1.)

        expected = fit_scene_track("bone", [start, end], sample)
        self.assertEqual(len(expected), 2)
        events = [start + 9 * i / 16 + shift for i in range(1, 16) for shift in (-0.001, 0.001)]
        actual = fit_scene_track("bone", [start, *events, end], sample, authored_times=[start, end])
        self.assertEqual(actual, expected)

    def test_morph_adds_integer_keys_to_preserve_edited_tangents(self):
        frames = fit_scene_track("morph", [0, 30], lambda t:(t/30.)**2, morph=True)
        self.assertGreater(len(frames), 2)
        self.assertEqual(frames[-1]["weight"], 1.)
        for left, right in zip(frames, frames[1:]):
            t = (left["frame_number"]+right["frame_number"])/2
            self.assertLessEqual(abs((t/30.)**2-(left["weight"]+right["weight"])/2), .001)

    def test_unrepresentable_adjacent_frame_motion_fails(self):
        with self.assertRaisesRegex(ValueError, "morph.*frames 0..1"):
            fit_scene_track("morph", [0, 1], lambda t:t*t, morph=True)
        def excursion(t):
            return (0., 0., 0.), (math.sin(math.pi*t)*.2, 0., 0., 1.)
        with self.assertRaisesRegex(ValueError, "bone.*frames 0..1"):
            fit_scene_track("bone", [0, 1], excursion)

    def test_unrepresentable_motion_is_reported_and_exact_on_whole_frames(self):
        excess = []
        frames = fit_scene_track("morph", [0, 2], lambda t: t * t, morph=True,
                                 on_excess=lambda *row: excess.append(row))
        self.assertEqual([(f["frame_number"], f["weight"]) for f in frames], [(0, 0.0), (1, 1.0), (2, 4.0)])
        self.assertEqual([frame for frame, _ in excess], [0, 1])
        self.assertAlmostEqual(excess[0][1], 250.0)

        excess.clear()
        def excursion(t):
            return (0., 0., 0.), (math.sin(math.pi*t)*.2, 0., 0., 1.)
        frames = fit_scene_track("bone", [0, 1], excursion, on_excess=lambda *row: excess.append(row))
        self.assertEqual([f["frame_number"] for f in frames], [0, 1])
        self.assertEqual(len(excess), 1)
        self.assertGreater(excess[0][1], 1)

    def test_nonfinite_motion_still_fails_when_excess_is_reported(self):
        with self.assertRaisesRegex(ValueError, "non-finite"):
            fit_scene_track("morph", [0, 1], lambda t: float("nan"), morph=True, on_excess=self.fail)

    def test_track_keyed_on_every_frame_is_linear_without_fitting(self):
        def sample(t):
            self.assertEqual(t, int(t))
            return (t * t, 0., 0.), (0., 0., 0., 1.)
        frames = fit_scene_track("hair", range(5), sample, authored_times=range(5))
        self.assertEqual([f["position"][0] for f in frames], [0, 1, 4, 9, 16])
        self.assertEqual({f["interpolation"][:16] for f in frames}, {bytes([20] * 8 + [107] * 8)})

    def test_unkeyed_track_stays_sparse_when_smooth_and_becomes_linear_when_dense(self):
        def smooth(t):
            return (bezier_value((64, 0, 64, 127), t / 30.), 0., 0.), (0., 0., 0., 1.)
        def jagged(t):
            return (float(int(t) % 2), 0., 0.), (0., 0., 0., 1.)
        frames = fit_scene_track("arm", range(31), smooth, authored_times=())
        self.assertEqual([f["frame_number"] for f in frames], [0, 30])
        frames = fit_scene_track("hair", range(31), jagged, authored_times=(), on_excess=self.fail)
        self.assertEqual([f["position"][0] for f in frames], [t % 2 for t in range(31)])

    def test_invalid_events_are_rejected_before_sampling(self):
        for t in (math.nan, math.inf, -0.1, 4294967296):
            with self.subTest(t=t):
                with self.assertRaisesRegex(ValueError, "frame range"):
                    fit_step_track([0, t, 1], self.fail)
                with self.assertRaisesRegex(ValueError, "frame range"):
                    fit_scene_track("m", [0, 1], self.fail, morph=True, authored_times=[t])

    def test_interval_grid_includes_authored_and_source_events_once(self):
        for morph in (True, False):
            seen = []

            def sample(t):
                seen.append(t)
                return t if morph else ((t, 0., 0.), (0., 0., 0., 1.))

            fit_scene_track("track", [0, 0.125, 0.123, 2], sample, morph=morph,
                            authored_times=[0, 0.123, 1.789, 2])
            first = sorted([i / 16 for i in range(1, 16)] + [0.123])
            second = sorted([i / 16 for i in range(17, 32)] + [1.789])
            self.assertEqual(seen, [0, 1, *first, 2, *second])

    def test_fractional_source_keys_are_witnesses_not_rounded_away(self):
        with self.assertRaisesRegex(ValueError, "tolerance exceeded"):
            fit_scene_track("morph", [0, .123, 1], lambda t:1. if t == .123 else 0., morph=True)

    def test_nonfinite_and_negative_input_fail(self):
        with self.assertRaisesRegex(ValueError, "non-finite"):
            fit_scene_track("morph", [0, 1], lambda t:float("nan"), morph=True)
        with self.assertRaisesRegex(ValueError, "frame range"):
            fit_scene_track("morph", [-1, 1], lambda t:t, morph=True)

    def test_morph_checks_later_nonfinite_samples_after_large_error(self):
        def sample(t):
            if t == 0.75:
                return math.inf
            return 1.0 if t == 0.25 else 0.0

        with self.assertRaisesRegex(ValueError, "non-finite value: blink, frame 0.75"):
            fit_scene_track("blink", [0, 1], sample, morph=True)

    def test_float32_endpoint_precision_is_checked_even_for_one_key(self):
        with self.assertRaisesRegex(ValueError, "key precision"):
            fit_scene_track("bone", [0], lambda t:((100000.004, 0., 0.), (0.,0.,0.,1.)))

    def test_subdivision_reuses_parent_samples(self):
        seen = set()

        def sample(t):
            self.assertNotIn((type(t), t), seen)
            seen.add((type(t), t))
            return (abs(t - 2), -abs(t - 2) * 0.5, 0.), (0., 0., 0., 2.)

        frames = fit_scene_track("bone", [0, 4], sample)
        self.assertEqual([frame["frame_number"] for frame in frames], [0, 2, 4])
        self.assertEqual(math.copysign(1, frames[1]["position"][1]), 1)
        self.assertEqual(len(seen), 66)

    def test_dense_witnesses_do_not_force_requantized_output_keys(self):
        def sample(t):
            value = bezier_value((64, 0, 64, 127), t / 5.)
            return (0., 6. * value, 4. * value), (0., 0., 0., 1.)
        frames = fit_scene_track("bone", list(range(6)), sample, authored_times=[0, 5])
        self.assertEqual([frame["frame_number"] for frame in frames], [0, 5])

    def test_exhaustive_ties_prefer_the_smallest_control_tuple(self):
        # At this scale every candidate has the same rounded residual as LINEAR.
        controls = _fit_progress([1e20] * 15, exhaustive=True)
        self.assertEqual(controls[0], 0)

    def test_representable_adjacent_curve_survives_local_search_minimum(self):
        def sample(t):
            return (10 * bezier_value((34, 16, 106, 65), t), 0., 0.), (0., 0., 0., 1.)
        frames = fit_scene_track("representable", [0, 1], sample)
        self.assertEqual([frame["frame_number"] for frame in frames], [0, 1])
        self.assertEqual(frames[1]["interpolation"][:16:4], bytes((34, 16, 106, 65)))

"""Fit scene samples to quantized VMD curves, reporting unrepresentable motion.

The acceptance oracle uses a 1/16 VMD-frame grid plus source key times.
This is a numerical check, not a continuous mathematical bound.
"""

import math
import struct
from bisect import bisect_left, bisect_right
from functools import lru_cache
from heapq import merge
from itertools import chain

POSITION_TOLERANCE = 0.001
ROTATION_TOLERANCE = math.radians(0.1)
MORPH_TOLERANCE = 0.001
LINEAR = (20, 20, 107, 107)
_FIT_XS = tuple(i / 16. for i in range(1, 16))


class _DenseMotion(Exception):
    """An unkeyed track needs keys so dense that fitting it gains nothing."""


def validation_times(times, time_converter):
    """Plan an ascending 1/16 VMD-frame grid for the native Timeline sampler."""
    if not times:
        return []
    offset = float(time_converter(0.))
    rate = float(time_converter(1.)) - offset
    start = math.floor(float(time_converter(min(times))))
    end = math.ceil(float(time_converter(max(times))))
    witnesses = set(times)
    witnesses.update((i/16. - offset)/rate for i in range(start*16, end*16+1))
    return sorted(witnesses)


def _validated_times(times, error):
    """Reject invalid event times before planning the grid or bisecting it."""
    values = [float(t) for t in times]
    if not all(0 <= t <= 4294967295 for t in values):
        if values and min(values) < 0:
            error = (
                f"VMD cannot store frames before 0, but this motion starts at frame {min(values):g}."
                " Move its keys to frame 0 or later, or set a frame range that starts at 0 or later."
            )
        raise ValueError(error)
    return values


def _off_grid_events(times):
    """Keep only source events that the 1/16-frame grid will not visit."""
    return sorted({t for t in times if not (t * 16).is_integer()})


def _witness_times(ticks, events):
    """Merge ascending grid ticks and sorted, unique off-grid VMD times."""
    grid = (i / 16.0 for i in ticks)
    return merge(grid, events) if events else grid


def fit_step_track(key_times, sample):
    """Validate an IK step track on the integer VMD grid and at source events."""
    times = _validated_times(key_times, "VMD IK frame range is invalid")
    if not times:
        return []
    start, end = math.floor(min(times)), math.ceil(max(times))
    witnesses = _witness_times(range(start * 16, end * 16 + 1), _off_grid_events(times))
    current = None
    result = []
    for t in witnesses:
        states = tuple(sample(t))
        if t == math.floor(t):
            if current != states:
                result.append({"frame_number": int(t), "visible": True, "ik_states": list(states)})
            current = states
        elif states != current:
            changed = [name for (name, a), (_, b) in zip(states, current or states) if a != b]
            raise ValueError(f"VMD IK step cannot be represented: {', '.join(changed)}, frame {t:g}")
    return result


def _float32(value):
    result = struct.unpack("<f", struct.pack("<f", float(value)))[0]
    if not math.isfinite(result):
        raise ValueError("VMD export encountered a non-finite value")
    return result


def _dot(a, b):
    # Keep sum's rounding behavior at the interpolation and tolerance thresholds.
    return sum((a[0] * b[0], a[1] * b[1], a[2] * b[2], a[3] * b[3]))


def _normalize(q):
    length = math.sqrt(_dot(q, q)) if len(q) == 4 else 0.0
    if not math.isfinite(length) or length < 1e-12:
        raise ValueError("VMD export encountered an invalid quaternion")
    return q[0] / length, q[1] / length, q[2] / length, q[3] / length


def _angle(a, b):
    return _unit_angle(_normalize(a), _normalize(b))


def _unit_angle(a, b):
    return 2 * math.acos(min(1., abs(_dot(a, b))))


def _prepare_slerp(a, b):
    """Normalize endpoints and choose the shortest arc once per interval."""
    a, b = _normalize(a), _normalize(b)
    dot = _dot(a, b)
    if dot < 0:
        b, dot = tuple(-x for x in b), -dot
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    if dot > .9995:
        dx, dy, dz, dw = bx - ax, by - ay, bz - az, bw - aw
        return lambda t: _normalize((ax + dx * t, ay + dy * t, az + dz * t, aw + dw * t))
    angle = math.acos(min(1., dot))
    denominator = math.sin(angle)

    def interpolate(t):
        left, right = math.sin((1 - t) * angle), math.sin(t * angle)
        return (
            (left * ax + right * bx) / denominator,
            (left * ay + right * by) / denominator,
            (left * az + right * bz) / denominator,
            (left * aw + right * bw) / denominator,
        )

    return interpolate


def _slerp(a, b, t):
    return _prepare_slerp(a, b)(t)


def _parameter(x, x1, x2):
    low, high = 0., 1.
    for _ in range(28):
        t = (low + high) * .5
        value = 3 * (1-t)**2 * t * x1 + 3 * (1-t) * t*t * x2 + t**3
        if value < x:
            low = t
        else:
            high = t
    return (low + high) * .5


def bezier_value(controls, x):
    """Evaluate the stored seven-bit controls, including the X inversion."""
    x1, y1, x2, y2 = controls
    if x1 == y1 and x2 == y2:
        return x
    t = _parameter(x, x1 / 127., x2 / 127.)
    return 3*(1-t)**2*t*(y1 / 127.) + 3*(1-t)*t*t*(y2 / 127.) + t**3


def _fit_basis(x1, x2):
    """Reuse the fixed grid across channels without retaining any scene samples."""
    rows = []
    for x in _FIT_XS:
        t = _parameter(x, x1 / 127., x2 / 127.)
        rows.append((3*(1-t)**2*t, 3*(1-t)*t*t, t**3))
    return tuple(rows)


_cached_fit_basis = lru_cache(maxsize=1024)(_fit_basis)


def _fit_progress(ys, *, exhaustive=False):
    # Different X seeds can converge to different quantized minima. Refine
    # several seeds, and compare neighbouring Y integers after the LS solve.
    basis_for = _fit_basis if exhaustive else _cached_fit_basis

    def candidate(x1, x2, best=None):
        basis = [(a, b, y - c) for (a, b, c), y in zip(basis_for(x1, x2), ys)]
        aa = sum(a*a for a, b, y in basis)
        ab = sum(a*b for a, b, y in basis)
        bb = sum(b*b for a, b, y in basis)
        ay = sum(a*y for a, b, y in basis)
        by = sum(b*y for a, b, y in basis)
        determinant = aa*bb - ab*ab
        if best is None:
            best = (float("inf"), (x1, 0, x2, 127))
        if determinant > 1e-15:
            y1 = round(127*(ay*bb-by*ab)/determinant)
            y2 = round(127*(by*aa-ay*ab)/determinant)
            y1, y2 = max(0, min(127, y1)), max(0, min(127, y2))
            for a1 in range(max(0, y1-1), min(127, y1+1)+1):
                for a2 in range(max(0, y2-1), min(127, y2+1)+1):
                    error = 0.
                    for a, b, y in basis:
                        residual = abs(a*a1/127.+b*a2/127.-y)
                        if residual > best[0]:  # Ties still compete on control order.
                            break
                        if residual > error:
                            error = residual
                    else:
                        best = min(best, (error, (x1, a1, x2, a2)))
        return best

    best = (max(abs(x-y) for x, y in zip(_FIT_XS, ys)), LINEAR)
    # Exhaustive search visits every pair once, including all local seeds.
    if exhaustive:
        for x1 in range(128):
            for x2 in range(128):
                best = candidate(x1, x2, best)
        return best[1]

    candidate = lru_cache(maxsize=None)(candidate)
    seeds = sorted(candidate(x1, x2) for x1 in (0, 32, 64, 96, 127)
                   for x2 in (0, 32, 64, 96, 127))
    for seed in seeds:
        current = seed
        for step in (16, 8, 4, 2, 1):
            center = current[1]
            for x1 in (center[0]-step, center[0], center[0]+step):
                for x2 in (center[2]-step, center[2], center[2]+step):
                    if 0 <= x1 <= 127 and 0 <= x2 <= 127:
                        current = min(current, candidate(x1, x2))
        best = min(best, current)
    return best[1]


def _interpolation_bytes(controls):
    # VMD repeats the first 16-byte control block, shifted by each row.
    block = bytes(controls[channel][handle] for handle in range(4) for channel in range(4))
    return b"".join(block[row:] + bytes(row) for row in range(4))


_LINEAR_INTERPOLATION = _interpolation_bytes((LINEAR,) * 4)


def fit_scene_track(name, key_times, sample, *, morph=False, authored_times=None, on_excess=None):
    """Return integer VMD keys from a callable evaluating CURRENT scene values.

    ``sample`` accepts fractional VMD frames and returns a scalar morph weight
    or ``(position_xyz, quaternion_xyzw)``. Insert integer keys when needed;
    ``key_times`` are witnesses; optional ``authored_times`` select the initial
    output keys so dense sampling does not force unnecessary requantization.
    A track keyed on every frame gets one linear key per frame without fitting:
    baked motion has no curve worth recovering. A track with no authored keys
    (driven by a rig) becomes linear as soon as a two-frame interval fails.

    A failing adjacent-frame interval raises, unless ``on_excess(start, error)``
    is given: the closest curve is then kept and its error reported relative to
    the tolerance. Whole frames stay exact either way.
    """
    evaluate = sample
    # Cache fractional-grid witnesses only. Integer endpoints can differ
    # even in the sign of zero when evaluated with an int instead of a float.
    samples = {}
    last_value = last_sample = None

    def sample(t):
        nonlocal last_value, last_sample
        value = evaluate(t)
        if morph:
            weight = float(value)
            if math.isfinite(weight):
                return weight
        elif value is last_value:
            return last_sample
        elif all(math.isfinite(float(v)) for v in (*value[0], *value[1])):
            last_value, last_sample = value, (tuple(value[0]), _normalize(value[1]))
            return last_sample
        raise ValueError(f"VMD export encountered a non-finite value: {name}, frame {t}")

    range_error = f"VMD frame range is invalid: {name}"
    source_times = _validated_times(key_times, range_error)
    if not source_times:
        return []
    # Dense sampling times are witnesses, not mandatory output keys. Keeping
    # every dense key would re-quantize one Bezier into many less accurate ones.
    if authored_times is None:
        selected = source_times
        events = _off_grid_events(source_times)
    else:
        authored = _validated_times(authored_times, range_error)
        selected = [min(source_times), max(source_times), *authored]
        events = _off_grid_events(chain(source_times, authored))
    times = sorted({math.floor(t) for t in selected} | {math.ceil(t) for t in selected})
    every_frame = range(times[0], times[-1] + 1)
    unkeyed = authored_times is not None and not authored
    baked = authored_times is not None and set(authored).issuperset(every_frame)
    has_excess = False

    def endpoint(t):
        value = sample(t)
        if morph:
            encoded = _float32(value)
            error = abs(value-encoded) / MORPH_TOLERANCE
        else:
            p, q = value
            encoded = tuple(_float32(v) for v in p), tuple(_float32(v) for v in q)
            error = max(math.sqrt(sum((a-b)**2 for a,b in zip(p, encoded[0]))) / POSITION_TOLERANCE,
                        _angle(q, encoded[1]) / ROTATION_TOLERANCE)
        if error > 1:
            raise ValueError(f"VMD key precision exceeds tolerance: {name}, frame {t}, error/tolerance={error:g}")
        return encoded

    def payload(t, value, controls=None):
        if morph:
            return {"morph_name": name, "frame_number": t, "weight": value}
        return {"bone_name": name, "frame_number": t, "position": value[0], "rotation": value[1],
                "interpolation": _LINEAR_INTERPOLATION if controls is None else _interpolation_bytes(controls)}

    first = endpoint(times[0])
    result = [payload(times[0], first)]
    if baked:
        return result + [payload(t, endpoint(t)) for t in every_frame[1:]]

    def fit_bone_interval(start, end, left, right, witnesses):
        span = end - start
        xs = [(t - start) / span for t in witnesses]
        if samples:
            values = [samples[t] for t in witnesses]
        else:
            # Preserve the second normalization performed by _angle.
            values = []
            pose = None
            for t in witnesses:
                previous, pose = pose, sample(t)
                values.append(values[-1] if pose is previous else (pose[0], _normalize(pose[1])))
        origin = left[0]
        deltas = tuple(right[0][i] - origin[i] for i in range(3))
        interpolate = _prepare_slerp(left[1], right[1])
        still = left == right

        def errors(controls=None):
            worst = 0.
            previous = None
            for x, value in zip(xs, values):
                if still and value is previous:
                    continue
                previous = value
                p, unit_q = value
                if controls is None:
                    tx = ty = tz = tr = x
                else:
                    tx = bezier_value(controls[0], x)
                    ty = bezier_value(controls[1], x)
                    tz = bezier_value(controls[2], x)
                    tr = bezier_value(controls[3], x)
                ex = p[0] - (origin[0] + deltas[0] * tx)
                ey = p[1] - (origin[1] + deltas[1] * ty)
                ez = p[2] - (origin[2] + deltas[2] * tz)
                distance = math.sqrt(sum((ex**2, ey**2, ez**2)))
                rotation = interpolate(tr)
                worst = max(worst, distance / POSITION_TOLERANCE, _unit_angle(unit_q, _normalize(rotation)) / ROTATION_TOLERANCE)
                if worst > 1 and span > 1:
                    break  # This interval is split, whatever the exact error is.
            return worst

        error = errors()
        if error <= 1:
            return error, None

        # The 15 fit times are exact sixteenths of an integer span, already sampled.
        controls = [LINEAR] * 4
        fit_values = [values[bisect_left(witnesses, start + span * x)] for x in _FIT_XS]
        for axis, delta in enumerate(deltas):
            if abs(delta) > 1e-12:
                controls[axis] = _fit_progress([(v[0][axis]-origin[axis])/delta for v in fit_values])
        left_q = _normalize(left[1])
        angle = _unit_angle(left_q, _normalize(right[1]))
        if angle > 1e-12:
            controls[3] = _fit_progress([_unit_angle(left_q, v[1])/angle for v in fit_values])
        error = errors(controls)
        if error > 1 and span <= 1 and not has_excess:
            # Before rejecting an indivisible interval, search every seven-bit
            # X pair. Local minima must not reject a representable source curve.
            # The search is slow, so skip it once the track is known to be inexact.
            for axis, delta in enumerate(deltas):
                axis_error = max(abs(v[0][axis] - (origin[axis] + delta * bezier_value(controls[axis], x)))
                                 for x, v in zip(xs, values))
                if abs(delta) > 1e-12 and axis_error > POSITION_TOLERANCE / math.sqrt(3):
                    controls[axis] = _fit_progress([(v[0][axis]-origin[axis])/delta for v in fit_values], exhaustive=True)
            if angle > 1e-12:
                controls[3] = _fit_progress([_unit_angle(left_q, v[1])/angle for v in fit_values], exhaustive=True)
            error = errors(controls)
        if error > 1 and span > 1 and not samples:
            samples.update(zip(witnesses, values))
        return error, controls

    def interval(start, end, left, right):
        nonlocal has_excess
        interior = events[bisect_right(events, start):bisect_left(events, end)] if events else ()
        witnesses = _witness_times(range(start * 16 + 1, end * 16), interior)
        if morph:
            # Linear morph interpolation needs only one pass over the samples.
            delta = right - left
            span = end - start
            worst = 0.0
            for t in witnesses:
                if t not in samples:
                    samples[t] = sample(t)
                difference = abs(samples[t] - (left + delta * ((t - start) / span)))
                if difference > worst:
                    worst = difference
            error = worst / MORPH_TOLERANCE
            controls = None
        else:
            error, controls = fit_bone_interval(start, end, left, right, list(witnesses))
        if not math.isfinite(error) or error > 1:
            if unkeyed and end-start <= 2:
                raise _DenseMotion
            if end-start <= 1:
                if on_excess is None or not math.isfinite(error):
                    raise ValueError(f"VMD curve tolerance exceeded: {name}, frames {start}..{end}, "
                                     f"error/tolerance={error:.6g}")
                has_excess = True
                on_excess(start, error)
                result.append(payload(end, right, controls))
                return
            middle = (start+end)//2
            mid = endpoint(middle)
            interval(start, middle, left, mid)
            interval(middle, end, mid, right)
            return
        result.append(payload(end, right, controls))

    left = first
    try:
        for start, end in zip(times, times[1:]):
            right = endpoint(end)
            interval(start, end, left, right)
            samples.clear()
            left = right
    except _DenseMotion:
        return [payload(t, endpoint(t)) for t in every_frame]
    finally:
        samples.clear()
    return result

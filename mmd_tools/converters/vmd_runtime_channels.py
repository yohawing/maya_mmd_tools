"""Runtime bake joint-channel collection helpers."""

from __future__ import annotations

from array import array
import ctypes
import math
from typing import Dict, Optional, Tuple

import maya.api.OpenMaya as om
import maya.cmds as cmds


def runtime_joint_attrs() -> Tuple[str, str, str, str, str, str]:
    """Return joint channels keyed by runtime bake."""
    return ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ")


def create_runtime_joint_channel_arrays(
    bone_index_to_joint: Dict[int, str],
) -> Dict[str, Dict[str, Optional[om.MDoubleArray]]]:
    """Create per-joint channel arrays for runtime bake."""
    values: Dict[str, Dict[str, Optional[om.MDoubleArray]]] = {}
    for joint in bone_index_to_joint.values():
        if not cmds.objExists(joint):
            continue
        values[joint] = {attr: None for attr in runtime_joint_attrs()}
    return values


def create_runtime_joint_channel_static_state(
    bone_index_to_joint: Dict[int, str],
) -> Dict[str, Dict[str, dict]]:
    """Create per-channel static pruning state for runtime bake."""
    states: Dict[str, Dict[str, dict]] = {}
    for joint in bone_index_to_joint.values():
        if not cmds.objExists(joint):
            continue
        states[joint] = {
            attr: {"first": None, "is_static": True, "count": 0}
            for attr in runtime_joint_attrs()
        }
    return states


def collect_native_channels(batch, frame_count, joints, tolerances, channel_values, static_state) -> bool:
    """Read complete native frames by channel, keeping one temporary column at a time."""
    # Short clips cost less to append than to transpose.
    if tolerances is None or frame_count < 8 or batch["frame_count"] != frame_count:
        return False
    data = batch["local_channels"]
    indices = batch["ordered_bone_indices"]
    stride = batch["bone_count"] * 6
    # Maya's C++ command returns doubles, the optional runtime solver floats.
    if isinstance(data, array) and data.typecode == "d":
        samples = memoryview(data)
    elif isinstance(data, ctypes.Array) and data._type_ is ctypes.c_float:
        samples = memoryview(data).cast("B").cast("f")
    else:
        return False
    if len(indices) * 6 != stride or len(samples) != frame_count * stride:
        return False
    targets = [joints.get(index) for index in indices]
    if len(set(targets)) != len(targets):
        return False  # Preserve frame-major ordering for shared joints.

    for slot, joint in enumerate(targets):
        if joint not in channel_values or joint not in static_state:
            continue
        for axis, attr in enumerate(runtime_joint_attrs()):
            values = samples[slot * 6 + axis::stride].tolist()
            eps = tolerances[0]
            if axis >= 3:
                values = list(map(math.radians, values))
                eps = tolerances[1]
            first = values[0]
            # The streaming path repeats the first sample until motion exceeds
            # the static threshold. Later samples retain their exact values.
            for i in range(1, frame_count):
                if abs(values[i] - first) <= eps:
                    continue
                values[:i] = [first] * i
                channel_values[joint][attr] = om.MDoubleArray(values)
                break
            static_state[joint][attr].update(
                first=first, count=frame_count, is_static=channel_values[joint][attr] is None
            )
    return True


def append_bone_locals_to_channel_arrays(
    converter,
    bone_locals: Dict[int, Tuple[float, float, float, float, float, float]],
    channel_values: Dict[str, Dict[str, Optional[om.MDoubleArray]]],
    static_state: Dict[str, Dict[str, dict]],
) -> None:
    """Append one frame of local bone channels into runtime bake arrays."""
    attrs = runtime_joint_attrs()
    thresholds = (converter._static_eps_translate,) * 3 + (converter._static_eps_rotate,) * 3
    for bidx, (tx, ty, tz, rx, ry, rz) in bone_locals.items():
        joint = converter.bone_index_to_joint.get(bidx)
        chans = channel_values.get(joint)
        states = static_state.get(joint)
        if not chans or not states:
            continue

        # VMD motion scaling is already applied before runtime evaluation.
        values = (
            float(tx), float(ty), float(tz),
            math.radians(float(rx)), math.radians(float(ry)), math.radians(float(rz)),
        )
        for attr, value, eps in zip(attrs, values, thresholds):
            state = states[attr]
            first = state["first"]
            if first is None:
                state["first"] = value
                state["count"] = 1
                continue

            if state["is_static"]:
                if abs(value - first) <= eps:
                    state["count"] += 1
                    continue

                chans[attr] = om.MDoubleArray(state["count"], first)
                state["is_static"] = False

            array = chans[attr]
            if array is not None:
                array.append(value)
            state["count"] += 1

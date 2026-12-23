"""Runtime world-matrix to Maya local-channel decomposition helpers."""

from __future__ import annotations

from array import array
import ctypes
import math
from typing import Dict, List, Optional, Tuple

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .vmd_context import VmdRuntimeLocalDecomposeContext


ORDER_MAP = {
    0: om.MEulerRotation.kXYZ,
    1: om.MEulerRotation.kYZX,
    2: om.MEulerRotation.kZXY,
    3: om.MEulerRotation.kXZY,
    4: om.MEulerRotation.kYXZ,
    5: om.MEulerRotation.kZYX,
}


def _stable_long_dag_path(node: str) -> str:
    """Resolve an unambiguous DAG identifier to its canonical long path."""
    if node.startswith("|"):
        return node
    matches = cmds.ls(node, long=True) or []
    if len(matches) == 1 and matches[0].startswith("|"):
        return matches[0]
    return node


def build_bone_hierarchy_and_order_maps(context: VmdRuntimeLocalDecomposeContext) -> None:
    """Build bone parent and rotateOrder maps for runtime bake caches."""
    context.bone_parent_map.clear()
    context.bone_rotate_orders.clear()
    canonical_joint_by_index = {
        bidx: _stable_long_dag_path(joint)
        for bidx, joint in context.bone_index_to_joint.items()
    }
    bone_index_by_joint = {
        joint: bidx
        for bidx, joint in canonical_joint_by_index.items()
    }
    for bidx, joint in list(context.bone_index_to_joint.items()):
        context.bone_rotate_orders[bidx] = 0
        try:
            ro = cmds.getAttr(f"{joint}.rotateOrder")
            if ro is not None:
                context.bone_rotate_orders[bidx] = int(ro)
        except Exception:
            pass
        canonical_joint = canonical_joint_by_index[bidx]
        parent_path = canonical_joint.rpartition("|")[0] if canonical_joint.startswith("|") else ""
        context.bone_parent_map[bidx] = bone_index_by_joint.get(parent_path)
    context.logger.debug(f"Built hierarchy map for {len(context.bone_parent_map)} bones for runtime cache")


def build_runtime_bind_world_maps(context: VmdRuntimeLocalDecomposeContext) -> None:
    """Build bind-space maps used to convert runtime matrices for JO skinning."""
    context.bind_corrections.clear()
    context.runtime_bind_world_matrices.clear()
    context.runtime_no_orient_bind_world_matrices.clear()
    context.native_local_decompose_cache["inputs"] = None
    if len(context.bone_parent_map) == 0:
        build_bone_hierarchy_and_order_maps(context)

    index_to_bone_name = {idx: name for name, idx in context.bone_name_to_index.items()}
    resolved_bind_worlds: Dict[int, om.MMatrix] = {}

    def _bind_translate(bidx: int, joint: str) -> Tuple[float, float, float]:
        bone_name = index_to_bone_name.get(bidx)
        value = context.bone_bind_poses.get(bone_name) if bone_name else None
        if value is None:
            try:
                value = cmds.getAttr(f"{joint}.translate")[0]
            except Exception:
                value = (0.0, 0.0, 0.0)
        return float(value[0]), float(value[1]), float(value[2])

    def _resolve_bind_world(bidx: int) -> Optional[om.MMatrix]:
        if bidx in resolved_bind_worlds:
            return resolved_bind_worlds[bidx]
        joint = context.bone_index_to_joint.get(bidx)
        if not joint or not cmds.objExists(joint):
            return None

        tx, ty, tz = _bind_translate(bidx, joint)
        tm = om.MTransformationMatrix()
        tm.setTranslation(om.MVector(tx, ty, tz), om.MSpace.kTransform)
        q_jo, _ro = context.get_joint_orient_cache(joint)
        if q_jo is not None:
            tm.setRotation(q_jo)
        local_bind = tm.asMatrix()

        parent_idx = context.bone_parent_map.get(bidx)
        parent_world = _resolve_bind_world(parent_idx) if parent_idx is not None else None
        bind_world = local_bind * parent_world if parent_world is not None else local_bind
        resolved_bind_worlds[bidx] = bind_world
        return bind_world

    for bidx, joint in context.bone_index_to_joint.items():
        bind_world = _resolve_bind_world(bidx)
        if bind_world is None:
            continue
        context.runtime_bind_world_matrices[bidx] = bind_world
        bind_no_orient = om.MMatrix()
        bind_no_orient[12] = bind_world[12]
        bind_no_orient[13] = bind_world[13]
        bind_no_orient[14] = bind_world[14]
        context.runtime_no_orient_bind_world_matrices[bidx] = bind_no_orient


def compute_all_bone_locals(
    context: VmdRuntimeLocalDecomposeContext,
    world_matrices: List[List[float]],
    compute_maya_local_channels=None,
) -> Dict[int, Tuple[float, float, float, float, float, float]]:
    """Compute Maya local translate/rotate channels from runtime world matrices."""
    if not world_matrices or not context.bone_index_to_joint:
        return {}
    if len(context.runtime_bind_world_matrices) == 0:
        build_runtime_bind_world_maps(context)
    native_locals = compute_all_bone_locals_native(context, world_matrices, compute_maya_local_channels)
    if native_locals is not None:
        return native_locals
    locals_map: Dict[int, Tuple[float, float, float, float, float, float]] = {}
    maya_worlds: Dict[int, om.MMatrix] = {}
    for bidx in context.bone_index_to_joint:
        if bidx >= len(world_matrices):
            continue
        mmd_m = world_matrices[bidx]
        if not isinstance(mmd_m, (list, tuple)) or len(mmd_m) != 16:
            continue
        try:
            maya_flat = context.convert_mmd_world_matrix_to_maya(list(mmd_m))
            runtime_world = om.MMatrix(maya_flat)
            correction = context.bind_corrections.get(bidx)
            if correction is None:
                bind_world = context.runtime_bind_world_matrices.get(bidx)
                bind_no_orient = context.runtime_no_orient_bind_world_matrices.get(bidx)
                if bind_world is not None and bind_no_orient is not None:
                    correction = bind_world * bind_no_orient.inverse()
                    context.bind_corrections[bidx] = correction
            maya_worlds[bidx] = correction * runtime_world if correction is not None else runtime_world
        except Exception:
            pass
    for bidx, joint in context.bone_index_to_joint.items():
        if bidx not in maya_worlds:
            continue
        mw = maya_worlds[bidx]
        pidx = context.bone_parent_map.get(bidx)
        pw = maya_worlds.get(pidx) if pidx is not None else None
        try:
            local_m = (mw * pw.inverse()) if pw is not None else mw
            tm = om.MTransformationMatrix(local_m)
            t = tm.translation(om.MSpace.kTransform)
            tx, ty, tz = float(t.x), float(t.y), float(t.z)
            q_total = tm.rotation(asQuaternion=True)
            q_jo, ro = context.get_joint_orient_cache(joint)
            if q_jo is not None:
                q_rotate = q_total * q_jo.inverse()
            else:
                q_rotate = q_total
            e = q_rotate.asEulerRotation()
            order = ORDER_MAP.get(ro, om.MEulerRotation.kXYZ)
            if e.order != order:
                e.reorderIt(order)
            rx = math.degrees(e.x)
            ry = math.degrees(e.y)
            rz = math.degrees(e.z)
            locals_map[bidx] = (tx, ty, tz, rx, ry, rz)
        except Exception as e:
            context.logger.debug(f"local compute fail for bone_idx={bidx}: {e}")
    return locals_map


def compute_all_bone_locals_native(
    context: VmdRuntimeLocalDecomposeContext,
    world_matrices: List[List[float]],
    compute_maya_local_channels,
) -> Optional[Dict[int, Tuple[float, float, float, float, float, float]]]:
    """Use mmd-anim FFI to decompose runtime world matrices when available."""
    if compute_maya_local_channels is None:
        return None

    ordered_bone_indices = [
        bidx
        for bidx in context.bone_index_to_joint.keys()
        if bidx < len(world_matrices)
        and isinstance(world_matrices[bidx], (list, tuple))
        and len(world_matrices[bidx]) == 16
    ]
    if not ordered_bone_indices:
        return None

    static_inputs = get_native_local_decompose_static_inputs(context, ordered_bone_indices)
    if static_inputs is None:
        return None

    world_flat = []
    for bidx in ordered_bone_indices:
        world_flat.extend(float(value) for value in world_matrices[bidx])

    native_values = compute_maya_local_channels(
        world_flat,
        static_inputs["parent_indices"],
        static_inputs["bind_flat"],
        static_inputs["no_orient_flat"],
        static_inputs["joint_orient_flat"],
        static_inputs["rotate_orders"],
    )
    if native_values is None or len(native_values) != len(ordered_bone_indices):
        return None
    return {bidx: tuple(native_values[slot]) for slot, bidx in enumerate(ordered_bone_indices)}


def _maya_local_batch(command, context, batch, indices, inputs):
    """Use the Maya plug-in when the runtime has no local decomposition export."""
    count = len(indices)
    frames = int(batch.frame_count)
    stride = count * 16
    worlds = batch.world_matrices
    if frames <= 0 or len(worlds) != frames * stride:
        return None
    rig = []
    for i in indices:
        correction = context.runtime_bind_world_matrices[i] * context.runtime_no_orient_bind_world_matrices[i].inverse()
        rig.append(inputs["parent_indices"][i])
        rig.extend(correction)
        rig.extend(inputs["joint_orient_flat"][4 * i:4 * i + 4])

    # Keep each hex argument near 4 MiB even for long motions.
    block = max(1, 524288 // stride)
    channels = array("d")
    raw = memoryview(worlds).cast("B")
    for first in range(0, frames, block):
        stop = min(frames, first + block)
        values = command(count, *rig, raw[first * stride * 4:stop * stride * 4].hex())
        if not values or len(values) != (stop - first) * count * 6:
            return None
        channels.extend(values)
    return {
        "ordered_bone_indices": tuple(indices),
        "frame_count": frames,
        "bone_count": count,
        "local_channels": channels,
    }


def compute_native_local_channel_batch(
    context: VmdRuntimeLocalDecomposeContext,
    batch_result,
    compute_maya_local_channels_batch,
):
    """Compute native local channels for an entire runtime batch when possible."""
    if compute_maya_local_channels_batch is None:
        command = getattr(cmds, "mmdVmdLocalChannels", None)
        worlds = getattr(batch_result, "world_matrices", None)
        if not command or not isinstance(worlds, ctypes.Array) or worlds._type_ is not ctypes.c_float:
            return None
    bone_count = int(getattr(batch_result, "bone_count", 0))
    ordered_bone_indices = list(range(bone_count))
    if not ordered_bone_indices or any(bidx not in context.bone_index_to_joint for bidx in ordered_bone_indices):
        return None
    static_inputs = get_native_local_decompose_static_inputs(context, ordered_bone_indices)
    if static_inputs is None:
        return None
    if compute_maya_local_channels_batch is None:
        try:
            return _maya_local_batch(command, context, batch_result, ordered_bone_indices, static_inputs)
        except (RuntimeError, TypeError, OverflowError) as exc:
            context.logger.debug("Maya batch local decomposition failed: %s", exc)
            return None
    native_batch = compute_maya_local_channels_batch(
        batch_result.world_matrices,
        int(batch_result.frame_count),
        int(batch_result.bone_count),
        static_inputs["parent_indices"],
        static_inputs["bind_flat"],
        static_inputs["no_orient_flat"],
        static_inputs["joint_orient_flat"],
        static_inputs["rotate_orders"],
    )
    if native_batch is None:
        return None
    return {
        "ordered_bone_indices": tuple(ordered_bone_indices),
        "frame_count": int(native_batch.frame_count),
        "bone_count": int(native_batch.bone_count),
        "local_channels": native_batch.local_channels,
    }


def get_native_local_decompose_static_inputs(
    context: VmdRuntimeLocalDecomposeContext,
    ordered_bone_indices: List[int],
) -> Optional[Dict[str, list]]:
    """Return cached static inputs for native runtime local decomposition."""
    cached = context.native_local_decompose_cache.get("inputs")
    if cached and cached.get("ordered_bone_indices") == tuple(ordered_bone_indices):
        return cached

    parent_lookup = {bidx: slot for slot, bidx in enumerate(ordered_bone_indices)}
    parent_indices = []
    bind_flat = []
    no_orient_flat = []
    joint_orient_flat = []
    rotate_orders = []
    for bidx in ordered_bone_indices:
        joint = context.bone_index_to_joint.get(bidx)
        bind_world = context.runtime_bind_world_matrices.get(bidx)
        bind_no_orient = context.runtime_no_orient_bind_world_matrices.get(bidx)
        if not joint or bind_world is None or bind_no_orient is None:
            return None

        parent_bidx = context.bone_parent_map.get(bidx)
        parent_indices.append(parent_lookup.get(parent_bidx, -1))
        bind_flat.extend(float(bind_world[index]) for index in range(16))
        no_orient_flat.extend(float(bind_no_orient[index]) for index in range(16))

        q_jo, ro = context.get_joint_orient_cache(joint)
        if q_jo is None:
            joint_orient_flat.extend((0.0, 0.0, 0.0, 1.0))
        else:
            joint_orient_flat.extend((float(q_jo.x), float(q_jo.y), float(q_jo.z), float(q_jo.w)))
        rotate_orders.append(int(ro))

    if any(order != 0 for order in rotate_orders):
        return None

    cached = {
        "ordered_bone_indices": tuple(ordered_bone_indices),
        "parent_indices": parent_indices,
        "bind_flat": bind_flat,
        "no_orient_flat": no_orient_flat,
        "joint_orient_flat": joint_orient_flat,
        "rotate_orders": rotate_orders,
    }
    context.native_local_decompose_cache["inputs"] = cached
    return cached

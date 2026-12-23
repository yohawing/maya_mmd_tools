"""Convert IK/append-driven VMD bone frames for models without a live MMD rig."""

from __future__ import annotations

import io
import math
import struct
from typing import Any, Callable, Dict, List, Mapping, Sequence

import maya.api.OpenMaya as om
import maya.cmds as cmds

from ..core.constants import (
    ATTR_MMD_BONE_FLAGS,
    ATTR_MMD_BONE_INDEX,
    ATTR_MMD_BONE_NAME,
    ATTR_MMD_FIXED_AXIS,
    ATTR_MMD_GRANT_PARENT_INDEX,
    ATTR_MMD_GRANT_RATE,
)
from ..core.model_dag_descriptor import ModelDagDescriptorSet, build_model_descriptors_from_dag
from ..core.native.mmd_anim_runtime import MmdRuntimeClip, MmdRuntimeInstance, MmdRuntimeModel
from ..core.pmx_data.bone import PmxBone, PmxBoneFlag
from ..core.pmx_data.header import PmxHeader
from ..core.pmx_data.ik_link import PmxIKLink
from .vmd_registered_sparse import RegisteredSparseBoneFrame
from .vmd_runtime_rig_helper import MMD_APPEND_NODE_TYPES, MMD_CCD_IK_NODE_TYPES
from .vmd_runtime_sources import scale_vmd_bone_translation_bytes
from .vmd_timeline import get_animation_frame_range

_LINEAR = {
    channel: (0.0, 0.0, 1.0, 1.0)
    for channel in ("translate_x", "translate_y", "translate_z", "rotation")
}
_EPSILON = 1.0e-5


def has_live_mmd_rig(joints: List[str]) -> bool:
    """Return whether MMD append/IK nodes drive any of the joints."""
    if not joints:
        return False
    history = cmds.listHistory(joints, pruneDagObjects=True) or []
    return bool(cmds.ls(history, type=MMD_APPEND_NODE_TYPES + MMD_CCD_IK_NODE_TYPES))


def _derived_bone_indices(vmd_data: Any, descriptors: ModelDagDescriptorSet, names: List[str]) -> List[int]:
    """Return append targets and links of IK solvers that the motion ever enables."""
    switches: Dict[str, List[tuple]] = {}
    for frame in getattr(vmd_data, "ik_show_hide_frames", None) or []:
        for name, enabled in frame.ik_states:
            switches.setdefault(name, []).append((frame.frame_number, bool(enabled)))
    derived = {append.target_bone_index for append in descriptors.append_transforms}
    for solver in descriptors.ik_solvers:
        # IK is enabled until the first switch.
        states = sorted(switches.get(names[solver.ik_bone_index], ()))
        if not states or states[0][0] > 0 or any(enabled for _, enabled in states):
            links = descriptors.ik_links[solver.link_offset : solver.link_offset + solver.link_count]
            derived.update(link.bone_index for link in links)
    return sorted(derived)


def _registration_pmx_bytes(
    descriptors: ModelDagDescriptorSet, joints: Mapping[int, str], names: List[str]
) -> bytes:
    """Build a bones-only PMX that supplies the names needed to register a VMD clip."""
    header = PmxHeader()
    header.version = 2.0
    header.vertex_index_size = header.texture_index_size = header.material_index_size = 4
    header.bone_index_size = header.morph_index_size = header.rigid_body_index_size = 4
    solvers = {solver.ik_bone_index: solver for solver in descriptors.ik_solvers}
    stream = io.BytesIO()
    header.write(stream)
    # Vertex, face, texture and material counts.
    stream.write(struct.pack("<4I", 0, 0, 0, 0))
    stream.write(struct.pack("<I", len(descriptors.bones)))
    for index, source in enumerate(descriptors.bones):
        bone = PmxBone(header.bone_index_size, header.encoding)
        bone.name = names[index]
        bone.position = tuple(source.rest_position_xyz)
        bone.parent_bone_index = source.parent_index
        bone.transform_layer = source.transform_order
        flags = int(cmds.getAttr(f"{joints[index]}.{ATTR_MMD_BONE_FLAGS}"))
        bone.bone_flag = flags & int(PmxBoneFlag.AXIS_FIXED)
        if bone.bone_flag:
            bone.axis_direction = cmds.getAttr(f"{joints[index]}.{ATTR_MMD_FIXED_AXIS}")[0]
        solver = solvers.get(index)
        if solver is not None:
            bone.bone_flag |= int(PmxBoneFlag.IK)
            bone.ik_target_bone_index = solver.target_bone_index
            bone.ik_loop_count = solver.iteration_count
            bone.ik_limit_angle = solver.limit_angle
            for source_link in descriptors.ik_links[solver.link_offset : solver.link_offset + solver.link_count]:
                link = PmxIKLink(header.bone_index_size)
                link.ik_bone_index = source_link.bone_index
                bone.ik_links.append(link)
        bone.write(stream)
    # Morph, display frame, rigid body and joint counts.
    stream.write(struct.pack("<4I", 0, 0, 0, 0))
    return stream.getvalue()


def _evaluate_world_matrices(descriptors, registration_bytes: bytes, vmd_bytes: bytes, frame_count: int):
    """Evaluate every VMD frame and return the flat MMD world-matrix batch."""
    resources = []
    try:
        for create in (
            lambda: MmdRuntimeModel.from_pmx_bytes(registration_bytes),
            lambda: MmdRuntimeClip.from_vmd_bytes_for_model(resources[0], vmd_bytes),
            lambda: MmdRuntimeModel.from_descriptors(descriptors),
            lambda: MmdRuntimeInstance.for_model(resources[2]),
        ):
            resource = create()
            if resource is None:
                raise RuntimeError("mmd-anim runtime could not be created from the scene model")
            resources.append(resource)
        batch = resources[3].evaluate_clip_frame_batch(resources[1], 0.0, 1.0, frame_count)
        if batch is None:
            raise RuntimeError("mmd-anim runtime could not evaluate the motion")
        return batch
    finally:
        for resource in reversed(resources):
            resource.free()


def _local_samples(batch, bone_index: int, parent_index: int, rest_offset, motion_scale: float) -> List[tuple]:
    """Return VMD-space (position, rotation) samples of one bone relative to its parent."""
    stride = batch.bone_count * 16
    samples = []
    for frame in range(batch.frame_count):
        start = frame * stride + bone_index * 16
        matrix = om.MMatrix(batch.world_matrices[start : start + 16])
        if parent_index >= 0:
            start = frame * stride + parent_index * 16
            matrix *= om.MMatrix(batch.world_matrices[start : start + 16]).inverse()
        rotation = om.MTransformationMatrix(matrix).rotation(asQuaternion=True)
        position = tuple((matrix[12 + axis] - rest_offset[axis]) / motion_scale for axis in range(3))
        samples.append((position, (rotation.x, rotation.y, rotation.z, rotation.w)))
    return samples


def _same_pose(first: tuple, second: tuple) -> bool:
    if any(abs(a - b) > _EPSILON for a, b in zip(first[0], second[0])):
        return False
    return abs(sum(a * b for a, b in zip(first[1], second[1]))) > 1.0 - _EPSILON * _EPSILON


def evaluate_unrigged_bone_frames(
    vmd_data: Any,
    vmd_bytes: bytes,
    target_model: str,
    joints: Mapping[int, str],
    motion_scale: float,
) -> Dict[int, List[RegisteredSparseBoneFrame]]:
    """Return evaluated per-frame keys for bones that need an IK/append solver.

    A bone that stays at its rest pose returns an empty list, so stacking an
    unrelated motion does not key it.
    """
    descriptors = build_model_descriptors_from_dag(target_model)
    names = [
        cmds.getAttr(f"{joints[index]}.{ATTR_MMD_BONE_NAME}") or "" for index in range(len(descriptors.bones))
    ]
    derived = _derived_bone_indices(vmd_data, descriptors, names)
    if not derived:
        return {}
    batch = _evaluate_world_matrices(
        descriptors,
        _registration_pmx_bytes(descriptors, joints, names),
        scale_vmd_bone_translation_bytes(vmd_bytes, motion_scale),
        get_animation_frame_range(vmd_data)[1] + 1,
    )
    rest_pose = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    result = {}
    for index in derived:
        bone = descriptors.bones[index]
        rest_offset = bone.rest_position_xyz
        if bone.parent_index >= 0:
            parent_rest = descriptors.bones[bone.parent_index].rest_position_xyz
            rest_offset = tuple(a - b for a, b in zip(rest_offset, parent_rest))
        samples = _local_samples(batch, index, bone.parent_index, rest_offset, motion_scale)
        frames = result[index] = []
        if all(_same_pose(sample, rest_pose) for sample in samples):
            continue
        for frame, sample in enumerate(samples):
            # Held poses only need their first and last key.
            held = 0 < frame < len(samples) - 1 and _same_pose(sample, samples[frame - 1])
            if held and _same_pose(sample, samples[frame + 1]):
                continue
            frames.append(RegisteredSparseBoneFrame(names[index], index, frame, *sample, _LINEAR))
    return result


def collect_unrigged_appends(joints: Sequence[str]) -> Dict[str, tuple]:
    """Return ``{target: (source, ratio, flags)}`` by long name, empty for a live rig."""
    grant_mask = int(PmxBoneFlag.GRANT_PARENT_ROTATE | PmxBoneFlag.GRANT_PARENT_MOVE)
    by_index = {}
    targets = {}
    for joint in cmds.ls(joints, long=True) or [] if joints else []:
        if not cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=joint, exists=True):
            continue
        by_index[int(cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_INDEX}"))] = joint
        if cmds.attributeQuery(ATTR_MMD_BONE_FLAGS, node=joint, exists=True):
            flags = int(cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_FLAGS}"))
            if flags & grant_mask and cmds.attributeQuery(ATTR_MMD_GRANT_PARENT_INDEX, node=joint, exists=True):
                targets[joint] = flags
    if not targets or has_live_mmd_rig(list(joints)):
        return {}
    result = {}
    for joint, flags in targets.items():
        source = by_index.get(int(cmds.getAttr(f"{joint}.{ATTR_MMD_GRANT_PARENT_INDEX}")))
        if source is not None:
            result[joint] = (source, float(cmds.getAttr(f"{joint}.{ATTR_MMD_GRANT_RATE}")), flags)
    return result


def _scaled_append_rotation(rotation: om.MQuaternion, ratio: float) -> om.MQuaternion:
    """Scale a source rotation as mmd-anim's append primitive does."""
    x, y, z, w = rotation
    # Same quaternion sign as D3DXQuaternionRotationMatrix.
    if (w if w * w >= 0.25 else max((x, y, z), key=abs)) < 0.0:
        x, y, z, w = -x, -y, -z, -w
    angle = math.acos(max(-1.0, min(1.0, w)))
    if w < 0.0:
        # MMD subtracts 3.14 here, not pi.
        angle -= 3.14
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1.0e-7:
        return om.MQuaternion()
    scale = math.sin(angle * ratio) / length
    return om.MQuaternion(x * scale, y * scale, z * scale, math.cos(angle * ratio))


def remove_append(
    joint: str,
    appends: Mapping[str, tuple],
    read_pose: Callable[[str], tuple],
    visited: tuple = (),
) -> tuple:
    """Split a final VMD-space pose into ``(own pose, append position)``.

    MMD applies the append again on playback, so a VMD key holds only the
    bone's own motion.
    """
    source, ratio, flags = appends[joint]
    position, rotation = read_pose(joint)
    source_position, source_rotation = read_pose(source)
    if source in appends and source != joint and source not in visited:
        source_own, source_append_position = remove_append(source, appends, read_pose, (*visited, joint))
        if flags & int(PmxBoneFlag.LOCAL):
            source_position, source_rotation = source_own
        else:
            source_position = source_append_position
    append_position = (0.0, 0.0, 0.0)
    if flags & int(PmxBoneFlag.GRANT_PARENT_MOVE):
        append_position = tuple(value * ratio for value in source_position)
        position = tuple(a - b for a, b in zip(position, append_position))
    if flags & int(PmxBoneFlag.GRANT_PARENT_ROTATE):
        append_rotation = _scaled_append_rotation(om.MQuaternion(source_rotation), ratio)
        rotation = tuple(append_rotation.inverse() * om.MQuaternion(rotation))
    own = (tuple(position), tuple(rotation))
    rest_pose = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    return (rest_pose if _same_pose(own, rest_pose) else own), append_position


def interpolate_pose(first: tuple, second: tuple, weight: float) -> tuple:
    """Interpolate two VMD-space poses along the shorter rotation."""
    start, end = om.MQuaternion(first[1]), om.MQuaternion(second[1])
    if sum(a * b for a, b in zip(start, end)) < 0.0:
        end.negateIt()
    position = tuple(a + (b - a) * weight for a, b in zip(first[0], second[0]))
    return position, tuple(om.MQuaternion.slerp(start, end, weight))

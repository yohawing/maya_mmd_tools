"""Build physics descriptors from the Maya Physics DAG hierarchy.

Reads mmdRigidBodyShape / mmdPhysicsJointShape attributes and produces
a PhysicsDescriptorSet identical to build_descriptors_from_pmx output.
"""

from __future__ import annotations

import hashlib
from typing import List, Optional, Sequence

from maya import cmds

from mmd_tools.core.constants import (
    ATTR_MMD_PMX_REST_POSITION,
    CONSTRAINTS_GROUP,
    PHYSICS_GROUP,
    RIGID_BODIES_GROUP,
)
from mmd_tools.core.native.mmd_anim_runtime_types import (
    MMD_RUNTIME_PHYSICS_JOINT_KIND_GENERIC_6DOF_SPRING,
    MMD_RUNTIME_PHYSICS_JOINT_KIND_UNSUPPORTED,
    MmdRuntimeFfiPhysicsJointDesc,
    MmdRuntimeFfiPhysicsRigidbodyDesc,
)
from mmd_tools.physics.descriptor import (
    DescriptorValidationError,
    PhysicsDescriptorSet,
    _joint_descriptor,
    _rigid_body_descriptor,
    validate_joint_fields,
    validate_rigid_body_fields,
)
from mmd_tools.core.maya_angle import maya_angle_to_radians


def find_group(parent: str, name: str) -> Optional[str]:
    """Return the child transform with this name, ignoring its namespace."""
    children = cmds.listRelatives(parent, children=True, fullPath=True, type="transform") or []
    for child in children:
        leaf_name = child.rsplit("|", 1)[-1]
        if leaf_name.rsplit(":", 1)[-1] == name:
            return child
    return None


def find_shapes(group: Optional[str], node_type: str) -> list[tuple[str, str]]:
    """Return (transform, shape) pairs under a group in PMX order."""
    if not group:
        return []
    result = []
    children = cmds.listRelatives(group, children=True, fullPath=True, type="transform") or []
    for transform in children:
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True, type=node_type) or []
        if shapes:
            result.append((transform, shapes[0]))
    result.sort(key=lambda p: get_attr(p[1], "pmxIndex", 9999))
    return result


def get_attr(node: str, attr: str, default=None):
    """Return an attribute value, or the default when it cannot be read."""
    try:
        return cmds.getAttr(f"{node}.{attr}")
    except Exception:
        return default


def get_vector(node: str, attr: str) -> tuple[float, float, float]:
    """Return an XYZ attribute in Maya's current unit."""
    x = float(get_attr(node, f"{attr}X", 0.0))
    y = float(get_attr(node, f"{attr}Y", 0.0))
    z = float(get_attr(node, f"{attr}Z", 0.0))
    return (x, y, z)


def _get_angle_vector_radians(node: str, attr: str) -> tuple[float, float, float]:
    """Read kAngle attrs in Maya's current unit and return radians."""
    values = (
        get_attr(node, f"{attr}X", 0.0),
        get_attr(node, f"{attr}Y", 0.0),
        get_attr(node, f"{attr}Z", 0.0),
    )
    return maya_angle_to_radians(values)


def _resolve_bone_world_position(
    shape: str,
    bone_joints: Optional[Sequence[Optional[str]]] = None,
) -> tuple[float, float, float]:
    """Get rest-pose world position of the bone linked to this rigid body."""
    joint = None
    connections = cmds.listConnections(f"{shape}.relatedBone", source=True, destination=False) or []
    if connections:
        joint = connections[0]

    if not joint:
        bone_idx = int(get_attr(shape, "relatedBoneIndex", -1))
        if bone_joints and 0 <= bone_idx < len(bone_joints):
            joint = bone_joints[bone_idx]

    if joint and cmds.objExists(joint):
        if cmds.attributeQuery(ATTR_MMD_PMX_REST_POSITION, node=joint, exists=True):
            value = cmds.getAttr(f"{joint}.{ATTR_MMD_PMX_REST_POSITION}")
            if value:
                return tuple(float(component) for component in value[0])
        pos = cmds.xform(joint, query=True, worldSpace=True, translation=True)
        # Legacy scenes may not have the saved PMX rest position.  Their joint
        # transform is already in effective Maya units; only convert handedness.
        return (pos[0], pos[1], -pos[2])

    return (0.0, 0.0, 0.0)


def build_descriptors_from_dag(
    root_group: str,
    bone_joints: Optional[Sequence[Optional[str]]] = None,
    bone_count: int = 0,
    import_scale: float = 1.0,
) -> PhysicsDescriptorSet:
    """Build typed descriptors from the Physics DAG hierarchy.

    Reads rigid body and joint shapes under ``root_group/Physics/…`` and
    produces the same ctypes descriptor arrays as ``build_descriptors_from_pmx``.

    Args:
        root_group: Model root transform containing the Physics hierarchy.
        bone_joints: Maya joint paths indexed by PMX bone index (for bone
            position lookup).  Falls back to message connections on each shape.
        bone_count: Total number of PMX bones (for validation range checks).
        import_scale: Scale the model was imported at. Lengths are divided by it, so that
            the runtime works at the original PMX size.

    Returns:
        PhysicsDescriptorSet with ctypes arrays ready for FFI.
    """
    def unscaled(values):
        return tuple(value / import_scale for value in values)

    physics_group = find_group(root_group, PHYSICS_GROUP)
    if not physics_group:
        return PhysicsDescriptorSet(
            rigid_bodies=[], joints=[], identity_hash="", validation_errors=[]
        )

    rb_group = find_group(physics_group, RIGID_BODIES_GROUP)
    jt_group = find_group(physics_group, CONSTRAINTS_GROUP)

    errors: List[DescriptorValidationError] = []
    rb_descs: List[MmdRuntimeFfiPhysicsRigidbodyDesc] = []
    hash_parts: List[bytes] = []

    rb_pairs = find_shapes(rb_group, "mmdRigidBodyShape") if rb_group else []
    rb_index_to_dense: dict[int, int] = {}
    for dense_index, (_transform, shape) in enumerate(rb_pairs):
        source_index = int(get_attr(shape, "pmxIndex", -1))
        if source_index < 0:
            errors.append(DescriptorValidationError(
                dense_index, "rigid_body", "pmx_index", f"invalid pmxIndex {source_index}",
            ))
        elif source_index in rb_index_to_dense:
            errors.append(DescriptorValidationError(
                dense_index, "rigid_body", "pmx_index", f"duplicate pmxIndex {source_index}",
            ))
        else:
            rb_index_to_dense[source_index] = dense_index

    for i, (_transform, shape) in enumerate(rb_pairs):
        shape_type = int(get_attr(shape, "shapeType", 0))
        shape_size = unscaled(get_vector(shape, "shapeSize"))
        position = unscaled(get_vector(shape, "position"))
        rotation = _get_angle_vector_radians(shape, "rotation")
        mode = int(get_attr(shape, "physicsMode", 0))
        mass = float(get_attr(shape, "mass", 0.0))
        linear_damping = float(get_attr(shape, "linearDamping", 0.0))
        angular_damping = float(get_attr(shape, "angularDamping", 0.0))
        friction = float(get_attr(shape, "friction", 0.0))
        restitution = float(get_attr(shape, "restitution", 0.0))
        collision_group = int(get_attr(shape, "collisionGroup", 0))
        collision_mask = int(get_attr(shape, "collisionMask", 0))
        bone_index = int(get_attr(shape, "relatedBoneIndex", -1))

        errs = validate_rigid_body_fields(
            i, shape_type, shape_size, position, rotation,
            mass, linear_damping, angular_damping, friction, restitution,
            collision_group, collision_mask, bone_index, mode,
            bone_count=bone_count,
        )
        errors.extend(errs)

        bone_pos = unscaled(_resolve_bone_world_position(shape, bone_joints))
        desc, hash_bytes = _rigid_body_descriptor(
            shape_type, shape_size, position, rotation,
            mass, linear_damping, angular_damping, friction, restitution,
            collision_group, collision_mask, bone_index, mode, bone_pos,
        )
        rb_descs.append(desc)
        hash_parts.append(hash_bytes)

    jt_descs: List[MmdRuntimeFfiPhysicsJointDesc] = []
    rb_count = len(rb_descs)

    jt_pairs = find_shapes(jt_group, "mmdPhysicsJointShape") if jt_group else []
    for i, (_transform, shape) in enumerate(jt_pairs):
        raw_type = int(get_attr(shape, "jointType", 0))
        jt_kind = (
            MMD_RUNTIME_PHYSICS_JOINT_KIND_GENERIC_6DOF_SPRING
            if raw_type == 0
            else MMD_RUNTIME_PHYSICS_JOINT_KIND_UNSUPPORTED
        )
        position = unscaled(get_vector(shape, "position"))
        rotation = _get_angle_vector_radians(shape, "rotation")
        trans_min = unscaled(get_vector(shape, "translationLimitMin"))
        trans_max = unscaled(get_vector(shape, "translationLimitMax"))
        rot_min = _get_angle_vector_radians(shape, "rotationLimitMin")
        rot_max = _get_angle_vector_radians(shape, "rotationLimitMax")
        spring_trans = get_vector(shape, "springTranslation")
        spring_rot = get_vector(shape, "springRotation")

        rb_a_source_index = int(get_attr(shape, "rigidBodyAIndex", -1))
        rb_b_source_index = int(get_attr(shape, "rigidBodyBIndex", -1))
        if rb_a_source_index < 0 or rb_b_source_index < 0:
            # PMX uses negative body indices for placeholder joints.  They
            # are omitted by the native builder, not treated as bad worlds.
            continue
        rb_a_index = rb_index_to_dense.get(rb_a_source_index, -1)
        rb_b_index = rb_index_to_dense.get(rb_b_source_index, -1)
        if rb_a_source_index >= 0 and rb_a_index < 0:
            errors.append(DescriptorValidationError(
                i, "joint", "rigidbody_a_pmx_index",
                f"missing rigid body pmxIndex {rb_a_source_index}",
            ))
        if rb_b_source_index >= 0 and rb_b_index < 0:
            errors.append(DescriptorValidationError(
                i, "joint", "rigidbody_b_pmx_index",
                f"missing rigid body pmxIndex {rb_b_source_index}",
            ))

        errs = validate_joint_fields(
            i, jt_kind, rb_a_index, rb_b_index, rb_count,
            position, rotation, trans_min, trans_max,
            rot_min, rot_max, spring_trans, spring_rot,
        )
        errors.extend(errs)
        if errs:
            # c_size_t cannot represent an invalid reference.  Do not emit a
            # seemingly valid constraint that points at body zero; the
            # validation errors keep the descriptor set rejected by callers.
            continue

        desc, hash_bytes = _joint_descriptor(
            jt_kind, rb_a_index, rb_b_index, position, rotation,
            trans_min, trans_max, rot_min, rot_max, spring_trans, spring_rot,
        )
        jt_descs.append(desc)
        hash_parts.append(hash_bytes)

    identity = hashlib.sha256(b"".join(hash_parts)).hexdigest() if hash_parts else ""

    return PhysicsDescriptorSet(
        rigid_bodies=rb_descs,
        joints=jt_descs,
        identity_hash=identity,
        validation_errors=errors,
    )

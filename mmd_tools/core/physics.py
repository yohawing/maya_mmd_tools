"""Read and edit the rigid bodies and joints of a model in the Maya scene.

Every edit validates its values before writing, is one Undo step and raises on
failure.  Nodes are full DAG paths.
"""

from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
import math
from typing import Optional

from maya import cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaRender as omr

from mmd_tools.core.collider_authoring import connect_collider_authoring_follow, set_collider_authoring_pose
from mmd_tools.core.constants import (
    ATTR_MMD_BONE_INDEX,
    CONSTRAINTS_GROUP,
    PHYSICS_GROUP,
    RIGID_BODIES_GROUP,
)
from mmd_tools.core.coordinate_transform import mmd_point_to_maya
from mmd_tools.core.logger import get_logger
from mmd_tools.core.maya_angle import maya_angle_to_radians, radians_to_maya_angle
from mmd_tools.core.maya_identity import unique_long_name
from mmd_tools.core.maya_undo import undo_chunk_or_revert
from mmd_tools.core.model_spec import MmdPhysicsJointSpec, MmdRigidBodySpec
from mmd_tools.core.model_registry import REGISTRY_CATEGORY_PHYSICS, list_model_registry_members
from mmd_tools.core.physics_dag_descriptor import find_group, find_shapes, get_attr, get_vector
from mmd_tools.core.physics_form_validation import (
    PhysicsFormValidationError,
    parse_joint_form,
    parse_rigid_body_form,
)

logger = get_logger(__name__)

_RIGID_BODY = (RIGID_BODIES_GROUP, "mmdRigidBodyShape")
_JOINT = (CONSTRAINTS_GROUP, "mmdPhysicsJointShape")


# -- Rigid bodies --


def read_rigid_bodies(model_root: str) -> tuple[MmdRigidBodySpec, ...]:
    """Return the model's rigid bodies in PMX order."""
    bones = lru_cache(maxsize=None)(lambda: _bones_by_index(model_root))
    return tuple(_read_rigid_body(*pair, bones) for pair in _find_items(model_root, _RIGID_BODY))


def read_rigid_body(model_root: str, node: str) -> MmdRigidBodySpec:
    """Return one rigid body from its transform."""
    return _read_rigid_body(node, _shape_of(node, _RIGID_BODY), lambda: _bones_by_index(model_root))


def update_rigid_body(model_root: str, body: MmdRigidBodySpec) -> MmdRigidBodySpec:
    """Write the values of ``body`` to its node and return the saved rigid body.

    ``index`` is not written. Raises ``PhysicsFormValidationError`` (a
    ``ValueError``) when a value is invalid or a node belongs to another model.
    """
    transform, shape = _require_item(model_root, body.maya_node, _RIGID_BODY, "related_bone_node")
    body = parse_rigid_body_form(asdict(body))
    bone, bone_index = _require_bone(model_root, body.related_bone_node)
    with undo_chunk_or_revert(cmds, "MMD Physics Edit"):
        cmds.setAttr(f"{shape}.nameJp", body.name, type="string")
        cmds.setAttr(f"{shape}.nameEn", body.name_english, type="string")
        cmds.setAttr(f"{shape}.shapeType", body.shape)
        cmds.setAttr(f"{shape}.physicsMode", body.physics_mode)
        cmds.setAttr(f"{shape}.collisionGroup", body.collision_group)
        cmds.setAttr(f"{shape}.collisionMask", body.collision_mask)
        cmds.setAttr(f"{shape}.mass", body.mass)
        cmds.setAttr(f"{shape}.linearDamping", body.linear_damping)
        cmds.setAttr(f"{shape}.angularDamping", body.angular_damping)
        cmds.setAttr(f"{shape}.restitution", body.restitution)
        cmds.setAttr(f"{shape}.friction", body.friction)
        cmds.setAttr(f"{shape}.shapeSize", *body.shape_size, type="double3")
        _set_binding(shape, "relatedBone", "relatedBoneIndex", bone, bone_index)
        set_collider_authoring_pose(
            transform, shape, body.pmx_position, tuple(map(math.radians, body.pmx_rotation_degrees))
        )
        _mark_geometry_draw_dirty(shape)
        invalidate_physics_cache(model_root)
    return read_rigid_body(model_root, transform)


def create_rigid_body(model_root: str) -> MmdRigidBodySpec:
    """Create an unbound sphere at the origin and return it."""
    with undo_chunk_or_revert(cmds, "MMD Physics Create"):
        transform, shape, index = _create_item(model_root, _RIGID_BODY, "rb")
        cmds.setAttr(f"{shape}.nameJp", f"剛体{index}", type="string")
        cmds.setAttr(f"{shape}.nameEn", f"rigid_body_{index}", type="string")
        cmds.setAttr(f"{shape}.shapeType", 0)
        cmds.setAttr(f"{shape}.shapeSize", 0.5, 0.5, 0.5, type="double3")
        cmds.setAttr(f"{shape}.mass", 1.0)
        cmds.setAttr(f"{shape}.collisionGroup", 0)
        cmds.setAttr(f"{shape}.collisionMask", 0xFFFF)
        set_collider_authoring_pose(transform, shape, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        invalidate_physics_cache(model_root)
    logger.info("Created rigid body '%s'", transform)
    return read_rigid_body(model_root, transform)


def duplicate_rigid_body(model_root: str, body: MmdRigidBodySpec) -> MmdRigidBodySpec:
    """Copy the scene values of ``body`` to a new rigid body and return it."""
    _source, source_shape = _require_item(model_root, body.maya_node, _RIGID_BODY, "related_bone_node")
    with undo_chunk_or_revert(cmds, "MMD Physics Duplicate"):
        transform, shape, _index = _create_item(model_root, _RIGID_BODY, "rb")
        _copy_attributes(source_shape, shape, (
            "nameJp", "nameEn", "shapeType", "physicsMode", "mass",
            "linearDamping", "angularDamping", "restitution", "friction",
            "collisionGroup", "collisionMask", "relatedBoneIndex",
            "shapeSizeX", "shapeSizeY", "shapeSizeZ",
        ))
        set_collider_authoring_pose(
            transform,
            shape,
            get_vector(source_shape, "position"),
            maya_angle_to_radians(get_vector(source_shape, "rotation")),
        )
        if _copy_connection(source_shape, shape, "relatedBone"):
            connect_collider_authoring_follow(transform, shape)
        invalidate_physics_cache(model_root)
    logger.info("Duplicated rigid body '%s' from '%s'", transform, source_shape)
    return read_rigid_body(model_root, transform)


def delete_rigid_body(model_root: str, body: MmdRigidBodySpec) -> None:
    """Delete a rigid body and detach the joints that used it."""
    transform, _shape = _require_item(model_root, body.maya_node, _RIGID_BODY, "related_bone_node")
    with undo_chunk_or_revert(cmds, "MMD Physics Delete"):
        # The index is cleared too, or a new rigid body with that index would take over the joint.
        bodies = lru_cache(maxsize=None)(lambda: _rigid_bodies_by_index(model_root))
        for _joint, joint_shape in _find_items(model_root, _JOINT):
            for attr in ("rigidBodyA", "rigidBodyB"):
                if _read_binding(joint_shape, attr, bodies) == transform:
                    _set_binding(joint_shape, attr, f"{attr}Index", "", -1)
        cmds.delete(transform)
        invalidate_physics_cache(model_root)


# -- Joints --


def read_physics_joints(model_root: str) -> tuple[MmdPhysicsJointSpec, ...]:
    """Return the model's physics joints in PMX order."""
    bodies = lru_cache(maxsize=None)(lambda: _rigid_bodies_by_index(model_root))
    return tuple(_read_joint(*pair, bodies) for pair in _find_items(model_root, _JOINT))


def read_joint(model_root: str, node: str) -> MmdPhysicsJointSpec:
    """Return one physics joint from its transform."""
    return _read_joint(node, _shape_of(node, _JOINT), lambda: _rigid_bodies_by_index(model_root))


def update_physics_joint(model_root: str, joint: MmdPhysicsJointSpec) -> MmdPhysicsJointSpec:
    """Write the values of ``joint`` to its node and return the saved joint.

    ``index`` is not written. Raises ``PhysicsFormValidationError`` (a
    ``ValueError``) when a value is invalid, ``joint_type`` is not 0 or a node
    belongs to another model.
    """
    transform, shape = _require_item(model_root, joint.maya_node, _JOINT, "rigid_body_a_node")
    joint = parse_joint_form(asdict(joint))
    if joint.joint_type != 0:
        raise PhysicsFormValidationError("joint_type", "physics_validation_joint_type_live_unsupported")
    body_a, index_a = _require_rigid_body(model_root, joint.rigid_body_a_node, "rigid_body_a_node")
    body_b, index_b = _require_rigid_body(model_root, joint.rigid_body_b_node, "rigid_body_b_node")
    with undo_chunk_or_revert(cmds, "MMD Physics Edit"):
        cmds.setAttr(f"{shape}.nameJp", joint.name, type="string")
        cmds.setAttr(f"{shape}.nameEn", joint.name_english, type="string")
        cmds.setAttr(f"{shape}.jointType", joint.joint_type)
        _set_binding(shape, "rigidBodyA", "rigidBodyAIndex", body_a, index_a)
        _set_binding(shape, "rigidBodyB", "rigidBodyBIndex", body_b, index_b)
        cmds.setAttr(f"{shape}.position", *joint.pmx_position, type="double3")
        _set_degrees(shape, "rotation", joint.pmx_rotation_degrees)
        cmds.setAttr(f"{transform}.translate", *mmd_point_to_maya(joint.pmx_position), type="double3")
        _set_vector(shape, "translationLimitMin", joint.translation_limit_min)
        _set_vector(shape, "translationLimitMax", joint.translation_limit_max)
        _set_vector(shape, "springTranslation", joint.spring_translation)
        _set_vector(shape, "springRotation", joint.spring_rotation)
        _set_degrees(shape, "rotationLimitMin", joint.rotation_limit_min_degrees)
        _set_degrees(shape, "rotationLimitMax", joint.rotation_limit_max_degrees)
        invalidate_physics_cache(model_root)
    return read_joint(model_root, transform)


def create_physics_joint(model_root: str) -> MmdPhysicsJointSpec:
    """Create an unattached physics joint at the origin and return it."""
    with undo_chunk_or_revert(cmds, "MMD Physics Create"):
        transform, shape, index = _create_item(model_root, _JOINT, "joint")
        cmds.setAttr(f"{shape}.nameJp", f"ジョイント{index}", type="string")
        cmds.setAttr(f"{shape}.nameEn", f"joint_{index}", type="string")
        invalidate_physics_cache(model_root)
    logger.info("Created joint '%s'", transform)
    return read_joint(model_root, transform)


def duplicate_physics_joint(model_root: str, joint: MmdPhysicsJointSpec) -> MmdPhysicsJointSpec:
    """Copy the scene values of ``joint`` to a new physics joint and return it."""
    _source, source_shape = _require_item(model_root, joint.maya_node, _JOINT, "rigid_body_a_node")
    with undo_chunk_or_revert(cmds, "MMD Physics Duplicate"):
        transform, shape, _index = _create_item(model_root, _JOINT, "joint")
        vectors = (
            "position", "rotation",
            "translationLimitMin", "translationLimitMax",
            "rotationLimitMin", "rotationLimitMax",
            "springTranslation", "springRotation",
        )
        _copy_attributes(source_shape, shape, (
            "nameJp", "nameEn", "jointType", "rigidBodyAIndex", "rigidBodyBIndex",
            *(f"{attr}{axis}" for attr in vectors for axis in "XYZ"),
        ))
        cmds.setAttr(
            f"{transform}.translate", *mmd_point_to_maya(get_vector(shape, "position")), type="double3"
        )
        for attr in ("rigidBodyA", "rigidBodyB"):
            _copy_connection(source_shape, shape, attr)
        invalidate_physics_cache(model_root)
    logger.info("Duplicated joint '%s' from '%s'", transform, source_shape)
    return read_joint(model_root, transform)


def delete_physics_joint(model_root: str, joint: MmdPhysicsJointSpec) -> None:
    """Delete a physics joint."""
    transform, _shape = _require_item(model_root, joint.maya_node, _JOINT, "rigid_body_a_node")
    with undo_chunk_or_revert(cmds, "MMD Physics Delete"):
        cmds.delete(transform)
        invalidate_physics_cache(model_root)


# -- Physics world and solvers --


def is_physics_enabled(model_root: str) -> bool:
    """Return whether the model's physics world is on, or ``False`` when it has none."""
    world = find_physics_world_shape(model_root)
    return bool(world and cmds.getAttr(f"{world}.enable"))


def set_physics_enabled(model_root: str, enabled: bool) -> None:
    """Turn the model's physics world on or off, along with the other models that share it.

    Raises ``ValueError`` when the model has no physics world or solver, and
    ``RuntimeError`` when a solver cannot solve; the previous state is restored.
    """
    world = find_physics_world_shape(model_root)
    solvers = world_solvers(model_root, world)
    if not solvers:
        raise ValueError(f"No physics world for the model: {model_root}")
    with undo_chunk_or_revert(cmds, "MMD Physics Enable"):
        repair_world_settings_version_connections(
            world, solvers_requiring_world_settings_version_repair(model_root, world)
        )
        previous = bool(cmds.getAttr(f"{world}.enable"))
        cmds.setAttr(f"{world}.enable", bool(enabled))
        if not enabled:
            return
        try:
            for solver in solvers:
                if cmds.getAttr(f"{solver}.enable") and not cmds.getAttr(f"{solver}.outSolved"):
                    status = cmds.getAttr(f"{solver}.outStatus")
                    raise RuntimeError(f"Physics did not solve: solver={solver} status={status}")
        except Exception:
            cmds.setAttr(f"{world}.enable", previous)
            raise


def find_physics_world_shape(model_root: Optional[str]) -> Optional[str]:
    """Return the physics world connected to the model's solvers."""
    try:
        for solver in dict.fromkeys(model_physics_solvers(model_root)):
            world_nodes = cmds.listConnections(
                f"{solver}.inWorldSettings", source=True, destination=False
            ) or []
            for world_node in world_nodes:
                if cmds.nodeType(world_node) == "mmdPhysicsWorldShape":
                    shapes = [world_node]
                else:
                    shapes = cmds.listRelatives(
                        world_node, shapes=True, fullPath=True, type="mmdPhysicsWorldShape"
                    ) or []
                if shapes:
                    return (cmds.ls(shapes[0], long=True) or [shapes[0]])[0]
    except Exception:
        logger.debug("Could not find the physics world: %s", model_root, exc_info=True)
    return None


def model_physics_solvers(model_root: Optional[str]) -> list[str]:
    """Return only physics solvers owned by the selected model.

    New scenes keep non-DAG ownership on the model registry.  A missing
    registry means this is an older scene, so retain the explicit
    ``root.message`` fallback.  A malformed registry is fail-closed and
    must not broaden the search to unrelated scene solvers.
    """
    if not model_root or not cmds.objExists(model_root):
        return []
    try:
        registry_members = list_model_registry_members(model_root, REGISTRY_CATEGORY_PHYSICS)
    except Exception:
        logger.debug("Could not validate model physics registry: %s", model_root, exc_info=True)
        return []
    if registry_members is None:
        return cmds.listConnections(
            f"{model_root}.message", source=False, destination=True, type="mmdPhysicsSolver"
        ) or []
    return [
        solver
        for solver in dict.fromkeys(registry_members)
        if cmds.objExists(solver) and cmds.nodeType(solver) == "mmdPhysicsSolver"
    ]


def world_solvers(model_root: Optional[str], world: Optional[str]) -> list[str]:
    """Return the model's own solvers that use ``world``."""
    if not world:
        return []
    try:
        connected = dict.fromkeys(cmds.listConnections(
            f"{world}.message", source=False, destination=True, type="mmdPhysicsSolver"
        ) or [])
        selected = set(model_physics_solvers(model_root))
        return [solver for solver in connected if solver in selected]
    except Exception:
        return []


def solvers_requiring_world_settings_version_repair(
    model_root: Optional[str], world: Optional[str]
) -> list[str]:
    """Return the model's solvers that do not receive the settings version of ``world``."""
    repairs = []
    for solver in world_solvers(model_root, world):
        try:
            source = cmds.connectionInfo(f"{solver}.inWorldSettingsVersion", sourceFromDestination=True)
            if not source:
                repairs.append(solver)
                continue
            source_node, source_attr = source.rsplit(".", 1)
            if source_attr != "outSettingsVersion" or unique_long_name(cmds, source_node) != world:
                repairs.append(solver)
        except Exception:
            continue
    return repairs


def repair_world_settings_version_connections(world: Optional[str], solvers: list[str]) -> None:
    """Connect the settings version of ``world`` to solvers saved by older versions."""
    for solver in solvers:
        cmds.connectAttr(f"{world}.outSettingsVersion", f"{solver}.inWorldSettingsVersion", force=True)


def invalidate_physics_cache(model_root: str) -> None:
    """Make the model's solvers rebuild their world from the current scene values."""
    for solver in dict.fromkeys(model_physics_solvers(model_root)):
        if cmds.attributeQuery("inDescriptorVersion", node=solver, exists=True):
            version = int(cmds.getAttr(f"{solver}.inDescriptorVersion"))
            cmds.setAttr(f"{solver}.inDescriptorVersion", version + 1)
            continue

        # Nodes registered before this input was added need one explicit
        # invalidation so edits also work in an already-open Maya session.
        selection = om.MSelectionList()
        selection.add(solver)
        user_node = om.MFnDependencyNode(selection.getDependNode(0)).userNode()
        user_node._free_handles()
        cmds.dgdirty(solver)


# -- Scene helpers --


def connected_node(shape: str, attr: str) -> str:
    """Resolve an optional message input without rejecting legacy scene nodes."""
    plug = f"{shape}.{attr}"
    try:
        if not cmds.objExists(plug):
            return ""
        connections = cmds.listConnections(plug, source=True, destination=False) or []
    except Exception:
        # Startup list population is capability discovery.  Missing attributes
        # on old or partially generated physics nodes mean "unbound".
        return ""
    return connections[0] if connections else ""


def _find_item_group(model_root, kind):
    physics_group = find_group(model_root, PHYSICS_GROUP)
    return find_group(physics_group, kind[0]) if physics_group else None


def _find_items(model_root, kind):
    return find_shapes(_find_item_group(model_root, kind), kind[1])


def _shape_of(node, kind):
    shapes = cmds.listRelatives(node, shapes=True, fullPath=True, type=kind[1]) or []
    if not shapes:
        raise ValueError(f"Not a {kind[1]} transform: {node}")
    return shapes[0]


def _require_item(model_root, node, kind, field_key):
    """Return the transform and shape of an item that belongs to the model."""
    transform = unique_long_name(cmds, node) if model_root and node else None
    if transform and transform.rsplit("|", 1)[0] == _find_item_group(model_root, kind):
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True, type=kind[1])
        if shapes:
            return transform, shapes[0]
    raise PhysicsFormValidationError(field_key, "physics_validation_binding")


def _require_rigid_body(model_root, node, field_key):
    if not node:
        return "", -1
    transform, shape = _require_item(model_root, node, _RIGID_BODY, field_key)
    return transform, int(get_attr(shape, "pmxIndex", -1))


def _require_bone(model_root, node):
    if not node:
        return "", -1
    bone = unique_long_name(cmds, node)
    root = unique_long_name(cmds, model_root)
    if (
        not bone
        or not bone.startswith(f"{root}|")
        or cmds.nodeType(bone) != "joint"
        or not cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=bone, exists=True)
    ):
        raise PhysicsFormValidationError("related_bone_node", "physics_validation_binding")
    return bone, int(get_attr(bone, ATTR_MMD_BONE_INDEX, -1))


def _bones_by_index(model_root):
    bones = {}
    for node in cmds.listRelatives(model_root, allDescendents=True, fullPath=True, type="joint") or []:
        if cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=node, exists=True):
            bones.setdefault(int(get_attr(node, ATTR_MMD_BONE_INDEX, -1)), node)
    return bones


def _rigid_bodies_by_index(model_root):
    bodies = {}
    for transform, shape in _find_items(model_root, _RIGID_BODY):
        bodies.setdefault(int(get_attr(shape, "pmxIndex", -1)), transform)
    return bodies


def _read_binding(shape, attr, nodes_by_index):
    """Return the bound node; scenes without the message connection only have its PMX index."""
    node = connected_node(shape, attr)
    if node:
        return unique_long_name(cmds, node) or node
    index = int(get_attr(shape, f"{attr}Index", -1))
    return nodes_by_index().get(index, "") if index >= 0 else ""


def _read_rigid_body(transform, shape, bones_by_index):
    return MmdRigidBodySpec(
        name=get_attr(shape, "nameJp", "") or "",
        name_english=get_attr(shape, "nameEn", "") or "",
        shape=int(get_attr(shape, "shapeType", 0)),
        physics_mode=int(get_attr(shape, "physicsMode", 0)),
        related_bone_node=_read_binding(shape, "relatedBone", bones_by_index),
        shape_size=get_vector(shape, "shapeSize"),
        pmx_position=get_vector(shape, "position"),
        pmx_rotation_degrees=_get_degrees(shape, "rotation"),
        collision_group=int(get_attr(shape, "collisionGroup", 0)),
        collision_mask=int(get_attr(shape, "collisionMask", 0)),
        mass=get_attr(shape, "mass", 0.0),
        linear_damping=get_attr(shape, "linearDamping", 0.0),
        angular_damping=get_attr(shape, "angularDamping", 0.0),
        restitution=get_attr(shape, "restitution", 0.0),
        friction=get_attr(shape, "friction", 0.0),
        index=int(get_attr(shape, "pmxIndex", -1)),
        maya_node=unique_long_name(cmds, transform) or transform,
    )


def _read_joint(transform, shape, bodies_by_index):
    return MmdPhysicsJointSpec(
        name=get_attr(shape, "nameJp", "") or "",
        name_english=get_attr(shape, "nameEn", "") or "",
        joint_type=int(get_attr(shape, "jointType", 0)),
        rigid_body_a_node=_read_binding(shape, "rigidBodyA", bodies_by_index),
        rigid_body_b_node=_read_binding(shape, "rigidBodyB", bodies_by_index),
        pmx_position=get_vector(shape, "position"),
        pmx_rotation_degrees=_get_degrees(shape, "rotation"),
        translation_limit_min=get_vector(shape, "translationLimitMin"),
        translation_limit_max=get_vector(shape, "translationLimitMax"),
        rotation_limit_min_degrees=_get_degrees(shape, "rotationLimitMin"),
        rotation_limit_max_degrees=_get_degrees(shape, "rotationLimitMax"),
        spring_translation=get_vector(shape, "springTranslation"),
        spring_rotation=get_vector(shape, "springRotation"),
        index=int(get_attr(shape, "pmxIndex", -1)),
        maya_node=unique_long_name(cmds, transform) or transform,
    )


def _create_item(model_root, kind, prefix):
    """Create an empty item after the last PMX index, with its groups when missing."""
    group_name, node_type = kind
    physics_group = find_group(model_root, PHYSICS_GROUP) or cmds.group(
        empty=True, name=PHYSICS_GROUP, parent=model_root
    )
    group = find_group(physics_group, group_name) or cmds.group(
        empty=True, name=group_name, parent=physics_group
    )
    index = 1 + max(
        (int(get_attr(shape, "pmxIndex", -1)) for _transform, shape in find_shapes(group, node_type)),
        default=-1,
    )
    transform = cmds.createNode("transform", name=f"{prefix}_{index}", parent=group)
    shape = cmds.createNode(node_type, name=f"{prefix}_{index}Shape", parent=transform)
    cmds.setAttr(f"{shape}.pmxIndex", index)
    return transform, shape, index


def _copy_attributes(source, target, attrs):
    for attr in attrs:
        value = get_attr(source, attr)
        if isinstance(value, str):
            cmds.setAttr(f"{target}.{attr}", value, type="string")
        elif value is not None:
            cmds.setAttr(f"{target}.{attr}", value)


def _copy_connection(source, target, attr):
    node = connected_node(source, attr)
    if node:
        cmds.connectAttr(f"{node}.message", f"{target}.{attr}", force=True)
    return node


def _set_binding(shape, message_attr, index_attr, node, index):
    destination = f"{shape}.{message_attr}"
    for source in cmds.listConnections(destination, source=True, destination=False, plugs=True) or []:
        cmds.disconnectAttr(source, destination)
    if node:
        cmds.connectAttr(f"{node}.message", destination)
    cmds.setAttr(f"{shape}.{index_attr}", index)


def _get_degrees(node, attr):
    return tuple(map(math.degrees, maya_angle_to_radians(get_vector(node, attr))))


def _set_degrees(node, attr, degrees):
    _set_vector(node, attr, radians_to_maya_angle(map(math.radians, degrees)))


def _set_vector(node, attr, values):
    for axis, value in zip("XYZ", values):
        cmds.setAttr(f"{node}.{attr}{axis}", value)


def _mark_geometry_draw_dirty(shape):
    """Invalidate VP2 geometry after collider authoring attributes change."""
    try:
        selection = om.MSelectionList()
        selection.add(shape)
        omr.MRenderer.setGeometryDrawDirty(selection.getDependNode(0), False)
    except Exception:
        logger.debug("Could not dirty collider viewport geometry: %s", shape, exc_info=True)

"""Copy, paste, reset and mirror the pose of a model on the current frame."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from uuid import uuid4

from .pose_authoring import (
    TRANSFORM_CHANNELS,
    PoseAuthoringSnapshot,
    resolve_model_pose_plugs,
    resolve_pose_routes,
    resolve_uncontrolled_pose_plugs,
    selected_pose_layer,
    validate_pose_input,
)


class NoPoseTargetError(ValueError):
    """Raised when no given node is a joint or controller that can be posed."""


@dataclass(frozen=True)
class PoseTransform:
    """Local transform plus the owned pre-solver inputs used for pasting."""

    translation: Tuple[float, float, float]
    rotation: Tuple[float, float, float]
    authoring: Optional[PoseAuthoringSnapshot] = None


def copy_pose(
    model_root: Optional[str], nodes: Sequence[str], *, cmds_module: Any = None
) -> Dict[str, PoseTransform]:
    """Read the pose of joints or controllers on the current frame.

    Use joints while the model's joints hold the motion, and controllers while
    the Control Rig does. Other nodes are ignored.

    Args:
        model_root: Full path of the model root, or None for joints without a model.
        nodes: Joints or controllers to read.
        cmds_module: Module to use in place of ``maya.cmds``.

    Returns:
        The pose of each node by its full path. Give it to :func:`paste_pose`.

    Raises:
        NoPoseTargetError: No node can be posed.
        RuntimeError: The inputs of a node cannot be read.
    """
    cmds = _cmds(cmds_module)
    if model_root:
        nodes = _pose_targets(model_root, nodes, _rig_metadata(model_root, cmds), cmds)
    if not nodes:
        raise NoPoseTargetError("No joints or controllers to copy")
    pose = {}
    for node, route in resolve_pose_routes(cmds, nodes, model_root).items():
        values = tuple(float(cmds.getAttr(plug)) for plug in route.plugs)
        if not all(math.isfinite(value) for value in values):
            raise RuntimeError(f"Pose contains non-finite inputs: {node}")
        pose[node] = PoseTransform(
            translation=tuple(cmds.xform(node, query=True, translation=True)),
            rotation=tuple(cmds.xform(node, query=True, rotation=True)),
            authoring=PoseAuthoringSnapshot(route, values),
        )
    return pose


def paste_pose(
    model_root: Optional[str], pose: Mapping[str, PoseTransform], *, cmds_module: Any = None
) -> int:
    """Key a copied pose on the current frame and the selected animation layer.

    The change is one Undo step. If a key cannot be set, nothing changes.

    Args:
        model_root: Full path of the model root given to :func:`copy_pose`.
        pose: Result of :func:`copy_pose`.
        cmds_module: Module to use in place of ``maya.cmds``.

    Returns:
        The number of joints or controllers that were keyed.

    Raises:
        RuntimeError: The pose cannot be keyed, for example because a channel
            or the layer is locked, or Undo is off.
    """
    if not pose:
        return 0
    cmds = _cmds(cmds_module)
    routes = resolve_pose_routes(cmds, list(pose), model_root)
    writes = {}
    for node, transform in pose.items():
        route = routes[node]
        if transform.authoring is not None:
            if route != transform.authoring.route:
                raise RuntimeError(f"Pose ownership or input route changed since Copy: {node}")
            values = transform.authoring.values
        elif route.owner == "DIRECT":
            values = (*transform.translation, *transform.rotation)
        else:
            raise RuntimeError(f"Copy the owned pose again before pasting: {node}")
        if len(values) != len(route.plugs) or not all(math.isfinite(value) for value in values):
            raise RuntimeError(f"Pose inputs are invalid: {node}")
        for plug, value in zip(route.plugs, values):
            validate_pose_input(cmds, plug)
            if plug in writes and writes[plug] != value:
                raise RuntimeError(f"Pose targets disagree on a shared input: {plug}")
            writes[plug] = value
    layer = selected_pose_layer(cmds)
    if layer:
        if cmds.animLayer(layer, query=True, lock=True):
            raise RuntimeError(f"Paste Pose layer is locked: {layer}")
        if cmds.animLayer(layer, query=True, mute=True) or cmds.animLayer(layer, query=True, weight=True) <= 0:
            raise RuntimeError(f"Paste Pose layer is muted or has zero weight: {layer}")
    if not cmds.undoInfo(query=True, state=True):
        raise RuntimeError("Paste Pose requires Undo to be enabled")
    chunk = "Paste Pose " + uuid4().hex
    cmds.undoInfo(openChunk=True, chunkName=chunk)
    try:
        _key_pose(cmds, layer, routes, writes)
    except Exception as exc:
        cmds.undoInfo(closeChunk=True)
        # Empty failed chunks do not enter Maya's queue. Never undo
        # the user's preceding action in that case.
        if cmds.undoInfo(query=True, undoName=True) == chunk:
            try:
                cmds.undo()
            except Exception as rollback_error:
                raise RuntimeError(f"{exc}; Paste Pose rollback failed: {rollback_error}") from exc
        raise
    cmds.undoInfo(closeChunk=True)
    return len(pose)


def reset_pose(model_root: str, nodes: Optional[Sequence[str]] = None, *, cmds_module: Any = None) -> int:
    """Return joints or controllers to the rest pose without setting keys.

    Channels without keys keep the rest value, and Undo restores them in one
    step. Channels with keys follow their animation again when the time changes.
    Resetting the whole model leaves out joints that physics moves.

    Args:
        model_root: Full path of the model root.
        nodes: Joints or controllers to reset, or None for the whole model.
            Nodes that cannot be posed are ignored.
        cmds_module: Module to use in place of ``maya.cmds``.

    Returns:
        The number of joints or controllers that changed.

    Raises:
        NoPoseTargetError: No node can be posed.
        RuntimeError: A channel cannot be reset. Nothing changes.
    """
    from ..adapters.maya_cmds_adapter import MayaCmdsAdapter
    from .rest_pose_transaction import ResetPoseTransaction

    cmds = _cmds(cmds_module)
    model_uuid = _model_uuid(model_root, cmds)
    metadata = _rig_metadata(model_root, cmds)
    targets = _pose_targets(model_root, nodes, metadata, cmds)
    if not targets:
        raise NoPoseTargetError("No joints or controllers to reset")
    plugs = resolve_model_pose_plugs(model_root, targets, cmds, skip_driven=nodes is None)
    if plugs is not None:
        targets = list(plugs)
        translations = _bind_translations(targets)
    else:
        # Controllers are authored relative to their ZERO groups. A bound
        # joint's bind translation is in a different local basis and must
        # never be applied to its controller.
        translations = {target: (0.0, 0.0, 0.0) for target in targets}
        if nodes is None:
            # A whole-model reset also covers joints without a controller.
            uncontrolled = resolve_uncontrolled_pose_plugs(model_root, cmds)
            plugs = {target: tuple(f"{target}.{channel}" for channel in TRANSFORM_CHANNELS) for target in targets}
            plugs.update(uncontrolled)
            translations.update(_bind_translations(uncontrolled))
            targets.extend(uncontrolled)
    return ResetPoseTransaction(
        MayaCmdsAdapter(cmds),
        model_root=model_root,
        model_uuid=model_uuid,
        targets=targets,
        bind_translations=translations,
        authored_plugs_by_target=plugs,
        scope_roots=_scope_roots(model_root, metadata, cmds),
    ).apply()


def mirror_pose(model_root: str, nodes: Sequence[str], *, cmds_module: Any = None) -> int:
    """Copy the pose of joints or controllers to the opposite side, mirrored.

    Channels that already have keys are keyed on the current frame. The change
    is one Undo step.

    Args:
        model_root: Full path of the model root.
        nodes: Joints or controllers to mirror. Each needs a left or right
            counterpart.
        cmds_module: Module to use in place of ``maya.cmds``.

    Returns:
        The number of joints or controllers that were mirrored.

    Raises:
        ValueError: A node cannot be posed or has no counterpart.
        RuntimeError: The opposite side cannot be changed. Nothing changes.
    """
    from ..adapters.maya_cmds_adapter import MayaCmdsAdapter
    from .mirror_actions import MirrorPoseTransaction, resolve_mirror_mappings

    cmds = _cmds(cmds_module)
    model_uuid = _model_uuid(model_root, cmds)
    metadata = _rig_metadata(model_root, cmds)
    return MirrorPoseTransaction(
        MayaCmdsAdapter(cmds),
        model_root=model_root,
        model_uuid=model_uuid,
        mappings=resolve_mirror_mappings(model_root, nodes, metadata, cmds),
        scope_roots=_scope_roots(model_root, metadata, cmds),
    ).apply()


def _cmds(cmds_module):
    if cmds_module is None:
        from maya import cmds

        return cmds
    return cmds_module


def _model_uuid(model_root, cmds) -> str:
    uuids = cmds.ls(model_root, uuid=True) if model_root else []
    if len(uuids) != 1:
        raise ValueError(f"MMD model not found: {model_root}")
    return str(uuids[0])


def _rig_metadata(model_root, cmds) -> Dict[str, Any]:
    """Read the Control Rig metadata with an explicit motion owner."""
    from .mmd_control_rig_builder import read_mmd_control_rig_metadata

    metadata = dict(read_mmd_control_rig_metadata(model_root, cmds_module=cmds) or {})
    metadata["owner"] = str(metadata.get("owner") or "MMD_OWNED")
    if metadata["owner"] not in {"MMD_OWNED", "CONTROL_OWNED"}:
        raise RuntimeError(f"unsupported MMD Control Rig owner: {metadata['owner']}")
    return metadata


def _pose_targets(model_root, nodes, metadata, cmds) -> List[str]:
    """Return the full paths of the given or all nodes that hold the model's pose."""
    if metadata["owner"] == "MMD_OWNED":
        targets = cmds.listRelatives(model_root, allDescendents=True, type="joint", fullPath=True) or []
    else:
        # Exact UUIDs cover controllers outside the model DAG and never reach
        # a same-named controller of another model.
        from .mmd_control_rig_builder import resolve_mmd_control_rig_binding_joint

        targets = []
        for role, control_uuid in (metadata.get("controls") or {}).items():
            binding = (metadata.get("bindings") or {}).get(role)
            paths = cmds.ls(control_uuid, long=True) or []
            if binding and len(paths) == 1 and resolve_mmd_control_rig_binding_joint(cmds, binding):
                targets.append(str(paths[0]))
    if nodes is not None:
        valid = set(targets)
        targets = [path for node in nodes for path in cmds.ls(node, long=True) or [] if path in valid]
    return list(dict.fromkeys(targets))


def _scope_roots(model_root, metadata, cmds) -> Tuple[str, ...]:
    """Include the detached Control Rig group when it is outside the DAG."""
    group_uuid = metadata.get("controlGroupUuid")
    return (model_root, *((cmds.ls(group_uuid, long=True) or []) if group_uuid else ()))


def _bind_translations(joints) -> Dict[str, Tuple[float, float, float]]:
    """Read the rest translations of the joints that carry one."""
    from ..converters.vmd_import_state import has_bind_translate, resolve_bind_translate

    return {joint: resolve_bind_translate(joint) for joint in joints if has_bind_translate(joint)}


def _key_pose(cmds, layer, routes, writes) -> None:
    """Key every input on one layer and check that the pose is reproduced."""
    frame = cmds.currentTime(query=True)
    if layer and layer != cmds.animLayer(query=True, root=True):
        if cmds.animLayer(layer, query=True, override=True):
            _release_ik_override_outputs(cmds, layer, routes)
        for plug in writes:
            cmds.animLayer(layer, edit=True, attribute=plug)
    for plug, value in writes.items():
        kwargs = {"time": frame, "value": value}
        if layer:
            kwargs["animLayer"] = layer
        # With no animLayer nodes, ordinary Maya keying is the Base route.
        if not cmds.setKeyframe(plug, **kwargs):
            raise RuntimeError(f"Paste Pose did not create a key: {plug}")
    # A setKeyframe success can still be hidden by a higher Override.
    cmds.dgdirty(list(writes))
    cmds.currentTime(frame, edit=True, update=True)
    for plug, value in writes.items():
        if not math.isclose(float(cmds.getAttr(plug)), value, rel_tol=1e-6, abs_tol=1e-5):
            raise RuntimeError(f"Paste Pose could not reproduce the copied input on this layer: {plug}")


def _release_ik_override_outputs(cmds, layer, routes):
    """Keep an empty joint override from masking the newly keyed IK input."""
    for joint, route in routes.items():
        inputs = [plug for p in route.plugs for plug in (p, *(cmds.listConnections(
            p, source=False, destination=True, plugs=True, skipConversionNodes=True) or []))]
        if route.owner != "MMD_OWNED" or not any(".inputRotate[" in plug for plug in inputs):
            continue
        outputs = [f"{joint}.rotate{axis}" for axis in "XYZ"]
        members = []
        for plug in outputs:
            target = cmds.animLayer(layer, query=True, layeredPlug=plug)
            if not target:
                continue
            if cmds.connectionInfo(target, isDestination=True):
                raise RuntimeError(f"Paste Pose cannot replace an animated IK output: {plug}")
            members.append(plug)
        if not members:
            continue
        before = cmds.getAttr(joint + ".rotate")[0]
        for plug in members:
            cmds.animLayer(layer, edit=True, removeAttribute=plug)
        after = cmds.getAttr(joint + ".rotate")[0]
        if any(abs(a - b) > 1e-5 for a, b in zip(before, after)):
            raise RuntimeError(f"Paste Pose cannot replace a manual IK override: {joint}")

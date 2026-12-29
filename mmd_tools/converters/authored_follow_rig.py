"""Rotation grants for models created from Maya authoring templates."""

import maya.cmds as cmds

from ..core.mmd_control_rig_anim_layers import anim_layer_base_plug
from ..core.native_layer_routes import source_joint_destinations
from ..core.pmx_data.bone import PmxBoneFlag
from .rig_converter import RigConverter
from .vmd_runtime_rig_helper import _ls_mmd_append_nodes
from .vmd_unrigged_bone_frames import collect_unrigged_appends

_MARKER = "mmd_authored_follow"


def build_authored_follow_rig(root: str) -> list[str]:
    """Build only the rotation grants, leaving the legs available for FK."""
    if "mmdAppend" not in cmds.allNodeTypes():
        cmds.warning("mmdAppend is unavailable. The model will be created without rotation follow.")
        return []

    remove_authored_follow_rig(root)
    joints = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or []
    indices = {joint: index for index, joint in enumerate(joints)}
    grants = [
        {
            "targetBoneIndex": indices[target],
            "sourceBoneIndex": indices[source],
            "ratio": ratio,
            "affectRotation": True,
            "affectTranslation": False,
            "local": bool(flags & PmxBoneFlag.LOCAL),
        }
        for target, (source, ratio, flags) in collect_unrigged_appends(joints).items()
        if flags & PmxBoneFlag.GRANT_PARENT_ROTATE
    ]
    rig = RigConverter()
    accepted = rig._drop_cycle_closing_grants(
        grants,
        target_index=lambda grant: grant["targetBoneIndex"],
        source_index=lambda grant: grant["sourceBoneIndex"],
        bone_name=lambda grant: joints[grant["targetBoneIndex"]],
    )
    ordered = rig._resolve_grant_dependencies_from_manifest(accepted)
    # RigConverter redirects incoming curves but does not copy unconnected values.
    rotations = [cmds.getAttr(f"{joints[g['targetBoneIndex']]}.rotate")[0] for g in ordered]
    nodes = rig._create_append_nodes_from_manifest(None, joints, accepted_grants=ordered)
    if len(nodes) != len(ordered):
        raise RuntimeError("Failed to create all authored rotation grants")
    for node, rotation in zip(nodes, rotations):
        for axis, value in zip("XYZ", rotation):
            base = f"{node}.baseRotate{axis}"
            if value and not cmds.connectionInfo(base, isDestination=True):
                cmds.setAttr(base, value)
        cmds.addAttr(node, longName=_MARKER, attributeType="bool")
        cmds.setAttr(f"{node}.{_MARKER}", True)
    return nodes


def _restore_rotation(node: str, joint: str) -> None:
    destinations = {axis: anim_layer_base_plug(cmds, f"{joint}.rotate{axis}") for axis in "XYZ"}
    base = f"{node}.baseRotate"
    # Maya also reports a compound source when querying its child axes.
    if cmds.connectionInfo(base, isExactDestination=True):
        source = cmds.connectionInfo(base, sourceFromDestination=True)
        for axis, plug in destinations.items():
            cmds.disconnectAttr(f"{node}.outputRotate{axis}", plug)
        cmds.connectAttr(source, destinations["X"].removesuffix("X"))
        return

    for axis, plug in destinations.items():
        source = cmds.connectionInfo(base + axis, sourceFromDestination=True)
        cmds.disconnectAttr(f"{node}.outputRotate{axis}", plug)
        if source:
            cmds.connectAttr(source, plug)
        else:
            cmds.setAttr(plug, cmds.getAttr(base + axis))


def remove_authored_follow_rig(root: str) -> int:
    """Restore each target's own rotation before deleting its authored grant."""
    nodes = [
        node
        for node in _ls_mmd_append_nodes()
        if cmds.attributeQuery(_MARKER, node=node, exists=True) and cmds.getAttr(f"{node}.{_MARKER}")
    ]
    if not nodes:
        return 0

    joints = set(cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or [])
    removed = 0
    for node in nodes:
        targets = source_joint_destinations(f"{node}.outputRotate", "rotate")
        if not targets or not joints.issuperset(targets):
            continue
        for joint in targets:
            _restore_rotation(node, joint)
        cmds.delete(node)
        removed += 1
    return removed

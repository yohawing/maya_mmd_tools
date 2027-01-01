"""Carry edited IK and grant values of a bone to the rig nodes that are already in the scene."""

import json
import math
from typing import List, Optional, Tuple

import maya.cmds as cmds

from ..core.constants import ATTR_MMD_BONE_INDEX
from ..core.model_spec import MmdBoneSpec
from ..core.pmx_data.bone import PmxBoneFlag
from .vmd_append_decomposition import collect_append_info
from .vmd_runtime_rig_helper import MMD_APPEND_NODE_TYPES, MMD_CCD_IK_NODE_TYPES

Edits = List[Tuple[str, object]]


def _same(left, right) -> bool:
    return math.isclose(left, right, rel_tol=1.0e-6, abs_tol=1.0e-6)


def _bone_index(joint) -> Optional[int]:
    if not joint or not cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=joint, exists=True):
        return None
    return cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_INDEX}")


def _slot_bone_index(solver: str, slot: int) -> Optional[int]:
    joints = cmds.listConnections(f"{solver}.inputTranslate[{slot}]", source=True, destination=False, type="joint")
    return _bone_index(joints[0]) if joints else None


def _model_has_rig(root: str, node_types) -> bool:
    joints = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or []
    return any(cmds.listConnections(joints, type=node_type) for node_type in node_types) if joints else False


def _ik_edits(root: str, bone: MmdBoneSpec) -> Optional[Edits]:
    solver, chain = None, {}
    for node_type in MMD_CCD_IK_NODE_TYPES:
        for node in set(cmds.listConnections(bone.maya_node, source=False, destination=True, type=node_type) or []):
            data = json.loads(cmds.getAttr(f"{node}.chainJson") or "{}")
            if _slot_bone_index(node, data.get("controllerBoneSlot", -1)) == bone.index:
                solver, chain = node, data
    is_ik = bool(bone.flags & PmxBoneFlag.IK)
    if solver is None:
        return None if is_ik and _model_has_rig(root, MMD_CCD_IK_NODE_TYPES) else []
    links = chain["links"]
    if (
        not is_ik
        or _slot_bone_index(solver, chain["targetBoneSlot"]) != bone.ik_target_index
        or [_slot_bone_index(solver, link["bone_slot"]) for link in links] != [link["bone"] for link in bone.ik_links]
    ):
        return None

    changed = False
    if chain["iterationCount"] != bone.ik_loop_count:
        chain["iterationCount"], changed = bone.ik_loop_count, True
    if bone.ik_limit_radians is not None and not _same(chain["limitAngle"], bone.ik_limit_radians):
        chain["limitAngle"], changed = bone.ik_limit_radians, True
    for link, edited in zip(links, bone.ik_links):
        enabled = bool(edited.get("limit_enabled"))
        limits = {
            "angle_limit_min": list(edited["lower_limit"]) if enabled else [0.0] * 3,
            "angle_limit_max": list(edited["upper_limit"]) if enabled else [0.0] * 3,
        }
        if bool(link["has_angle_limit"]) != enabled or (
            enabled and not all(_same(a, b) for key in limits for a, b in zip(link[key], limits[key]))
        ):
            link.update(limits, has_angle_limit=enabled)
            changed = True
    return [(f"{solver}.chainJson", json.dumps(chain))] if changed else []


def _grant_edits(root: str, bone: MmdBoneSpec) -> Optional[Edits]:
    rotate = bool(bone.flags & PmxBoneFlag.GRANT_PARENT_ROTATE)
    translate = bool(bone.flags & PmxBoneFlag.GRANT_PARENT_MOVE)
    append = collect_append_info().get(bone.maya_node)
    if append is None:
        return None if (rotate or translate) and _model_has_rig(root, MMD_APPEND_NODE_TYPES) else []
    if (
        (bool(append["affect_rotation"]), append["affect_translation"]) != (rotate, translate)
        or append["local_append"] != bool(bone.flags & PmxBoneFlag.LOCAL)
        or _bone_index(append["source_joint"]) != bone.grant_parent_index
    ):
        return None
    if _same(append["ratio"], bone.grant_ratio):
        return []
    plug = f"{append['node']}.ratio"
    return [(plug, bone.grant_ratio)] if cmds.getAttr(plug, settable=True) else None


def live_rig_matches(root: str, bone: MmdBoneSpec) -> bool:
    """Return whether the scene's rig uses this bone's IK and grant settings.

    A model without that kind of rig has nothing to update and matches.
    """
    return _ik_edits(root, bone) == [] and _grant_edits(root, bone) == []


def update_live_rig(root: str, bone: MmdBoneSpec) -> None:
    """Write IK and grant values into the rig, unless the edit changed which bones it connects."""
    for plug, value in (_ik_edits(root, bone) or []) + (_grant_edits(root, bone) or []):
        if isinstance(value, str):
            cmds.setAttr(plug, value, type="string")
        else:
            cmds.setAttr(plug, value)

"""VPDファイルのインポート機能を提供するモジュール"""

import os
from pathlib import Path
from typing import Union

import maya.cmds as cmds

from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.core.maya_undo import undo_chunk_or_revert
from mmd_tools.control_rig.builder import CONTROL_RIG_CONTROL_OWNED, read_mmd_control_rig_metadata
from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.converters.vpd_converter import VpdConverter
from mmd_tools.converters.vpd_scene_collector import resolve_vpd_input_plugs


def import_vpd(path: Union[str, "os.PathLike[str]"], model_root: str, *, create_keyframe: bool = True) -> int:
    """Apply a VPD pose to a model at the current frame and return the number of bones posed.

    With ``create_keyframe``, channels that the pose changes are keyed on the ``VPD_Pose`` animation layer. On a model
    without motion, the other joints are keyed too and the pose holds on every frame. On a model with motion, the pose
    shows on the current frame only and the rest of the motion stays as it is. Bones that are locked or driven by
    something else are skipped. The import is one undo step.

    Raises:
        MMDImportException: The pose could not be read, no bone of it is in the model, or a Control Rig drives the model.
    """
    path = os.fspath(path)
    if Path(path).suffix.lower() != ".vpd":
        raise MMDImportException(f"Not a VPD pose: {path}")
    if not cmds.objExists(model_root):
        raise MMDImportException(f"Model not found: {model_root}")
    if (read_mmd_control_rig_metadata(model_root) or {}).get("owner") == CONTROL_RIG_CONTROL_OWNED:
        raise MMDImportException(
            "The MMD Control Rig drives this model. Bake and restore it before applying a VPD pose",
            reason_code="vpd_control_rig",
        )
    try:
        pose = parse_mmd_file(path)
    except Exception as exc:
        raise MMDImportException(f"Failed to read VPD file {path}: {exc}") from exc
    with undo_chunk_or_revert(cmds, "Import VPD Pose"):
        try:
            joints = cmds.listRelatives(model_root, allDescendents=True, type="joint", fullPath=True) or []
            converter = VpdConverter()
            count = converter.convert(pose, model_root, create_keyframe=create_keyframe)
            if count and create_keyframe and not converter.has_motion:
                _key_joints(joints, cmds.currentTime(query=True), model_root)
        except Exception as exc:
            raise MMDImportException(f"Failed to apply VPD file {path}: {exc}") from exc
        if not count:
            raise MMDImportException(f"No bone of the pose could be applied to the model: {path}")
    return count


def _key_joints(joints, frame, target_model):
    input_plugs = resolve_vpd_input_plugs(joints, target_model)
    for joint in joints:
        # 移動可能なジョイント（センターなど）の場合は位置もキーフレーム化
        plugs = input_plugs[joint][0 if _is_movable_joint(joint) else 3:]
        for plug in plugs:
            # Keying a solver output would insert a pairBlend that freezes the bone.
            if cmds.getAttr(plug, settable=True):
                cmds.setKeyframe(plug, time=frame)


def _is_movable_joint(joint_name: str) -> bool:
    """移動可能なジョイントかどうかを判定

    Args:
        joint_name (str): ジョイント名

    Returns:
        bool: 移動可能な場合True
    """
    movable_keywords = ["center", "Center", "hip", "Hip", "root", "Root", "master", "Master"]
    joint_base_name = joint_name.split(":")[-1] if ":" in joint_name else joint_name

    for keyword in movable_keywords:
        if keyword in joint_base_name:
            return True

    return False

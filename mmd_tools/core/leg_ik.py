"""Read and switch the leg IK of a model."""

from __future__ import annotations

from contextlib import nullcontext
from typing import Any, Dict, NamedTuple

from .mmd_bone_names import normalize_mmd_bone_name
from .pose import _cmds, _rig_metadata

_FOOT_IK = {"left": ("左足ＩＫ", "left_foot_ik"), "right": ("右足ＩＫ", "right_foot_ik")}
_TOE_IK = {"left": ("左つま先ＩＫ", "left_toe_ik"), "right": ("右つま先ＩＫ", "right_toe_ik")}


class LegIkSwitches(NamedTuple):
    """Switch plugs of the foot and toe IK by side, for the current motion owner."""

    owner: str
    foot: Dict[str, str]
    toe: Dict[str, str]


def inspect_leg_ik(model_root: str, *, cmds_module: Any = None) -> Dict[str, bool]:
    """Read whether the foot IK of each leg is on.

    Args:
        model_root: Full path of the model root.
        cmds_module: Module to use in place of ``maya.cmds``.

    Returns:
        The state by "left" and "right". A side without foot IK is left out.

    Raises:
        RuntimeError: The Control Rig of the model cannot be read.
    """
    cmds = _cmds(cmds_module)
    switches = resolve_leg_ik_switches(model_root, cmds_module=cmds)
    return {side: bool(cmds.getAttr(plug)) for side, plug in switches.foot.items()}


def set_leg_ik_enabled(model_root: str, side: str, enabled: bool, *, cmds_module: Any = None) -> None:
    """Turn the foot and toe IK of one leg on or off as one undo step.

    A switch that already has keys gets a key on the current frame. The other
    switches only change their value.

    Args:
        model_root: Full path of the model root.
        side: "left" or "right".
        enabled: Whether the leg uses IK.
        cmds_module: Module to use in place of ``maya.cmds``.

    Raises:
        ValueError: The model has no IK on this side.
        RuntimeError: The Control Rig cannot be read, or a switch cannot be changed.
    """
    from .mmd_control_rig_ik_common import _transaction

    cmds = _cmds(cmds_module)
    switches = resolve_leg_ik_switches(model_root, cmds_module=cmds)
    plugs = [group[side] for group in (switches.foot, switches.toe) if side in group]
    if not plugs:
        raise ValueError(f"Leg IK not found: {side}")
    undoable = cmds.undoInfo(query=True, state=True)
    with _transaction(cmds, "Toggle Leg IK") if undoable else nullcontext():
        for plug in plugs:
            # A new key alone is not read back until the time changes.
            cmds.setAttr(plug, bool(enabled))
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            if source and cmds.nodeType(source.split(".")[0]) == "animCurveTU":
                if not cmds.setKeyframe(plug, value=bool(enabled), outTangentType="step"):
                    raise RuntimeError(f"Leg IK did not create a key: {plug}")


def resolve_leg_ik_switches(model_root: str, *, cmds_module: Any = None) -> LegIkSwitches:
    """Find the leg IK switches that the current motion owner reads.

    While the Control Rig owns the motion, only the ``ikEnabled`` of its
    controllers counts. The solvers behind it must not get a second writer.
    """
    cmds = _cmds(cmds_module)
    metadata = _rig_metadata(model_root, cmds)
    if metadata["owner"] == "MMD_OWNED":
        from ..converters.vmd_ik_enabled_animation import collect_ik_nodes_by_bone_name

        solvers = {
            normalize_mmd_bone_name(name) or name: node
            for name, node in collect_ik_nodes_by_bone_name(target_model=model_root).items()
        }

        def find(bone_name, _role):
            node = solvers.get(normalize_mmd_bone_name(bone_name) or bone_name)
            return f"{node}.enabled" if node else None

    else:
        from .mmd_control_rig_analyzer import INPUT_IK_CONTROLLER
        from .mmd_control_rig_builder import inspect_mmd_control_rig

        rig = inspect_mmd_control_rig(model_root, cmds_module=cmds)
        controls = rig.controls if rig else {}
        bindings = metadata.get("bindings") or {}

        def find(_bone_name, role):
            control = controls.get(role)
            if not control or (bindings.get(role) or {}).get("inputKind") != INPUT_IK_CONTROLLER:
                return None
            exists = cmds.attributeQuery("ikEnabled", node=control, exists=True)
            return f"{control}.ikEnabled" if exists else None

    foot, toe = (
        {side: plug for side, names in group.items() if (plug := find(*names))}
        for group in (_FOOT_IK, _TOE_IK)
    )
    return LegIkSwitches(metadata["owner"], foot, toe)

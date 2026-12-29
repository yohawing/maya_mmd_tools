"""Bake one FK arm onto the existing MMD CCD controls and their pose references."""

import math

from .exceptions import rig_refusal
from .mmd_control_rig_builder import MmdControlRigBuildError, _write_metadata, read_mmd_control_rig_metadata
from .mmd_control_rig_ik_common import _node, _ref, _transaction, _uuid, resolve_ik_plug
from .mmd_control_rig_rotation_bake import _dense_sample_times


class ArmBakeKeyConflict(MmdControlRigBuildError):
    """The destination already contains keyed IK edits in the bake interval."""


def _edit_metadata(cmds, model_root):
    metadata = read_mmd_control_rig_metadata(model_root, cmds_module=cmds)
    if not metadata or metadata["state"] != "EDIT" or metadata.get("owner") != "CONTROL_OWNED":
        raise rig_refusal(MmdControlRigBuildError("FK to IK bake requires Control Rig EDIT"), "arm_ik_edit_required")
    return metadata


def _model_key_times(cmds, metadata):
    """Include torso and parent motion, including keys between integer frames."""
    from .mmd_control_rig_motion import _resolve_edit_journal

    _, rows, _ = _resolve_edit_journal(cmds, metadata)
    plugs = {row[k] for row in rows for k in ("control", "source", "controlSource") if row.get(k)}
    return cmds.keyframe(sorted(plugs), query=True, timeChange=True) if plugs else []


def _sample_fk(cmds, joints, twists, times):
    """Capture each local rotation before the solver takes over the arm."""
    from maya.api import OpenMaya as om

    shoulder = cmds.listRelatives(joints[0], parent=True, fullPath=True)[0]
    samples = []
    for time in times:
        cmds.currentTime(time, update=True)
        parent, upper, elbow, wrist = [
            om.MMatrix(cmds.xform(node, query=True, worldSpace=True, matrix=True))
            for node in [shoulder] + joints
        ]
        rolls = {uuid: cmds.getAttr(plug) for uuid, plug in twists.items()}
        samples.append((time, rolls, wrist, upper * parent.inverse(), elbow * upper.inverse(), wrist * elbow.inverse()))
    return samples


def key_rotation(cmds, plug, rotation, time):
    """Key XYZ in Maya's angle units without changing the current time."""
    for axis, radians in zip("XYZ", rotation):
        cmds.setKeyframe(plug + axis, time=time, value=math.degrees(radians),
                         inTangentType="linear", outTangentType="linear")


def _twist_references(cmds, metadata, row, side):
    """A moving FK baseline ensures only subsequent IK edits add automatic roll."""
    group = _node(cmds, row["twistVisibilityRef"]["nodeUuid"])
    for reference in row.get("autoTwist", ()):
        if not reference.get("bakedRotation"):
            node = cmds.createNode("transform", parent=group, name=side + "_IK_twistReference")
            uuid = _uuid(cmds, node)
            row["nodes"].append(uuid)
            metadata["nodes"].append({"uuid": uuid, "name": node})
            cmds.connectAttr(node + ".inverseMatrix", resolve_ik_plug(cmds, reference["reference"]))
            reference["bakedRotation"] = _ref(cmds, node + ".rotate")
        # The upper reference reads the direction's own matrix; the wrist
        # reference reads the target relative to the unsolved lower arm.
        upper = reference["matrices"][0]["nodeUuid"] == row["poleUuid"]
        yield resolve_ik_plug(cmds, reference["bakedRotation"]), 1 if upper else 3


def _write_samples(cmds, metadata, row, side, samples):
    from maya.api import OpenMaya as om

    target = _node(cmds, row["targetUuid"])
    rotations = [
        (target + ".rotate", 0),
        (_node(cmds, row["poleUuid"]) + ".rotate", 1),
        (resolve_ik_plug(cmds, row["lowerInputRef"]), 2),
        *_twist_references(cmds, metadata, row, side),
    ]
    # A later IK-to-FK match inserts a key on the sparse FK twist curves.
    # Keep the baked roll independent of that change to their interpolation.
    roll_inputs = {}
    for item in row["inputs"]:
        if "baselineRef" not in item:
            continue
        plug = _node(cmds, item["outputRef"]["nodeUuid"]) + ".inputA"
        if not row.get("bakedSeeds"):
            cmds.disconnectAttr(resolve_ik_plug(cmds, item["baselineRef"]), plug)
        roll_inputs[item["controlRef"]["nodeUuid"]] = plug
    previous = {}
    for time, rolls, *matrices in samples:
        for uuid, plug in roll_inputs.items():
            cmds.setKeyframe(plug, time=time, value=rolls[uuid], inTangentType="linear", outTangentType="linear")
        for axis, value in zip("XYZ", list(matrices[0])[12:15]):
            cmds.setKeyframe(target + ".translate" + axis, time=time, value=value,
                             inTangentType="linear", outTangentType="linear")
        for plug, index in rotations:
            rotation = om.MTransformationMatrix(matrices[index]).rotation()
            if plug in previous:
                rotation = rotation.closestSolution(previous[plug])
            previous[plug] = rotation
            key_rotation(cmds, plug, rotation, time)
    row["bakedSeeds"] = True


def bake_fk_arm(cmds, model_root, side, frame_range):
    """One undo step for the FK samples, IK activation and complete key set."""
    from .mmd_control_rig_arm_ik import _graph_snapshot, enable_arm_ik, inspect_arm_ik, validate_fk_arm_inputs

    metadata = _edit_metadata(cmds, model_root)
    if side not in ("left", "right"):
        raise MmdControlRigBuildError("arm IK side must be left or right")
    roles = [side + suffix for suffix in ("_arm", "_elbow", "_wrist")]
    if not all(role in metadata["controls"] for role in roles):
        raise MmdControlRigBuildError("FK to IK bake requires arm, elbow and wrist controls")
    existing = inspect_arm_ik(model_root, side, cmds_module=cmds)
    if existing["active"]:
        raise rig_refusal(MmdControlRigBuildError("Switch the arm to FK before baking FK to IK"), "arm_bake_fk_required")
    validate_fk_arm_inputs(cmds, metadata, side)
    original = cmds.currentTime(query=True)
    times = _dense_sample_times(_model_key_times(cmds, metadata), frame_range) or [original]
    span = (times[0], times[-1])
    for node in (existing["target"], existing["direction"]):
        if node and cmds.keyframe(node, attribute=["translate", "rotate"], query=True, time=span, keyframeCount=True):
            raise ArmBakeKeyConflict("FK to IK bake would overwrite existing IK keys: " + node)
    joints = [_node(cmds, metadata["bindings"][role]["jointUuid"]) for role in roles]
    twists = {
        uuid: _node(cmds, uuid) + ".rotateZ" for role, uuid in metadata["controls"].items()
        if role in (side + "_arm_twist", side + "_wrist_twist")
    }
    with _transaction(cmds, "Bake FK to Arm IK"):
        try:
            samples = _sample_fk(cmds, joints, twists, times)
            # Sampling leaves time on the final in-range frame. Reusing an
            # inactive IK keys its match here, never on an outside playhead.
            enable_arm_ik(model_root, side, cmds_module=cmds)
            metadata = read_mmd_control_rig_metadata(model_root, cmds_module=cmds)
            row = metadata["armIk"][side]
            _write_samples(cmds, metadata, row, side, samples)
            row["graph"] = _graph_snapshot(cmds, row)
            _write_metadata(cmds, model_root, metadata)
            cmds.select(_node(cmds, row["targetUuid"]), replace=True)
        finally:
            cmds.currentTime(original, update=True)
        result = inspect_arm_ik(model_root, side, cmds_module=cmds)
    return dict(result, frameRange=span, sampleCount=len(times))


def bake_arm_ik_to_fk(model_root, side, *, frame_range, cmds_module):
    """Key the solver's evaluated controller channels before releasing IK."""
    from .mmd_control_rig_arm_ik import disable_arm_ik, resolve_arm_plug, validate_arm_ik
    from .mmd_control_rig_motion import _unlock_fixed_twist_passthroughs, _relock_fixed_twist_passthroughs
    from .mmd_control_rig_range import key_samples

    cmds = cmds_module
    metadata = _edit_metadata(cmds, model_root)
    arm = validate_arm_ik(cmds, metadata, side)
    if not arm["active"]:
        raise rig_refusal(MmdControlRigBuildError("Switch the arm to IK before baking IK to FK"), "arm_bake_ik_required")
    plugs = [resolve_arm_plug(cmds, item["controlRef"]) for item in arm["inputs"]]
    axes = [resolve_arm_plug(cmds, item["controlRef"])[:-1] + axis
            for item in arm["inputs"] if "baselineRef" in item for axis in "XY"
            if item.get("baselineAxes")]
    times = _dense_sample_times((_model_key_times(cmds, metadata) or []) + (
        cmds.keyframe([_node(cmds, arm[k]) for k in ("targetUuid", "poleUuid")],
                      query=True, timeChange=True) or []), frame_range)
    samples = {plug: [] for plug in plugs + axes}
    current = cmds.currentTime(query=True)
    with _transaction(cmds, "Bake Arm IK to FK"):
        try:
            for time in times:
                cmds.currentTime(time, update=True)
                for plug, values in samples.items():
                    values.append((time, cmds.getAttr(plug)))
            disable_arm_ik(model_root, side, match_fk=False, select_wrist=True, cmds_module=cmds)
            locked = _unlock_fixed_twist_passthroughs(cmds, axes)
            try:
                key_samples(cmds, samples)
            finally:
                _relock_fixed_twist_passthroughs(cmds, locked)
        finally:
            cmds.currentTime(current, update=True)

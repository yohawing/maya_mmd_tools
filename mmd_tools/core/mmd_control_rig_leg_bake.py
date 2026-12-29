"""Dense pose matching for the existing MMD leg and toe CCD chains."""

import json
import math

from .exceptions import rig_refusal
from .mmd_control_rig_anim_layers import layer_drives
from .mmd_control_rig_arm_bake import ArmBakeKeyConflict, _edit_metadata, _model_key_times
from .mmd_control_rig_basis import matrix_from_quaternion
from .mmd_control_rig_builder import MmdControlRigBuildError
from .mmd_control_rig_ik_common import _node, _transaction
from .mmd_control_rig_range import _split_time_curve
from .mmd_control_rig_rotation_bake import _dense_sample_times


def _roles(metadata, side, cmds):
    controls = metadata["controls"]
    return {name: _node(cmds, controls[side + "_" + name])
            for name in ("leg", "knee", "foot_ik", "toe_ik")}


def _switches(controls):
    return [controls[key] + ".ikEnabled" for key in ("foot_ik", "toe_ik")]


def leg_bake_sides(metadata, cmds_module, *, to_ik=True):
    """Return the sides with both leg and toe solvers available in the source mode."""
    if not metadata or metadata.get("state") != "EDIT" or metadata.get("owner") != "CONTROL_OWNED":
        return set()
    sides = set()
    for side in ("left", "right"):
        try:
            controls = _roles(metadata, side, cmds_module)
            if all(bool(cmds_module.getAttr(plug)) != to_ik for plug in _switches(controls)):
                sides.add(side)
        except (KeyError, RuntimeError, ValueError):
            continue
    return sides


def _chain(cmds, binding):
    """Resolve the actual target joint from the owned solver, including unlabelled toes."""
    solvers = binding.get("ikSolverUuids", ())
    if len(solvers) != 1:
        raise MmdControlRigBuildError("Leg bake requires a single owned MMD IK solver")
    solver = _node(cmds, solvers[0])
    data = json.loads(cmds.getAttr(solver + ".chainJson"))
    target = solver + ".inputTranslate[%d]" % data["targetBoneSlot"]
    joints = cmds.listConnections(target, source=True, destination=False, type="joint") or []
    if len(joints) != 1:
        raise MmdControlRigBuildError("Missing or ambiguous leg IK target: " + target)
    return solver, data, cmds.ls(joints[0], long=True)[0]


def _targets(cmds, metadata, side, controls, to_ik):
    bindings = metadata["bindings"]
    foot = bindings[side + "_foot_ik"]
    toe = bindings[side + "_toe_ik"]
    _, _, ankle = _chain(cmds, foot)
    solver, data, tip = _chain(cmds, toe)
    if to_ik:
        return [(controls[name] + ".translate", target, _node(cmds, binding["jointUuid"]))
                for name, target, binding in (("foot_ik", ankle, foot), ("toe_ik", tip, toe))]
    from maya.api import OpenMaya as om

    targets = []
    for name in ("leg", "knee"):
        role = side + "_" + name
        basis = om.MMatrix(matrix_from_quaternion(metadata["authoringBases"][role]["quaternion"]))
        targets.append((controls[name] + ".rotate", _node(cmds, bindings[role]["jointUuid"]), basis))
    # The ankle has no separate FK control. Its pre-solver XYZ are the toe link.
    links = data["links"]
    if len(links) != 1:
        raise MmdControlRigBuildError("Leg bake requires a single ankle link for toe IK")
    slot = links[0]["bone_slot"]
    if not cmds.isConnected(ankle + ".translate", solver + ".inputTranslate[%d]" % slot):
        raise MmdControlRigBuildError("Toe IK does not use the leg's ankle")
    from ..converters.vmd_redirected_authoring_proxy import resolve_redirected_authoring_proxy

    prefix = solver + ".inputRotate[%d].inputRotateElement" % slot
    routes, claimed = resolve_redirected_authoring_proxy(ankle)
    if claimed:
        for axis in "XYZ":
            node, attr = routes.get("rotate" + axis, ("", ""))
            if not node or not cmds.isConnected(node + "." + attr, prefix + axis):
                raise MmdControlRigBuildError("Invalid ankle VMD animation route")
        prefix = routes["rotateX"][0] + ".rotate"
    targets.append((prefix, ankle, om.MMatrix()))
    return targets


def _sample_ik(cmds, targets):
    from maya.api import OpenMaya as om

    def position(node):
        return om.MVector(cmds.xform(node, query=True, worldSpace=True, translation=True))

    values = {}
    foot_delta = om.MVector()
    for prefix, target, joint in targets:
        delta = position(target) - position(joint)
        # Moving the foot also moves its toe IK child in world space.
        inherited = foot_delta if joint.startswith(targets[0][2] + "|") else om.MVector()
        local = (delta - inherited) * om.MMatrix(cmds.getAttr(joint + ".parentInverseMatrix[0]"))
        values[prefix] = om.MVector(cmds.getAttr(prefix)[0]) + local
        foot_delta = delta
    return values


def _sample_fk(cmds, targets, previous):
    from maya.api import OpenMaya as om

    values = {}
    for prefix, joint, basis in targets:
        angles = [math.radians(v) for v in cmds.getAttr(joint + ".rotate")[0]]
        local = om.MEulerRotation(*angles, cmds.getAttr(joint + ".rotateOrder")).asMatrix()
        rotation = om.MTransformationMatrix(basis * local * basis.inverse()).rotation()
        if prefix in previous:
            rotation = rotation.closestSolution(previous[prefix])
        previous[prefix] = rotation
        values[prefix] = [math.degrees(v) for v in rotation]
    return values


def _key_switch(cmds, plug, span, enabled):
    source = cmds.connectionInfo(plug, sourceFromDestination=True)
    if not source:
        cmds.setAttr(plug, enabled)
        return
    start, end = span
    curve = source.split(".")[0]
    keys = cmds.keyframe(curve, query=True, timeChange=True) or []
    # Preserve state on both sides even when a VMD only has an initial key.
    for time in (start - 1, end + 1):
        if time not in keys:
            cmds.setKeyframe(curve, time=time, value=cmds.getAttr(plug, time=time), outTangentType="step")
    for time in sorted({start, end, *(t for t in keys if start < t < end)}):
        if time in keys:
            # Direct curve edits invalidate the evaluated switch on Undo too.
            cmds.keyframe(curve, edit=True, time=(time, time), valueChange=float(enabled))
            cmds.keyTangent(curve, edit=True, time=(time, time), outTangentType="step")
        else:
            cmds.setKeyframe(curve, time=time, value=enabled, outTangentType="step")


def _guard_values(cmds, targets, span):
    """Keep an unkeyed knee from inheriting the first or last baked angle."""
    guards = {}
    for time in (span[0] - 1, span[1] + 1):
        cmds.currentTime(time, update=True)
        guards[time] = {}
        for prefix, _, _ in targets:
            for axis in "XYZ":
                plug = prefix + axis
                if not cmds.keyframe(plug, query=True, time=(time, time), keyframeCount=True):
                    guards[time][plug] = cmds.getAttr(plug)
    return guards


def _key_rotation_times(cmds, targets, times, guards):
    # An imported quaternion track can be fed through a VMD easing time
    # curve. Its new dense keys must be evaluated on their authored frames.
    curves = set()
    for prefix, _, _ in targets:
        source = cmds.connectionInfo(prefix + "X", sourceFromDestination=True)
        if source:
            curves.update(cmds.listConnections(source.split(".")[0] + ".input",
                                               source=True, destination=False, type="animCurveTT") or [])
    for curve in curves:
        if not cmds.objExists(curve + ".mmdVmdRotationTimeCurve") or not cmds.getAttr(curve + ".mmdVmdRotationTimeCurve"):
            raise MmdControlRigBuildError("Unknown rotation retime: " + curve)
        _split_time_curve(cmds, curve, guards)
        for time in [*guards, *times]:
            if not cmds.keyframe(curve, query=True, time=(time, time), keyframeCount=True):
                cmds.setKeyframe(curve, time=time, value=time)


def validate_leg_bake_inputs(cmds, metadata, side, to_ik):
    """Resolve and check only the channels written in this direction."""
    if side not in leg_bake_sides(metadata, cmds, to_ik=to_ik):
        raise rig_refusal(MmdControlRigBuildError("Leg and toe must both be in the source mode before baking"), "leg_bake_source_mode")
    controls = _roles(metadata, side, cmds)
    targets = _targets(cmds, metadata, side, controls, to_ik)
    switches = _switches(controls)
    keyed_targets = []
    for plug in switches + [prefix + axis for prefix, _, _ in targets for axis in "XYZ"]:
        source = cmds.connectionInfo(plug, sourceFromDestination=True)
        if cmds.getAttr(plug, lock=True) or (source and not cmds.nodeType(source.split(".")[0]).startswith("animCurveT")):
            reason = "leg_bake_layer" if layer_drives(cmds, plug, source) else "leg_bake_direct_channels"
            raise rig_refusal(MmdControlRigBuildError("Leg bake requires direct animation channels: " + plug), reason)
        if to_ik and plug not in switches and source:
            keyed_targets.append(plug)
    return controls, targets, switches, keyed_targets


def _bake(cmds, root, side, frame_range, to_ik):
    metadata = _edit_metadata(cmds, root)
    controls, targets, switches, keyed_targets = validate_leg_bake_inputs(cmds, metadata, side, to_ik)
    original = cmds.currentTime(query=True)
    times = _dense_sample_times(_model_key_times(cmds, metadata), frame_range) or [original]
    span = times[0], times[-1]
    for plug in keyed_targets:
        if cmds.keyframe(plug, query=True, time=span, keyframeCount=True):
            raise ArmBakeKeyConflict("FK to IK bake would overwrite existing IK keys: " + plug)
    with _transaction(cmds, "Bake Leg FK to IK" if to_ik else "Bake Leg IK to FK"):
        try:
            samples, previous = [], {}
            for time in times:
                cmds.currentTime(time, update=True)
                samples.append(_sample_ik(cmds, targets) if to_ik else _sample_fk(cmds, targets, previous))
            guards = _guard_values(cmds, targets, span) if any(
                cmds.connectionInfo(plug, sourceFromDestination=True) for plug in switches
            ) else {}
            if not to_ik:
                _key_rotation_times(cmds, targets, times, guards)
            for time, channels in guards.items():
                for plug, value in channels.items():
                    keys = cmds.keyframe(plug, query=True, timeChange=True) if to_ik else None
                    if keys and min(keys) < time < max(keys):
                        cmds.setKeyframe(plug, time=time, insert=True)
                    else:
                        cmds.setKeyframe(plug, time=time, value=value)
            for time, values in zip(times, samples):
                for prefix, vector in values.items():
                    for axis, value in zip("XYZ", vector):
                        cmds.setKeyframe(prefix + axis, time=time, value=value,
                                         inTangentType="linear", outTangentType="linear")
            for plug in switches:
                _key_switch(cmds, plug, span, to_ik)
            cmds.select(controls["foot_ik" if to_ik else "leg"], replace=True)
        finally:
            cmds.currentTime(original, update=True)
    return {"active": to_ik, "frameRange": span, "sampleCount": len(times)}


def bake_leg_fk_to_ik(model_root, side, *, frame_range, cmds_module):
    """Match ankle and toe positions onto editable IK translation keys."""
    return _bake(cmds_module, model_root, side, frame_range, True)


def bake_leg_ik_to_fk(model_root, side, *, frame_range, cmds_module):
    """Bake solved leg rotations back onto the FK inputs for the requested range."""
    return _bake(cmds_module, model_root, side, frame_range, False)

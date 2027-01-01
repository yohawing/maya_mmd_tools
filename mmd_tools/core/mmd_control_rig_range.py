"""Explicit interval bakes between the two owned Control Rig representations."""

import math
from typing import Any, Dict, Iterable, Tuple

from .exceptions import rig_refusal
from . import mmd_control_rig_motion as motion
from .humanik_utils import maya_cmds
from .mmd_control_rig_builder import MmdControlRigBuildError, read_mmd_control_rig_metadata, _write_metadata
from .mmd_control_rig_ik_common import _transaction
from .mmd_control_rig_rotation_bake import _dense_sample_times


def _source(cmds, plug):
    return cmds.connectionInfo(plug, sourceFromDestination=True) or None


def _split_time_curve(cmds, curve, guards):
    """Split both boundaries before retiming, even within one VMD segment."""
    keys = cmds.keyframe(curve, query=True, timeChange=True) or []
    edges = []
    for time in guards:
        if time in keys or not keys or not min(keys) < time < max(keys):
            continue
        neighbor = max(t for t in keys if t < time) if time == min(guards) else min(t for t in keys if t > time)
        cmds.setKeyframe(curve, time=time, insert=True)
        value = cmds.keyframe(curve, time=(time, time), query=True, valueChange=True)[0]
        edges.append((time, neighbor, value))

    for time, neighbor, value in edges:
        # The new quaternion key is at 'time', not the old eased coordinate.
        # Scale the outer Bezier's Y handles around its untouched far end.
        cmds.keyframe(curve, time=(time, time), edit=True, valueChange=time)
        if abs(value - neighbor) < 1e-9:
            continue
        scale = (time - neighbor) / (value - neighbor)
        for key, stem in ((min(time, neighbor), "out"), (max(time, neighbor), "in")):
            span = (key, key)
            angle = cmds.keyTangent(curve, time=span, query=True, **{stem + "Angle": True})[0]
            weight = cmds.keyTangent(curve, time=span, query=True, **{stem + "Weight": True})[0]
            x = weight * math.cos(math.radians(angle))
            y = weight * math.sin(math.radians(angle)) * scale
            cmds.keyTangent(curve, time=span, edit=True, lock=False, weightLock=False,
                            **{stem + "TangentType": "fixed", stem + "Angle": math.degrees(math.atan2(y, x)),
                               stem + "Weight": math.hypot(x, y)})


def _layer_curve(cmds, plug):
    """Return the curve keyed on a plug that an animation layer drives."""
    source = _source(cmds, plug)
    if not source or not cmds.nodeType(source.split(".")[0]).startswith("animBlendNode"):
        return None
    return (cmds.keyframe(plug, query=True, name=True) or [None])[0]


def key_samples(cmds, samples):
    """Key scene-time samples. VMD's shared rotation time must map these frames to themselves."""
    time_keys = {}
    for plug, values in samples.items():
        source = _source(cmds, plug)
        if source:
            # Split existing translation splines before adding dense keys.
            # Otherwise Auto tangents can move the whole character outside the span.
            if cmds.nodeType(source.split(".")[0]) == "animCurveTL":
                keys = cmds.keyframe(plug, query=True, timeChange=True) or []
                for edge in (values[0][0] - 1, values[-1][0] + 1):
                    if keys and edge not in keys and min(keys) < edge < max(keys):
                        cmds.setKeyframe(plug, time=edge, insert=True)
            curve = _layer_curve(cmds, plug) or source.split(".")[0]
            clock = _source(cmds, curve + ".input")
            if clock and cmds.nodeType(clock.split(".")[0]) == "animCurveTT":
                curve = clock.split(".")[0]
                if not cmds.objExists(curve + ".mmdVmdRotationTimeCurve") or not cmds.getAttr(curve + ".mmdVmdRotationTimeCurve"):
                    raise MmdControlRigBuildError("Unknown rotation retime: " + curve)
                time_keys.setdefault(curve, []).append(plug)
    for curve, plugs in time_keys.items():
        times = [t for t, _ in samples[plugs[0]]]
        guards = (min(times) - 1, max(times) + 1)
        for plug in plugs:
            for time in guards:
                if not cmds.keyframe(plug, query=True, time=(time, time), keyframeCount=True):
                    samples[plug].append((time, cmds.getAttr(plug, time=time)))
        _split_time_curve(cmds, curve, guards)
        for time in [*guards, *times]:
            if not cmds.keyframe(curve, query=True, time=(time, time), keyframeCount=True):
                cmds.setKeyframe(curve, time=time, value=time)
    # Keying frame by frame is much faster than finishing one curve at a time.
    keys = sorted(((time, plug, value) for plug, values in samples.items() for time, value in values),
                  key=lambda key: key[0])
    curves, layered = {}, []
    for time, plug, value in keys:
        node, attr = plug.split(".", 1)
        if not cmds.setKeyframe(node, attribute=attr, time=time, value=value):
            raise MmdControlRigBuildError("Cannot key " + plug)
        if plug not in curves:
            curve = _layer_curve(cmds, plug)
            curves[plug] = curve if curve and cmds.nodeType(curve) == "animCurveTA" else None
        if curves[plug]:
            layered.append((curves[plug], time, cmds.keyframe(
                curves[plug], query=True, time=(time, time), valueChange=True)[0]))
    # On a layer, keying one axis of linked quaternion curves resets the other two.
    for curve, time, value in layered:
        cmds.keyframe(curve, edit=True, time=(time, time), valueChange=value)


def _read(cmds, plugs, span):
    times = cmds.keyframe(list(plugs), query=True, timeChange=True, time=span) if plugs else []
    grid = _dense_sample_times(times or [], span)
    samples = dict.fromkeys(plugs)
    for plug in samples:
        if samples[plug] is not None:
            continue
        # One evaluation per frame serves all three axes.
        parent = plug[:-1]
        axes = [parent + axis for axis in "XYZ"]
        if parent.endswith((".rotate", ".translate")) and all(axis in samples for axis in axes):
            columns = zip(*(cmds.getAttr(parent, time=t)[0] for t in grid))
            samples.update((axis, list(zip(grid, values))) for axis, values in zip(axes, columns))
        else:
            samples[plug] = [(t, cmds.getAttr(plug, time=t)) for t in grid]
    return samples


def _to_mmd(cmds, root, metadata, span):
    from .mmd_control_rig_arm_bake import bake_arm_ik_to_fk

    if sum(arm["active"] for arm in metadata.get("armIk", {}).values()) > 1:
        motion.validate_active_arms(cmds, metadata)
    for side, arm in metadata.get("armIk", {}).items():
        if arm["active"]:
            bake_arm_ik_to_fk(root, side, frame_range=span, cmds_module=cmds)
    metadata = read_mmd_control_rig_metadata(root, cmds_module=cmds)
    ik, channels, _ = motion._resolve_edit_journal(cmds, metadata)
    rows = ik + channels
    motion._assert_bake_route_supported(cmds, metadata, model_root=root,
                                        target_plugs=[row["target"] for row in rows],
                                        layer_journal=metadata.get("animLayerJournal"))
    sources = {}
    targets = []
    for row in rows:
        if row.get("layerRoute"):
            raise rig_refusal(MmdControlRigBuildError("Merge animation layers before a range bake"), "rig_layer")
        plug = row["control"]
        curve = _source(cmds, plug)
        if curve:
            motion._require_animation_source(cmds, curve, plug)
        sources[plug] = curve
        if curve or row.get("source") or abs(cmds.getAttr(row["target"]) - row["value"]) > 1e-7:
            targets.append(row["target"])
    # A rotated control basis couples XYZ even when only one axis has keys.
    for group in motion._rotation_channel_groups(channels, include_sampled_direct=True,
                                                  include_sampled_passthrough=True):
        if any(row["target"] in targets for row in group):
            targets.extend(row["target"] for row in group if row["target"] not in targets)
    samples = _read(cmds, targets, span)
    # Restore the original destination curves in place, then update only the interval.
    result = motion.restore_mmd_control_rig_attached(root, cmds_module=cmds)
    locked = motion._unlock_fixed_twist_passthroughs(cmds, [
        row["control"] for row in channels if row.get("fixedAxisTwist")])
    try:
        for control, source in sources.items():
            if source and cmds.isConnected(source, control):
                cmds.disconnectAttr(source, control)
    finally:
        motion._relock_fixed_twist_passthroughs(cmds, locked)
    key_samples(cmds, samples)
    representations = result["curveRepresentations"]
    for row in rows:
        target = row["target"]
        motion._record_curve_representation(representations, target, _source(cmds, target),
                                            sources[row["control"]], cmds)
    # A trimmed MMD curve may not include the controller display reference.
    # Reusing its first sample as the next translation origin shifts all old keys.
    baselines = {row["target"]: row["translateBaseline"] for row in channels
                 if row.get("translateBaselineOutput") and sources[row["control"]]}
    for rep in representations:
        if rep["target"] in baselines:
            rep["rangeBaseline"] = baselines[rep["target"]]
    result["state"] = motion.CONTROL_RIG_BAKED
    motion._park_rotation_curves(cmds, result)
    _write_metadata(cmds, root, result)
    return result


def _to_control(cmds, root, metadata, span):
    # Existing detached control curves may predate edits made on the MMD side.
    targets = [motion._resolve_plug_reference(cmds, rep["targetRef"], "MMD channel")
               for rep in metadata.get("curveRepresentations", ()) if rep.get("mmdRef")]
    original = _read(cmds, targets, span)
    baselines = {motion._resolve_plug_reference(cmds, rep["targetRef"], "MMD channel"): rep["rangeBaseline"]
                 for rep in metadata.get("curveRepresentations", ()) if "rangeBaseline" in rep}
    result = motion.activate_mmd_control_rig(root, cmds_module=cmds)
    ik, channels, _ = motion._resolve_edit_journal(cmds, result)
    rows = ik + channels
    if any(row.get("layerRoute") for row in rows):
        raise rig_refusal(MmdControlRigBuildError("Merge animation layers before a range bake"), "rig_layer")
    samples = _read(cmds, [row["control"] for row in rows
                           if row.get("controlSource") and row["target"] not in original], span)
    for row, saved in zip(channels, result["journal"]["channels"]):
        if row["target"] in baselines and row.get("translateBaselineOutput"):
            baseline = baselines[row["target"]]
            node, output = row["translateBaselineOutput"].split(".", 1)
            cmds.setAttr(f"{node}.input3D[1].input3D{output[-1]}", baseline)
            saved["translateBaseline"] = row["translateBaseline"] = baseline
    for rep in result["curveRepresentations"]:
        rep.pop("rangeBaseline", None)
    if baselines:
        _write_metadata(cmds, root, result)
    for row in rows:
        if row["target"] in original:
            baseline = motion._translate_baseline(row) if row.get("translateBaselineOutput") else 0
            samples[row["control"]] = [(t, value - baseline) for t, value in original[row["target"]]]
    # Convert XYZ together using the same reciprocal basis as live EDIT.
    for converter in result.get("rotationConverters", ()):
        control = motion._resolve_uuid(cmds, converter["controlNodeUuid"])
        group = [row for row in channels if row["control"].rsplit(".", 1)[0] == control
                 and row["control"].rsplit(".", 1)[1] in ("rotateX", "rotateY", "rotateZ")]
        group.sort(key=lambda row: row["control"])
        if len(group) != 3 or not all(row["target"] in original for row in group):
            continue
        basis = motion._consistent_rotation_group_basis(group)
        for index, triple in enumerate(zip(*(original[row["target"]] for row in group))):
            values = motion._convert_rotation_values_between_bases(
                cmds, [v for _, v in triple], basis, source_node=group[0]["target"].split(".")[0],
                destination_node=control)
            for row, value in zip(group, values):
                samples[row["control"]][index] = (triple[0][0], value)
    locked = motion._unlock_fixed_twist_passthroughs(cmds, [
        row["control"] for row in channels if row.get("fixedAxisTwist") and row["control"] in samples])
    try:
        key_samples(cmds, samples)
    finally:
        motion._relock_fixed_twist_passthroughs(cmds, locked)
    return result


LIMBS = ("left_arm", "right_arm", "left_leg", "right_leg")


def bake_rig_range(
    model_root: str, *, to_control: bool, frame_range: Tuple[int, int], cmds_module=None
) -> Dict[str, Any]:
    """Move the motion of a frame range between the Control Rig and the model's own controls.

    ``to_control=True`` keys the Control Rig from the model and makes the rig drive the model.
    ``to_control=False`` keys the model's own controls from the rig and lets them drive it.
    """
    from .mmd_time_editor import require_direct_rig_edit

    cmds = cmds_module or maya_cmds()
    root = model_root
    require_direct_rig_edit(root)
    span = motion._normalize_dense_frame_range(frame_range)
    metadata = read_mmd_control_rig_metadata(root, cmds_module=cmds)
    states = ("ATTACHED", "BAKED") if to_control else ("EDIT",)
    if not span or not metadata or metadata["state"] not in states:
        reason = "bake_control_state" if to_control else "bake_mmd_state"
        raise rig_refusal(MmdControlRigBuildError("Invalid rig state or frame range for bake"),
                          reason if span else "bake_range_invalid")
    with _transaction(cmds, "Bake Rig Range"):
        result = (_to_control if to_control else _to_mmd)(cmds, root, metadata, span)
        cmds.currentTime(cmds.currentTime(query=True), update=True)
        return result


def bake_limbs(
    model_root: str, limbs: Iterable[str], *, to_ik: bool, frame_range: Tuple[int, int], cmds_module=None
) -> None:
    """Switch arms and legs between IK and FK over a frame range, keeping the pose of every frame.

    ``limbs`` takes ``"left_arm"``, ``"right_arm"``, ``"left_leg"`` and ``"right_leg"``.
    Arms, and legs whose IK switch is not keyed, change outside the range too. If one limb fails, none is changed.
    """
    from .mmd_control_rig_arm_bake import ArmBakeKeyConflict, _edit_metadata, bake_arm_ik_to_fk
    from .mmd_control_rig_arm_ik import bake_arm_fk_to_ik, validate_arm_ik, validate_fk_arm_inputs
    from .mmd_control_rig_leg_bake import bake_leg_fk_to_ik, bake_leg_ik_to_fk, validate_leg_bake_inputs

    from .mmd_time_editor import require_direct_rig_edit

    cmds = cmds_module or maya_cmds()
    root = model_root
    targets = tuple(limbs)
    if not set(targets) <= set(LIMBS):
        raise ValueError(f"limbs must be chosen from {LIMBS}: {targets}")
    require_direct_rig_edit(root)
    operations = {"arm": bake_arm_fk_to_ik if to_ik else bake_arm_ik_to_fk,
                  "leg": bake_leg_fk_to_ik if to_ik else bake_leg_ik_to_fk}
    with _transaction(cmds, "Bake FK to IK" if to_ik else "Bake IK to FK"):
        # The first limb checks itself before sampling. Later limbs must not force a costly rollback.
        if len(targets) > 1:
            metadata = _edit_metadata(cmds, root)
            for target in targets[1:]:
                side, limb = target.split("_")
                if limb == "leg":
                    validate_leg_bake_inputs(cmds, metadata, side, to_ik)
                elif limb == "arm":
                    arm = metadata.get("armIk", {}).get(side)
                    if arm:
                        validate_arm_ik(cmds, metadata, side)
                    if to_ik and not (arm and arm["active"]):
                        validate_fk_arm_inputs(cmds, metadata, side)
        for target in targets:
            side, limb = target.split("_")
            try:
                operations[limb](root, side, frame_range=frame_range, cmds_module=cmds)
            except ArmBakeKeyConflict as exc:
                exc.target = target
                raise

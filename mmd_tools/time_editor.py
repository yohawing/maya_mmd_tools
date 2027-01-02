"""Import VMD motion normally and move its scene animation into the Time Editor."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
from typing import Any, Dict, Optional, Union

from maya import cmds
from maya.api import OpenMaya as om, OpenMayaAnim as oma

from .core.exceptions import rig_refusal
from .core.logger import get_logger
from .core.vmd_data import VmdData

logger = get_logger(__name__)

_CURVE_TYPES = ("animCurveTA", "animCurveTL", "animCurveTU")
COMPOSITION_NAME = "MMD_Composition"
# Morph-only VMDs (facial, lip sync) play alongside the dance on tracks with this name.
MORPH_TRACK_NAME = "MMD_Morph"
# ``import_vmd`` arguments that a clip import decides itself.
_FIXED_OPTIONS = {
    "model_root", "use_animation_layers", "import_camera_animation", "import_light_animation", "clear_existing_motion",
}


@dataclass(frozen=True)
class TimeEditorClip:
    """A clip that was added to the Time Editor.

    ``clip_id`` is the ID that ``cmds.timeEditorClip`` takes. ``source`` is the node that holds the
    animation, and ``target_count`` the number of attributes it animates.
    """

    clip_id: int
    name: str
    source: str
    track: str
    target_count: int


def clip_options(options: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce ``import_vmd`` arguments to those that ``import_vmd_clip`` takes."""
    return {name: value for name, value in options.items() if name not in _FIXED_OPTIONS}


def _upstream(root, node_type):
    """Find upstream writers for a model's skeleton and meshes, or the MMD camera."""
    if root:
        nodes = (cmds.listRelatives(root, allDescendents=True, type=("joint", "mesh"), fullPath=True)
                 if cmds.objExists(root) else [])
    else:
        cameras = cmds.ls("*.mmd_camera", objectsOnly=True, long=True)
        if not cameras:
            return []
        # The rig root recorded by the camera importer; a user group above it is not the rig.
        roots = (cmds.listConnections(cameras[0] + ".mmd_camera_root_node", source=True, destination=False)
                 if cmds.attributeQuery("mmd_camera_root_node", node=cameras[0], exists=True) else None)
        top = (cmds.ls(roots, long=True) if roots else None) or cmds.listRelatives(
            cameras[0], parent=True, fullPath=True) or [cameras[0]]
        top = top[0]
        nodes = [top] + (cmds.listRelatives(top, allDescendents=True, fullPath=True) or [])
    if not nodes:
        return []
    history = list(set(cmds.listHistory(nodes, pruneDagObjects=False) or []).union(nodes))
    # Maya history can stop at a controller or omit a camera transform's local keys.
    inputs = cmds.listConnections(history, source=True, destination=False, type=node_type) or []
    return set(cmds.ls(history, type=node_type) or []).union(inputs)


def _has_upstream(root, node_type):
    """Skip rig traversal when there are no candidate nodes anywhere in the scene."""
    if not cmds.namespace(query=True, relativeNames=True) and not cmds.ls(type=node_type, head=1):
        return False
    return bool(_upstream(root, node_type))


def is_time_editor_driven(model_root: Optional[str] = None) -> bool:
    """Return whether Time Editor clips drive a model, or the MMD camera without ``model_root``."""
    return _has_upstream(model_root, "timeEditorInterpolator")


def require_direct_rig_edit(root):
    """Rewiring clip-driven controls can silently discard their motion."""
    if is_time_editor_driven(root):
        raise rig_refusal(ValueError(
            "This model is driven by Time Editor clips. "
            "Remove its clips in the Time Editor first, then try again"
        ), "rig_time_editor")


def clip_import_blocker(model_root: Optional[str]) -> Optional[str]:
    """Return why a model cannot get a Time Editor clip, or None when it can."""
    if model_root and _has_upstream(model_root, "animBlendNodeBase"):
        return ("This model's motion is on an animation layer, which a Time Editor clip cannot take. "
                "Delete the layer, or re-import the VMD with Animation Layers turned off, then try again")
    return None


def _clip_name(name, vmd_path):
    """Make an ASCII Maya node name from the given name or the VMD file name."""
    raw = name or Path(str(vmd_path)).stem
    return re.sub(r"[^0-9A-Za-z_]+", "_", raw).strip("_") or "VMD_Motion"


def _follow_track(tracks, plugs):
    """Return (track, end) of the latest-ending clip that animates any of ``plugs``.

    Clips on different tracks that overlap in time are averaged by the Time
    Editor, so a clip sharing channels goes after that clip on the same track
    (overlapping it there crossfades). Morph tracks are skipped so a dance never
    queues behind a facial clip. A muted track still sets the end, but track is
    None so the new clip goes on a fresh track there instead of being hidden.
    Returns (None, None) when nothing is shared.
    """
    # Multiple channels share a node. Resolve its name only within this scene query.
    node_ids = {}

    def plug_key(plug):
        node, _, attr = plug.partition(".")
        if node not in node_ids:
            node_ids[node] = (cmds.ls(node, uuid=True) or [node])[0]
        return node_ids[node], attr

    names = set(plugs)
    keys = None
    overlaps = {}
    best = (None, None)
    for track in cmds.timeEditorTracks(tracks, query=True, allTracksRecursive=True) or []:
        if cmds.timeEditorTracks(track, query=True, trackName=True) == MORPH_TRACK_NAME:
            continue
        muted = cmds.timeEditorTracks(track, query=True, trackMuted=True)
        for clip in cmds.timeEditorTracks(track, query=True, allClips=True) or []:
            source = cmds.timeEditorClip(clip, query=True, animSource=True)
            if not source:
                continue
            if source not in overlaps:
                targets = cmds.timeEditorAnimSource(source, query=True, targets=True) or []
                # Exact names prove overlap. Different DAG paths may still refer to the same node.
                overlaps[source] = not names.isdisjoint(targets)
                if targets and not overlaps[source]:
                    if keys is None:
                        keys = {plug_key(plug) for plug in names}
                    overlaps[source] = not keys.isdisjoint(plug_key(target) for target in targets)
            if not overlaps[source]:
                continue
            end = (cmds.timeEditorClip(clip, query=True, startTime=True)
                   + cmds.timeEditorClip(clip, query=True, duration=True))
            if best[1] is None or end > best[1]:
                best = (None if muted else track, end)
    return best


def _restore_inputs(edges):
    for source, plug in edges:
        if not cmds.isConnected(source, plug):
            cmds.connectAttr(source, plug, force=True)


def _anim_curve(name):
    selection = om.MSelectionList()
    selection.add(name)
    return oma.MFnAnimCurve(selection.getDependNode(0))


def _warp_range(warps):
    """Read only the outer keys of each sorted time curve in Maya's UI units."""
    unit = om.MTime.uiUnit()
    times = []
    for name in warps:
        curve = _anim_curve(name)
        count = curve.numKeys
        if count:
            times.append(curve.input(0).asUnits(unit))
            times.append(curve.input(count - 1).asUnits(unit))
    if not times:
        raise ValueError("The rotation time curves have no keys to bake")
    start = math.floor(min(times))
    return start, max(math.ceil(max(times)), start + 1)


def _bake_curves(plugs, start, end):
    """Sample imported curves in Maya's internal units, sharing rotation time maps."""
    channels = []
    # Revalidate after unlocking the plugs, once per distinct source plug.
    drivers = {}
    for plug in plugs:
        source = cmds.connectionInfo(plug, sourceFromDestination=True)
        curve, _, attr = source.partition(".")
        if attr != "output" or cmds.nodeType(curve) not in _CURVE_TYPES:
            break
        driver = cmds.connectionInfo(curve + ".input", sourceFromDestination=True)
        if driver and driver not in drivers:
            node, _, attr = driver.partition(".")
            kind = cmds.nodeType(node)
            if kind == "animCurveTT" and attr == "output" and not cmds.connectionInfo(
                    node + ".input", isDestination=True):
                drivers[driver] = node
            elif kind == "time" and attr == "outTime":
                drivers[driver] = None
            else:
                break
        channels.append((plug, curve, drivers.get(driver)))

    if len(channels) != len(plugs):
        cmds.bakeResults(plugs, time=(start, end), sampleBy=1, simulation=False,
                         preserveOutsideKeys=False, sparseAnimCurveBake=False, minimizeRotation=False,
                         disableImplicitControl=False)
        return

    times = om.MTimeArray(end - start + 1, om.MTime(0.0, om.MTime.uiUnit()))
    # Reuse references to the array elements when evaluating multiple time maps.
    frames = list(times)
    for frame, time in enumerate(frames, start):
        time.value = float(frame)

    native = getattr(cmds, "mmdVmdBakeWarp", None)
    groups = {}
    for i, (plug, name, warp) in enumerate(channels):
        if warp:
            groups.setdefault(warp, []).append(i)

    def sample_warp(warp):
        curve = _anim_curve(warp)
        # Keep one sample beyond each constant edge, including fractional key times.
        first, stop = 0, len(frames)
        if curve.numKeys and curve.preInfinityType == curve.kConstant:
            first = max(0, bisect_left(frames, curve.input(0)) - 1)
        if curve.numKeys and curve.postInfinityType == curve.kConstant:
            stop = min(stop, bisect_right(frames, curve.input(curve.numKeys - 1)) + 1)
        indices = groups[warp]
        count = stop - first
        if native and count >= 32 and len(frames) <= 1000000 and len(indices) <= 3 and all(
                channels[i][0].endswith((".rotateX", ".rotateY", ".rotateZ")) for i in indices):
            try:
                names = native(start, len(frames), first, stop, warp, *(channels[i][1] for i in indices))
                return first, None, dict(zip(indices, names))
            except RuntimeError:
                pass  # Native failures roll back the temporary curves before returning.
        return first, list(map(curve.evaluate, frames[first:stop])), {}

    def sample_values(curve, first, inputs):
        if curve.numKeys == 1:
            return om.MDoubleArray(len(frames), curve.evaluate(inputs[0]))
        values = list(map(curve.evaluate, inputs))
        tail = len(frames) - first - len(values)
        initial = values[0] if first else None
        if curve.animCurveType == oma.MFnAnimCurve.kAnimCurveTA:
            # Shift each angle by whole turns toward the previous key so linear tangents
            # never sweep the long way round; unlike an Euler filter this keeps every pose.
            pi, tau = math.pi, math.tau
            if first:
                values[0] += 0.0  # Only the first output key keeps a negative zero.
            raw_last = values[-1]
            for i in range(1, len(values)):
                delta = values[i - 1] - values[i]
                values[i] += 0.0 if -pi <= delta <= pi else tau * round(delta / tau)
            # Once the same raw angle produces the same adjusted angle, copy the rest.
            while tail:
                delta = values[-1] - raw_last
                angle = raw_last + (0.0 if -pi <= delta <= pi else tau * round(delta / tau))
                tail -= 1
                values.append(angle)
                if angle == values[-2]:
                    break
        if first:
            values = [initial] + [values[0]] * (first - 1) + values
        if tail:
            values.extend([values[-1]] * tail)
        return om.MDoubleArray(values)

    # Preserve channel order, but release each time map after its last consumer.
    warped = {}
    originals = set()
    replacements = []
    for i, (plug, name, warp) in enumerate(channels):
        if warp and warp not in warped:
            warped[warp] = sample_warp(warp)
        first, inputs, baked_names = warped.get(warp, (0, frames, {}))
        if baked_names:
            baked_name = baked_names[i]
        else:
            curve = _anim_curve(name)
            values = sample_values(curve, first, inputs)
            baked = oma.MFnAnimCurve()
            baked.create(curve.animCurveType)
            baked.addKeys(times, values, baked.kTangentLinear, baked.kTangentLinear)
            baked_name = baked.name()
        if warp and groups[warp][-1] == i:
            del warped[warp]
        replacements.append((baked_name, plug))
        originals.add(name)
    # Quaternion rotation curves depend on their siblings while being sampled.
    for name, plug in replacements:
        cmds.connectAttr(name + ".output", plug, force=True)
    cmds.delete(list(originals.union(groups)))


def _target_plug(name):
    """Resolve a clip target against the current graph before changing its connections."""
    selection = om.MSelectionList()
    selection.add(name)
    return selection.getPlug(0)


def _curve_drivers(curves):
    """Read only the time inputs. Maya can return an alias instead of '.input'."""
    if not curves:
        return {}
    pairs = cmds.listConnections([curve + ".input" for curve in curves], source=True, destination=False,
                                 connections=True, plugs=True) or []
    return {plug.partition(".")[0]: source.partition(".")[0]
            for plug, source in zip(pairs[::2], pairs[1::2])}


def _scene_source(root, name):
    """Keep ordinary scene curves and sample only VMD time-warped channels.

    Locked target plugs (e.g. Control Rig twist axes) are unlocked so their
    curves can be swapped. They stay unlocked: Maya crashes when a clip that
    drives a locked attribute is removed.
    """
    curves = _upstream(root, "animCurve")
    if curves:
        curves = cmds.ls(list(curves), exactType=_CURVE_TYPES) or []
    drivers = _curve_drivers(curves)
    plugs = []
    warped = []
    warps = set()
    target_types = {}
    for curve in sorted(curves):
        driver = drivers.get(curve)
        warp = None
        if driver in warps:
            warp = driver
        elif driver:
            kind = cmds.nodeType(driver)
            if kind == "animCurveTT" and not cmds.connectionInfo(driver + ".input", isDestination=True):
                warp = driver
            elif kind != "time":
                continue
        for plug in cmds.connectionInfo(curve + ".output", destinationFromSource=True) or []:
            node = plug.partition(".")[0]
            if node not in target_types:
                target_types[node] = cmds.nodeType(node)
            kind = target_types[node]
            if kind == "timeEditorAnimSource":
                continue
            if kind.startswith("animBlendNode") or kind in ("pairBlend", "blendWeighted", "unitConversion"):
                raise ValueError("The motion is on an animation layer or blend node, which a Time Editor clip "
                                 "cannot take; re-import the VMD with Animation Layers turned off (" + plug + ")")
            plugs.append(plug)
            if warp:
                warped.append(plug)
                warps.add(warp)
    if not plugs:
        if root:
            raise ValueError("%s has no scene animation to convert. Import a VMD normally first, "
                             "or use Import VMD as Clip... instead" % root.rsplit("|", 1)[-1])
        raise ValueError("Nothing was selected, so the MMD camera was used, but it has no scene animation. "
                         "Select a model to convert its animation")
    for plug in plugs:
        target = _target_plug(plug)
        # bakeResults and Time Editor sources skip non-keyable attributes (e.g. camera orthographicWidth).
        if not target.isKeyable:
            cmds.setAttr(plug, keyable=True)
        if target.isLocked:
            cmds.setAttr(plug, lock=False)
    if warped:
        _bake_curves(warped, *_warp_range(warps))
    source = cmds.timeEditorAnimSource(name + "_Source", attribute=plugs, removeSceneAnimation=True)
    return source, plugs


def _tracks_node():
    """Return the active composition's tracks node, creating MMD_Composition when none exists."""
    if cmds.timeEditorComposition(query=True, allCompositions=True):
        tracks = cmds.timeEditorComposition(query=True, active=True)
        if tracks:
            return tracks
    composition = cmds.timeEditorComposition(COMPOSITION_NAME, createTrack=False)
    return cmds.timeEditorComposition(composition, query=True, tracksNode=True)


def _place_clip(source, plugs, name, start, morph_only=False):
    """Append to the last track sharing channels or create an independent track.

    A morph-only clip always gets its own morph track starting at its first key,
    so facial and lip motion play alongside the dance instead of after it.
    """
    tracks = _tracks_node()
    track, end = (None, None) if morph_only else _follow_track(tracks, plugs)
    if track is None:
        index = cmds.timeEditorTracks(tracks, edit=True, addTrack=-1, trackType=0)
        track = "%s:%d" % (tracks, index)
        if morph_only:
            cmds.timeEditorTracks(tracks, edit=True, trackIndex=index, trackName=MORPH_TRACK_NAME)
    if start is None:
        start = end if end is not None else cmds.timeEditorAnimSource(
            source, query=True, calculateTiming=True)[0]
    clip_id = cmds.timeEditorClip(name, animSource=source, track=track, startTime=float(start))
    return TimeEditorClip(clip_id, cmds.timeEditorClip(clip_id, query=True, clipNode=True), source, track, len(plugs))


def import_vmd_clip(
    path: Union[str, "os.PathLike[str]"],
    model_root: Optional[str] = None,
    *,
    name: Optional[str] = None,
    start: Optional[float] = None,
    pmx_path: Optional[str] = None,
    scene_fps: int = 30,
    motion_scale: Optional[float] = None,
    use_mmd_control_rig: bool = False,
    use_quaternion_interpolation: Optional[bool] = None,
    use_vmd_rotation_time_curve: bool = False,
    bake_motion: bool = False,
    bake_physics: bool = False,
    reduce_bake_keys: bool = False,
    reduce_translate_tolerance: float = 5.0e-4,
    reduce_rotate_tolerance_radians: float = 1.0e-4,
    reduce_morph_tolerance: float = 1.0e-3,
    vmd_data: Any = None,
) -> TimeEditorClip:
    """Add a VMD motion to the Time Editor as a clip of a model, or of the MMD camera without ``model_root``.

    Without ``start`` the clip follows the last clip that animates the same bones. A VMD with only
    morphs gets its own track and starts at its first key. Light motion is left out.
    The other options are those of ``import_vmd``.

    Raises:
        FileNotFoundError: The file does not exist.
        MMDParseException: The file is not a valid VMD.
        ValueError: The file has no motion for the target, or the model is on an animation layer.
        MMDImportException: The motion could not be imported.
    """
    from .io import vmd_importer

    path = os.fspath(path)
    if vmd_data is None:
        vmd_data = VmdData().parse_file(path)
    import_options = {
        "pmx_path": pmx_path,
        "scene_fps": scene_fps,
        "motion_scale": motion_scale,
        "use_mmd_control_rig": use_mmd_control_rig,
        "use_quaternion_interpolation": use_quaternion_interpolation,
        "use_vmd_rotation_time_curve": use_vmd_rotation_time_curve,
        "bake_motion": bake_motion or bake_physics,
        "bake_physics": bake_physics,
        "reduce_bake_keys": reduce_bake_keys,
        "reduce_translate_tolerance": reduce_translate_tolerance,
        "reduce_rotate_tolerance_radians": reduce_rotate_tolerance_radians,
        "reduce_morph_tolerance": reduce_morph_tolerance,
        "use_animation_layers": False,
        "clear_existing_motion": False,
        "import_light_animation": False,
        "import_camera_animation": not model_root,
        "scene_animation_only": not model_root,
    }
    if model_root:
        if not (vmd_data.bone_frames or vmd_data.morph_frames):
            raise ValueError("Time Editor clips need VMD bone or morph motion for a model; this file has none")
        blocker = clip_import_blocker(model_root)
        if blocker:
            raise ValueError(blocker)
        dropped = ("camera_frames", "light_frames", "shadow_frames")
        import_options["target_model"] = model_root
    else:
        if not getattr(vmd_data, "camera_frames", None):
            if vmd_data.bone_frames or vmd_data.morph_frames:
                raise ValueError("This VMD has model motion; select the target model and try again")
            raise ValueError("Time Editor clips need VMD bone, morph or camera motion; this file has none")
        dropped = ("light_frames", "shadow_frames")
    dropped = [attr for attr in dropped if getattr(vmd_data, attr, None)]
    for attr in dropped:
        setattr(vmd_data, attr, [])
    if dropped:
        logger.info("Time Editor clip skips other motion; dropped: %s", ", ".join(dropped))

    def load_motion():
        vmd_importer.import_vmd_file(vmd_data, str(path), import_options)

    morph_only = bool(model_root) and not vmd_data.bone_frames
    return _convert_clip(model_root, _clip_name(name, path), start, load_motion, morph_only)


def convert_scene_animation_to_clip(
    model_root: Optional[str] = None, *, name: Optional[str] = None, start: Optional[float] = None
) -> TimeEditorClip:
    """Move the keys of a model, or of the MMD camera without ``model_root``, into a Time Editor clip.

    Motion on an animation layer cannot be converted. The change cannot be undone, and locked
    attributes that clips drive are unlocked.

    Raises:
        ValueError: There is no animation that can be converted.
    """
    default_name = model_root.rsplit("|", 1)[-1] if model_root else "MMD_Camera"
    return _convert_clip(model_root, _clip_name(name or default_name, ""), start)


def _forget_rotation_time_curves(root):
    """Drop Control Rig records of VMD time curves that the clip has baked away.

    Otherwise the next VMD import on this rig looks for the deleted curves and fails.
    """
    from mmd_tools.control_rig.builder import _write_metadata, read_mmd_control_rig_metadata

    metadata = read_mmd_control_rig_metadata(root) if root else None
    if metadata and metadata.get("rotationTimeCurves"):
        metadata["rotationTimeCurves"] = []
        _write_metadata(cmds, root, metadata)


def _convert_clip(root, name, start, load_motion=None, morph_only=False):

    selection = cmds.ls(selection=True, long=True) or []
    undo_state = cmds.undoInfo(query=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        cmds.select(clear=True)
        before = set(cmds.ls(type="animCurve") or [])
        edges = []
        source_node = None
        try:
            interpolators = cmds.ls(type="timeEditorInterpolator")
            if interpolators:
                pairs = cmds.listConnections(
                    interpolators, source=False, destination=True, connections=True, plugs=True
                ) or []
                for source, plug in zip(pairs[::2], pairs[1::2]):
                    if source.endswith(".message"):
                        continue
                    if _target_plug(plug).isLocked:
                        cmds.setAttr(plug, lock=False)
                    cmds.disconnectAttr(source, plug)
                    edges.append((source, plug))
            if load_motion:
                load_motion()
            cmds.select(clear=True)
            source_node, plugs = _scene_source(root, name)
            # Reconnect before placement so Maya reuses the existing interpolators.
            _restore_inputs(edges)
            edges.clear()
            clip = _place_clip(source_node, plugs, name, start, morph_only)
            _forget_rotation_time_curves(root)
            return clip
        except Exception:
            cmds.select(clear=True)
            # A converted source holds the user's original curves; keep it rather than lose them.
            if load_motion and source_node and cmds.objExists(source_node):
                cmds.delete(source_node)
            leftovers = list(set(cmds.ls(type="animCurve") or []) - before)
            if leftovers:
                cmds.delete(leftovers)
            raise
        finally:
            _restore_inputs(edges)
    finally:
        cmds.undoInfo(stateWithoutFlush=undo_state)
        existing = [node for node in selection if cmds.objExists(node)]
        if existing:
            cmds.select(existing, replace=True)
        else:
            cmds.select(clear=True)

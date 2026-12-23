"""Check Ordered geometry reuse across viewport and scene edits."""

import json
import time


def _changed_pixels(before, after):
    return sum(max(abs(a - b) for a, b in zip(left, right)) > 8
               for left, right in zip(before, after))


def check_camera_updates(cmds, shape, panel, frames=12, capture=None):
    """Reuse buffers for camera/world edits while preserving scene changes."""
    camera = cmds.modelEditor(panel, query=True, camera=True)
    if cmds.nodeType(camera) == "camera":
        camera = cmds.listRelatives(camera, parent=True, fullPath=True)[0]
    plug = f"{camera}.rotateY"
    original = cmds.getAttr(plug)
    cmds.refresh(force=True)
    before = json.loads(cmds.mmdRenderWitness(node=shape, json=True))
    ordered_before = json.loads(cmds.mmdOrderedRenderWitness())
    start = time.perf_counter()
    try:
        for frame in range(frames):
            cmds.setAttr(plug, original + (frame + 1) * 0.1)
            cmds.refresh(force=True)
    finally:
        cmds.setAttr(plug, original)
        cmds.refresh(force=True)
    elapsed = time.perf_counter() - start
    after = json.loads(cmds.mmdRenderWitness(node=shape, json=True))
    ordered_after = json.loads(cmds.mmdOrderedRenderWitness())
    result = {"geometryUpdates": after["geometryUpdates"] - before["geometryUpdates"]}
    result.update(frames=frames, elapsedSeconds=elapsed)
    result["orderedUploads"] = ordered_after["geometryUploads"] - ordered_before["geometryUploads"]
    assert result["geometryUpdates"] == 0, result
    assert result["orderedUploads"] == 0, result
    if capture is not None:
        transform = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
        world_plug = f"{transform}.translateX"
        original_world = cmds.getAttr(world_plug)
        before_world = capture("world_before")["render"]
        before_world_witness = json.loads(cmds.mmdRenderWitness(node=shape, json=True))
        before_world_ordered = json.loads(cmds.mmdOrderedRenderWitness())
        try:
            cmds.setAttr(world_plug, original_world + 2.0)
            moved = capture("world_moved")["render"]
            moved_witness = json.loads(cmds.mmdRenderWitness(node=shape, json=True))
            moved_ordered = json.loads(cmds.mmdOrderedRenderWitness())
            result["worldChangedPixels"] = _changed_pixels(before_world, moved)
            result["worldGeometryUpdates"] = (
                moved_witness["geometryUpdates"] - before_world_witness["geometryUpdates"])
            result["worldOrderedUploads"] = (
                moved_ordered["geometryUploads"] - before_world_ordered["geometryUploads"])
            assert result["worldChangedPixels"] > 100, result
            assert result["worldGeometryUpdates"] == 0, result
            assert result["worldOrderedUploads"] == 0, result
        finally:
            cmds.setAttr(world_plug, original_world)
        world_restored = capture("world_restored")["render"]
        result["worldRestorePixels"] = _changed_pixels(before_world, world_restored)
        assert result["worldRestorePixels"] < 100, result

    # A deformation must reach the renderer via CPU expansion or fresh VP2 streams.
    controllers = cmds.ls(type="mmdMorphController") or []
    if controllers:
        weight = f"{controllers[0]}.inputWeight[0]"
        value = cmds.getAttr(weight)
        streaming = ordered_after.get("vp2Streams", False)

        def updates():
            if streaming:
                return json.loads(cmds.mmdOrderedRenderWitness())["vp2StreamFrames"]
            return json.loads(cmds.mmdRenderWitness(node=shape, json=True))["geometryUpdates"]

        deformation_before = updates()
        cmds.setAttr(weight, value + 1.0)
        cmds.refresh(force=True)
        # Stream copies also occur on static frames. Check the visible result.
        if streaming and capture is not None:
            morphed = capture("stream_morph")["render"]
            assert _changed_pixels(world_restored, morphed) > 100
        deformed = updates()
        cmds.undo()
        cmds.refresh(force=True)
        if streaming and capture is not None:
            assert capture("stream_undo")["render"] == world_restored
        restored = updates()
        result["deformationUpdates"] = deformed - deformation_before
        result["undoUpdates"] = restored - deformed
        assert result["deformationUpdates"] > 0 and result["undoUpdates"] > 0, result
    return result

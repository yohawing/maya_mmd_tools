"""Convert Maya distance values between UI units and internal centimeters.

``cmds.getAttr`` and ``cmds.xform`` report distances in the scene's linear unit,
while matrices, unitless attributes and MMD motion data use internal units.
"""

from __future__ import annotations

from maya import cmds
import maya.api.OpenMaya as om


def ui_distance_scale() -> float:
    """Return how many internal units one UI distance unit represents."""
    return om.MDistance.uiToInternal(1.0)


def plug_distance_scale(plug: str) -> float:
    """Return the factor that turns ``getAttr(plug)`` into internal units."""
    scale = ui_distance_scale()
    if scale == 1.0 or cmds.getAttr(plug, type=True) in {"doubleLinear", "floatLinear"}:
        return scale
    return 1.0

"""Bone interpolation helpers for VMD animation conversion."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

# VMD stores 7-bit control points in bytes. Saturate out-of-range bytes at 1.
VMD_CONTROL_VALUES = tuple(min(value, 127) / 127.0 for value in range(256))


def parse_vmd_interpolation(interpolation_bytes) -> Dict[str, Tuple[float, float, float, float]]:
    """Parse VMD bone interpolation bytes into normalized Bezier control points."""
    if not interpolation_bytes or len(interpolation_bytes) < 16:
        return {}

    data = bytes(interpolation_bytes[:16])

    channels = ("translate_x", "translate_y", "translate_z", "rotation")
    parsed = {}
    for index, channel in enumerate(channels):
        parsed[channel] = (
            VMD_CONTROL_VALUES[data[index]],
            VMD_CONTROL_VALUES[data[4 + index]],
            VMD_CONTROL_VALUES[data[8 + index]],
            VMD_CONTROL_VALUES[data[12 + index]],
        )
    return parsed


def vmd_interp_channel_for_attr(attr: str) -> Optional[str]:
    """Return the VMD interpolation channel for a Maya attribute."""
    if attr == "translateX":
        return "translate_x"
    if attr == "translateY":
        return "translate_y"
    if attr == "translateZ":
        return "translate_z"
    if attr.startswith("rotate") or "inputRotateElement" in attr:
        return "rotation"
    return None


def is_linear_vmd_interp(points: Tuple[float, float, float, float]) -> bool:
    """Return True when VMD Bezier control points represent a linear segment."""
    x1, y1, x2, y2 = points
    return abs(x1 - y1) < 1e-9 and abs(x2 - y2) < 1e-9


def get_frame_number(frame) -> float:
    """Return frame_number from a VMD frame object or dict."""
    if hasattr(frame, "frame_number"):
        return float(frame.frame_number)
    return float(frame.get("frame_number", 0))


def get_frame_interpolation(frame):
    """Return semantic controls when present, otherwise raw VMD bytes."""
    if hasattr(frame, "semantic_interpolation"):
        return frame.semantic_interpolation
    if isinstance(frame, dict) and "semantic_interpolation" in frame:
        return frame["semantic_interpolation"]
    if hasattr(frame, "interpolation"):
        return frame.interpolation
    return frame.get("interpolation", b"")

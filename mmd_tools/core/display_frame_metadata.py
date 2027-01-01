"""PMX display-frame metadata serialization helpers."""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from typing import Any, Iterable


def display_frame_to_dict(frame: Any) -> dict[str, Any]:
    """Convert a PmxDisplayFrame-like object to exporter metadata."""
    if isinstance(frame, Mapping):
        return normalize_display_frame_dict(dict(frame))
    return normalize_display_frame_dict(
        {
            "name": getattr(frame, "name", ""),
            "name_english": getattr(frame, "name_english", ""),
            "special_flag": getattr(frame, "special_flag", 0),
            "elements": list(getattr(frame, "elements", []) or []),
        }
    )


def display_frames_to_dicts(frames: Iterable[Any]) -> list[dict[str, Any]]:
    """Convert display-frame objects to JSON-safe dicts."""
    return [display_frame_to_dict(frame) for frame in frames or []]


def display_frames_to_json(frames: Iterable[Any]) -> str:
    """Serialize display-frame objects for storage on the Maya model root."""
    return json.dumps(display_frames_to_dicts(frames), ensure_ascii=False, separators=(",", ":"))


def display_frames_from_json(raw_value: str | None) -> list[dict[str, Any]]:
    """Parse root-node display-frame metadata, returning an empty list on invalid input."""
    if not raw_value:
        return []
    try:
        parsed = json.loads(raw_value)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [normalize_display_frame_dict(frame) for frame in parsed if isinstance(frame, dict)]


def normalize_display_frame_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a sanitized display-frame dict accepted by PmxExporter."""
    elements = []
    for element in raw.get("elements", []) or []:
        if not isinstance(element, dict):
            continue
        try:
            element_type = int(element.get("type", 0))
            index = int(element.get("index", -1))
        except (TypeError, ValueError):
            continue
        if element_type not in (0, 1):
            continue
        elements.append({"type": element_type, "index": index})

    return {
        "name": str(raw.get("name", "")),
        "name_english": str(raw.get("name_english", raw.get("englishName", ""))),
        "special_flag": 1 if int(raw.get("special_flag", 1 if raw.get("special") else 0)) else 0,
        "elements": elements,
    }


def is_facial_frame(frame: Mapping[str, Any]) -> bool:
    """Return whether *frame* is the required PMX facial (表情) special frame."""
    return bool(frame.get("special_flag")) and (
        str(frame.get("name", "")).strip() == "表情"
        or str(frame.get("name_english", "")).strip().casefold()
        in {"exp", "facial", "expression", "expressions"}
    )


def is_root_frame(frame: Mapping[str, Any]) -> bool:
    """Return whether *frame* is the required PMX Root special frame."""
    return bool(frame["special_flag"]) and "root" in (
        frame["name"].strip().casefold(), frame["name_english"].strip().casefold()
    )


def display_frames_error(
    frames: list[dict[str, Any]], bone_indices: Collection[int], morph_indices: Collection[int]
) -> str:
    """Return why a model cannot use *frames*, or an empty string."""
    if not frames:
        return "At least one display frame is required"
    for index, frame in enumerate(frames):
        if not frame["name"].strip() and not frame["name_english"].strip():
            return f"Display frame {index + 1} requires a name"
    root_frame = next(filter(is_root_frame, frames), None)
    facial_frame = next(filter(is_facial_frame, frames), None)
    if root_frame is None or facial_frame is None:
        return "Root and facial special display frames are required"
    if not any(element["type"] == 0 for element in root_frame["elements"]):
        return "The Root display frame requires at least one bone"
    if any(element["type"] != 1 for element in facial_frame["elements"]):
        return "The facial display frame can contain only morphs"
    for index, frame in enumerate(frames):
        for element in frame["elements"]:
            item_type, valid = ("bone", bone_indices) if element["type"] == 0 else ("morph", morph_indices)
            if element["index"] not in valid:
                return f"Display frame {index + 1} contains a missing {item_type} index: {element['index']}"
    return ""

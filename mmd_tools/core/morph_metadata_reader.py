"""Pure logic for reading and categorizing PMX morph metadata."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .constants import ATTR_MMD_MORPH_DATA

# English labels used by AnimationPresenter morph picker groups.
PANEL_NAMES: Dict[int, str] = {
    0: "System",
    1: "Eyebrow",
    2: "Eye",
    3: "Mouth",
    4: "Other",
}

# Japanese MorphTab filter labels (panels 1-4). Panel 0 is intentionally absent.
PANEL_GROUP_LABELS: Dict[int, str] = {
    1: "眉",
    2: "目",
    3: "口",
    4: "その他",
}

# Stable MorphTab group order for filter UI.
MORPH_TAB_GROUP_ORDER: tuple[str, ...] = ("眉", "目", "口", "その他")

# PMX's on-disk morph type and MorphTab's combo-box index intentionally differ.
# Keep the conversion table beside the rest of the morph metadata schema.
PMX_TYPE_TO_UI_INDEX: Dict[int, int] = {
    0: 12, 1: 0, 2: 10, 3: 1, 4: 2, 5: 3,
    6: 4, 7: 5, 8: 11, 9: 13, 10: 14,
}
UI_INDEX_TO_PMX_TYPE: Dict[int, int] = {
    ui_index: pmx_type for pmx_type, ui_index in PMX_TYPE_TO_UI_INDEX.items()
}
PMX_MORPH_TYPE_NAMES: Dict[int, str] = {
    0: "group", 1: "vertex", 2: "bone", 3: "uv", 4: "additional_uv1",
    5: "additional_uv2", 6: "additional_uv3", 7: "additional_uv4",
    8: "material", 9: "flip", 10: "impulse",
}


def read_morph_entries(adapter: Any, model_root: str) -> object:
    """Return the root's stored morph entries, or build them from the registry.

    Models authored in Maya have no ``mmdMorphData``; each morph's own network
    node holds the same values.
    """
    if adapter.attribute_exists(ATTR_MMD_MORPH_DATA, model_root):
        raw = adapter.get_attr(f"{model_root}.{ATTR_MMD_MORPH_DATA}")
        return json.loads(raw) if raw and isinstance(raw, str) else raw or []
    # model_registry imports Maya, while the rest of this module is pure.
    from .model_registry import REGISTRY_CATEGORY_MORPH, list_model_registry_members_from_adapter

    type_ids = {name: index for index, name in PMX_MORPH_TYPE_NAMES.items()}
    nodes = list_model_registry_members_from_adapter(adapter, model_root, REGISTRY_CATEGORY_MORPH)
    entries = [
        {
            "index": int(adapter.get_attr(f"{node}.mmd_morph_index")),
            "name_jp": adapter.get_attr(f"{node}.mmd_morph_name") or "",
            "name_en": adapter.get_attr(f"{node}.mmd_morph_name_en") or "",
            "panel": int(adapter.get_attr(f"{node}.mmd_morph_panel")),
            "type": type_ids.get(adapter.get_attr(f"{node}.mmd_morph_type"), -1),
        }
        for node in nodes or []
    ]
    return sorted(entries, key=lambda entry: entry["index"])


def blendshape_weight_indices(cmds_module: object, blend_shape: str) -> list:
    """Return the logical weight indices of a blendShape.

    Morphs authored in Maya use their model-wide morph index as the weight
    index, so the indices need not start at zero.
    """
    return [int(index) for index in cmds_module.getAttr(f"{blend_shape}.weight", multiIndices=True) or []]


def parse_blendshape_morph_entries(parsed: object) -> Dict[int, Dict[str, object]]:
    """Normalize new object and legacy string blendShape metadata schemas."""
    if not isinstance(parsed, dict):
        return {}
    result = {}
    for key, value in parsed.items():
        try:
            weight_index = int(key)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            entry = {"name": str(value.get("name", ""))}
            try:
                entry["index"] = int(value["index"])
            except (KeyError, TypeError, ValueError):
                pass
        else:
            entry = {"name": str(value)}
        result[weight_index] = entry
    return result


def parse_blendshape_morph_names(parsed: object) -> Dict[int, str]:
    """Return weight-index to raw PMX name for either stored schema."""
    return {
        index: str(entry["name"])
        for index, entry in parse_blendshape_morph_entries(parsed).items()
    }


@dataclass(frozen=True)
class MorphInfo:
    """Read-only morph metadata for picker categorization."""

    name: str
    name_english: str
    panel: int
    morph_type: str
    index: int


@dataclass(frozen=True)
class CategorizedMorphs:
    """Morphs grouped by PMX panel for picker display."""

    eyebrow: tuple[MorphInfo, ...]
    eye: tuple[MorphInfo, ...]
    mouth: tuple[MorphInfo, ...]
    other: tuple[MorphInfo, ...]


def panel_display_group(panel: int) -> Optional[str]:
    """Return MorphTab Japanese group label for *panel*.

    System/reserved panel ``0`` returns ``None`` (excluded from user-facing
    filter groups). Unknown panels map to ``その他``, matching
    :func:`categorize_morphs`.
    """
    if panel == 0:
        return None
    return PANEL_GROUP_LABELS.get(panel, PANEL_GROUP_LABELS[4])


def morph_info_from_presenter_entry(name: str, data: Mapping[str, object]) -> MorphInfo:
    """Build :class:`MorphInfo` from MorphPresenter ``morph_data`` entry.

    Missing ``panel`` defaults to Other (4), not System (0), so incomplete
    scene metadata still participates in user-facing grouping.
    """
    panel_raw = data.get("panel")
    if panel_raw is None:
        panel = 4
    else:
        panel = _coerce_int(panel_raw, default=4)

    morph_type_raw = data.get("mmd_morph_type") or data.get("morph_type")
    if morph_type_raw:
        morph_type = _coerce_str(morph_type_raw, default="vertex")
    elif data.get("_pmx_type_raw"):
        morph_type = PMX_MORPH_TYPE_NAMES.get(
            _coerce_int(data.get("type"), default=1), "vertex"
        )
    else:
        # MorphPresenter stores PMX morph type as integer ``type``.
        type_index = _coerce_int(data.get("type"), default=0)
        morph_type = {
            0: "vertex",
            10: "bone",
            11: "material",
            12: "group",
        }.get(type_index, "vertex")

    return MorphInfo(
        name=name,
        name_english=_coerce_str(data.get("name_en") or data.get("name_english")),
        panel=panel,
        morph_type=morph_type,
        index=_coerce_int(data.get("index"), default=-1),
    )


def group_morph_names_by_panel(morphs: Iterable[MorphInfo]) -> Dict[str, List[str]]:
    """Map MorphTab Japanese labels to morph names via :func:`categorize_morphs`.

    Panel 0 morphs are excluded. Only panels 1-4 labels are returned.
    """
    categorized = categorize_morphs(morphs)
    return {
        PANEL_GROUP_LABELS[1]: [m.name for m in categorized.eyebrow],
        PANEL_GROUP_LABELS[2]: [m.name for m in categorized.eye],
        PANEL_GROUP_LABELS[3]: [m.name for m in categorized.mouth],
        PANEL_GROUP_LABELS[4]: [m.name for m in categorized.other],
    }


def categorize_morphs(morphs: Iterable[MorphInfo]) -> CategorizedMorphs:
    """Group morphs by panel, excluding system/reserved (panel 0)."""
    eyebrow: List[MorphInfo] = []
    eye: List[MorphInfo] = []
    mouth: List[MorphInfo] = []
    other: List[MorphInfo] = []

    for morph in morphs:
        if morph.panel == 0:
            continue
        if morph.panel == 1:
            eyebrow.append(morph)
        elif morph.panel == 2:
            eye.append(morph)
        elif morph.panel == 3:
            mouth.append(morph)
        else:
            other.append(morph)

    return CategorizedMorphs(
        eyebrow=tuple(eyebrow),
        eye=tuple(eye),
        mouth=tuple(mouth),
        other=tuple(other),
    )


def read_morph_list_from_metadata(morph_metadata_dicts: list[dict]) -> list[MorphInfo]:
    """Build :class:`MorphInfo` list from raw metadata dicts, sorted by index."""
    morphs = [_morph_info_from_dict(entry) for entry in morph_metadata_dicts]
    return sorted(morphs, key=lambda morph: morph.index)


def read_morph_list_from_blendshape_json(
    names_json: dict[str, str],
    panel: int = 4,
) -> list[MorphInfo]:
    """Build vertex morph list from blendShape weight-index JSON mapping."""
    morphs: List[MorphInfo] = []
    for key, raw_entry in names_json.items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            continue
        raw_name = raw_entry.get("name", "") if isinstance(raw_entry, dict) else raw_entry
        if not raw_name:
            continue
        morphs.append(
            MorphInfo(
                name=str(raw_name),
                name_english="",
                panel=panel,
                morph_type="vertex",
                index=index,
            )
        )
    return sorted(morphs, key=lambda morph: morph.index)


def _morph_info_from_dict(entry: dict) -> MorphInfo:
    return MorphInfo(
        name=_coerce_str(entry.get("name")),
        name_english=_coerce_str(entry.get("name_english")),
        panel=_coerce_int(entry.get("panel"), default=0),
        morph_type=_coerce_str(entry.get("morph_type"), default="vertex"),
        index=_coerce_int(entry.get("index"), default=-1),
    )


def _coerce_str(value: object, *, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _coerce_int(value: object, *, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

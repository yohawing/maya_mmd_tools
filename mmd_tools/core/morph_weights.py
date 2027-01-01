"""Find the Maya plugs that hold the weight of each MMD morph."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

from .constants import ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON
from .maya_identity import same_node_identity
from .maya_undo import undo_chunk_or_revert
from .model_registry import REGISTRY_CATEGORY_MORPH, list_model_registry_members_from_adapter
from .morph_metadata_reader import (
    MorphInfo,
    morph_info_from_presenter_entry,
    parse_blendshape_morph_entries,
    read_morph_entries,
)


def get_morph_weight_plugs(model_root: str, name: str, *, cmds_module: Any = None) -> Tuple[str, ...]:
    """Return the Maya plugs that hold the weight of one MMD morph.

    Read the first plug to get the current weight. To change or key the weight,
    write the same value to every returned plug.

    Args:
        model_root: Full path of the model root.
        name: Original MMD name of the morph, usually Japanese.
        cmds_module: Module to use in place of ``maya.cmds``.

    Raises:
        ValueError: The model has no morph with this name that can be edited.
    """
    from ..adapters.maya_cmds_adapter import MayaCmdsAdapter

    adapter = MayaCmdsAdapter(cmds_module)
    _infos, plugs = resolve_morph_weights(adapter, model_root, read_morph_infos(adapter, model_root))
    if not plugs.get(name):
        raise ValueError(f"Morph not found in {model_root}: {name}")
    return plugs[name]


def reset_morph_weights(model_root: str, *, cmds_module: Any = None) -> int:
    """Set every morph weight of the model to 0 without setting keys and return the number of weights that changed.

    Weights with keys follow their animation again when the time changes.
    """
    from ..adapters.maya_cmds_adapter import MayaCmdsAdapter

    if cmds_module is None:
        from maya import cmds as cmds_module
    adapter = MayaCmdsAdapter(cmds_module)
    _infos, plugs = resolve_morph_weights(adapter, model_root, read_morph_infos(adapter, model_root))
    unique = dict.fromkeys(plug for group in plugs.values() for plug in group)
    changed = [plug for plug in unique if cmds_module.getAttr(plug)]
    with undo_chunk_or_revert(cmds_module, "Reset MMD Morphs"):
        for plug in changed:
            cmds_module.setAttr(plug, 0.0)
    return len(changed)


def read_morph_infos(adapter: Any, model_root: str) -> Dict[int, MorphInfo]:
    """Read authoritative PMX morph names/panels keyed by global index."""

    try:
        parsed = read_morph_entries(adapter, model_root)
    except (TypeError, ValueError, OSError):
        return {}

    entries = []
    if isinstance(parsed, list):
        entries = [(str(position), entry, True) for position, entry in enumerate(parsed)]
    elif isinstance(parsed, dict):
        entries = [(str(key), entry, False) for key, entry in parsed.items()]

    result = {}
    for fallback_key, raw_entry, is_raw_pmx in entries:
        if not isinstance(raw_entry, dict):
            continue
        entry = dict(raw_entry)
        if is_raw_pmx:
            entry["_pmx_type_raw"] = True
        name = str(entry.get("name_jp") or entry.get("name") or fallback_key)
        info = morph_info_from_presenter_entry(name, entry)
        index = info.index
        if index < 0:
            try:
                index = int(fallback_key)
            except (TypeError, ValueError):
                continue
            info = MorphInfo(
                name=info.name,
                name_english=info.name_english,
                panel=info.panel,
                morph_type=info.morph_type,
                index=index,
            )
        result[index] = info
    return result


def resolve_morph_weights(
    adapter: Any,
    model_root: str,
    metadata: Mapping[int, MorphInfo],
) -> Tuple[List[MorphInfo], Dict[str, Tuple[str, ...]]]:
    """Resolve every morph of a model and its weight plugs in one pass.

    A morph uses the model's morph controller when there is one. Otherwise it
    uses every split legacy target.
    """
    indices = {info.name: info.index for info in metadata.values()}
    metadata_by_name = {info.name: info for info in metadata.values()}
    targets: Dict[str, List[str]] = {}
    seen_names: Set[str] = set()
    infos: List[MorphInfo] = []

    def add(info: MorphInfo) -> None:
        if info.name not in seen_names:
            seen_names.add(info.name)
            infos.append(info)

    for blend_shape in _blend_shape_nodes(adapter, model_root):
        for weight_index, entry in _blend_shape_entries(adapter, blend_shape).items():
            raw_name = str(entry.get("name", ""))
            global_index = entry.get("index")
            info = metadata.get(global_index) if isinstance(global_index, int) else None
            info = info or metadata_by_name.get(raw_name)
            if info is None:
                resolved_index = global_index if isinstance(global_index, int) else weight_index
                info = MorphInfo(raw_name, "", 4, "vertex", resolved_index)
            if isinstance(global_index, int):
                info = replace(info, index=global_index)
                indices[info.name] = global_index
            targets.setdefault(info.name, []).append(f"{blend_shape}.weight[{weight_index}]")
            add(info)
    for info, plug in _network_morphs(adapter, model_root, metadata):
        targets.setdefault(info.name, []).append(plug)
        add(info)
    for info in sorted(metadata.values(), key=lambda item: item.index):
        add(info)

    controller = _morph_controller(adapter, model_root)
    plugs = {}
    for info in infos:
        index = indices.get(info.name, -1)
        if controller and index >= 0:
            plugs[info.name] = (f"{controller}.inputWeight[{index}]",)
        else:
            plugs[info.name] = tuple(targets.get(info.name, ()))
    return infos, plugs


def _morph_controller(adapter: Any, model_root: str) -> Optional[str]:
    try:
        if not adapter.attribute_exists("mmd_morph_controller", model_root):
            return None
        controllers = adapter.list_connections(
            f"{model_root}.mmd_morph_controller",
            source=True,
            destination=False,
        ) or []
        return controllers[0] if len(controllers) == 1 else None
    except Exception:
        return None


def _network_morphs(
    adapter: Any,
    model_root: str,
    metadata: Mapping[int, MorphInfo],
) -> List[Tuple[MorphInfo, str]]:
    """Return each morph network node of the model with its weight plug."""

    try:
        registry_members = list_model_registry_members_from_adapter(adapter, model_root, REGISTRY_CATEGORY_MORPH)
        nodes = registry_members if registry_members is not None else adapter.ls(type="network") or []
    except Exception:
        return []
    morphs = []
    for node in nodes:
        try:
            if not adapter.attribute_exists("mmd_morph_type", node):
                continue
            if registry_members is None and adapter.attribute_exists("mmd_model_root", node):
                roots = adapter.list_connections(f"{node}.mmd_model_root") or []
                if roots and not any(same_node_identity(adapter, model_root, root) for root in roots):
                    continue
            name = adapter.get_attr(f"{node}.mmd_morph_name") or node
            index = -1
            if adapter.attribute_exists("mmd_morph_index", node):
                index = int(adapter.get_attr(f"{node}.mmd_morph_index"))
            info = metadata.get(index) or MorphInfo(str(name), "", 4, "other", index)
            morphs.append((info, f"{node}.weight"))
        except Exception:
            continue
    return morphs


def _blend_shape_nodes(adapter: Any, model_root: str) -> List[str]:
    try:
        meshes = adapter.list_relatives(
            model_root,
            allDescendents=True,
            type="mesh",
            fullPath=True,
        ) or []
        nodes = []
        for mesh in meshes:
            for node in adapter.list_history(mesh) or []:
                try:
                    if adapter.node_type(node) == "blendShape" and node not in nodes:
                        nodes.append(node)
                except Exception:
                    continue
        return nodes
    except Exception:
        return []


def _blend_shape_entries(adapter: Any, blend_shape: str) -> Dict[int, Dict[str, object]]:
    try:
        if not adapter.attribute_exists(ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON, blend_shape):
            return {}
        raw = adapter.get_attr(f"{blend_shape}.{ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON}")
        return parse_blendshape_morph_entries(json.loads(raw)) if raw else {}
    except Exception:
        return {}

"""Morph name mapping helpers for VMD animation conversion."""

from collections import defaultdict
from typing import List, Optional, Set, Tuple

import maya.cmds as cmds

from ..core.morph_metadata_reader import blendshape_weight_indices
from ..core.morph_topology import MorphTopologyError, parse_group_topology
from ..core.utils import decodePMDString, encodeCp932String, encodePMDString

from ..core.model_registry import (
    ModelRegistryError,
    REGISTRY_CATEGORY_MORPH,
    list_model_registry_members,
)
from .morph_scene_metadata import (
    iter_morph_network_metadata,
    read_blendshape_morph_entries,
    read_blendshape_morph_names,
)


def iter_morph_mappings(mapping_entry) -> List[Tuple[str, str, str]]:
    """Return normalized morph mappings from legacy tuple/list entries."""
    if isinstance(mapping_entry, list):
        mappings = mapping_entry
    elif mapping_entry:
        mappings = [mapping_entry]
    else:
        return []

    normalized_mappings = []
    for entry in mappings:
        if not isinstance(entry, tuple) or len(entry) != 3:
            continue

        morph_node, weight_ref, morph_name = entry
        if isinstance(weight_ref, int):
            weight_ref = f"weight[{weight_ref}]"
        normalized_mappings.append((morph_node, weight_ref, morph_name))

    return normalized_mappings


def register_morph_mapping(converter, morph_name: str, mapping: Tuple[str, str, str]) -> None:
    """Register one VMD morph name to one or more Maya weight targets."""
    existing = converter.morph_name_mapping.get(morph_name)
    if existing is None:
        converter.morph_name_mapping[morph_name] = [mapping]
        return

    if isinstance(existing, tuple):
        if existing == mapping:
            return
        converter.morph_name_mapping[morph_name] = [existing, mapping]
        return

    for existing_mapping in existing:
        if existing_mapping == mapping:
            return
    existing.append(mapping)


def _long_names(nodes) -> Set[str]:
    """Resolve Maya nodes to stable full DAG paths where possible."""
    result = set()
    for node in nodes or []:
        matches = cmds.ls(node, long=True) or []
        result.update(matches)
    return result


def _root_owned_dag_nodes(target_model: str) -> Set[str]:
    root_names = _long_names([target_model])
    descendants = cmds.listRelatives(target_model, allDescendents=True, fullPath=True) or []
    return root_names | _long_names(descendants)


def _blendshape_is_owned_by_root(blend_shape: str, target_model: str, owned_dag_nodes: Set[str]) -> bool:
    """Return True only when a blendShape has explicit or DAG-proven root ownership."""
    if cmds.attributeQuery("mmd_model_root", node=blend_shape, exists=True):
        connected_roots = cmds.listConnections(f"{blend_shape}.mmd_model_root") or []
        connected_root_names = _long_names(connected_roots)
        if connected_root_names and connected_root_names.issubset(_long_names([target_model])):
            return True

    geometry = cmds.blendShape(blend_shape, query=True, geometry=True) or []
    geometry_names = _long_names(geometry)
    # A deformer that resolves to geometry outside the target root has
    # ambiguous/shared ownership.  Skip it instead of cross-keying a model.
    return bool(geometry_names) and geometry_names.issubset(owned_dag_nodes)


def _network_is_owned_by_root(node: str, target_model: str) -> bool:
    """Network morph ownership is connection-based and intentionally fail-closed."""
    try:
        registry_members = list_model_registry_members(target_model, REGISTRY_CATEGORY_MORPH)
    except ModelRegistryError:
        return False
    if registry_members is not None:
        return bool(_long_names([node]) & _long_names(registry_members))

    if not cmds.attributeQuery("mmd_model_root", node=node, exists=True):
        return False
    connected_roots = cmds.listConnections(f"{node}.mmd_model_root") or []
    connected_root_names = _long_names(connected_roots)
    return bool(connected_root_names) and connected_root_names.issubset(_long_names([target_model]))


def _morph_controller_is_owned_by_root(node: str, target_model: str) -> bool:
    """Return True when the controller is linked only to the target model root."""
    if not cmds.attributeQuery("mmd_morph_controller", node=target_model, exists=True):
        return False

    controllers = cmds.listConnections(
        f"{target_model}.mmd_morph_controller", source=True, destination=False
    ) or []
    if len(controllers) != 1 or _long_names(controllers) != _long_names([node]):
        return False

    owner_plugs = [
        plug
        for plug in (
            cmds.listConnections(
                f"{node}.message", source=False, destination=True, plugs=True
            )
            or []
        )
        if plug.rsplit(".", 1)[-1].split("[", 1)[0] == "mmd_morph_controller"
    ]
    owner_roots = _long_names(plug.rsplit(".", 1)[0] for plug in owner_plugs)
    return bool(owner_roots) and owner_roots == _long_names([target_model])


def morph_node_is_owned_by_root(node: str, target_model: str) -> bool:
    """Prove morph-node ownership for destructive operations."""
    if not node or not target_model or not cmds.objExists(node) or not cmds.objExists(target_model):
        return False
    node_type = cmds.nodeType(node)
    if node_type == "blendShape":
        return _blendshape_is_owned_by_root(
            node,
            target_model,
            _root_owned_dag_nodes(target_model),
        )
    if node_type == "network":
        return _network_is_owned_by_root(node, target_model)
    if node_type == "mmdMorphController":
        return _morph_controller_is_owned_by_root(node, target_model)
    return False


def _morph_controller_for_root(
    target_model: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    if (
        not target_model
        or not cmds.objExists(target_model)
        or not cmds.attributeQuery("mmd_morph_controller", node=target_model, exists=True)
    ):
        return None, None
    controllers = cmds.listConnections(
        f"{target_model}.mmd_morph_controller", source=True, destination=False
    ) or []
    if len(controllers) != 1:
        return (
            None,
            "morph_topology:malformed:controller ownership must have exactly "
            f"one connection, got {len(controllers)}",
        )
    return controllers[0], None


def build_morph_mappings(converter, target_model: Optional[str] = None) -> None:
    """Build morph name mappings from scene blendShapes and metadata networks."""
    converter.morph_name_mapping = {}
    converter.morph_bindings = {}
    converter.morph_binding_diagnostics = []
    controller, ownership_diagnostic = _morph_controller_for_root(target_model)
    if ownership_diagnostic:
        converter.morph_binding_diagnostics.append(ownership_diagnostic)
        raise RuntimeError(ownership_diagnostic)
    controller_topology = {}
    if controller:
        try:
            controller_topology = {
                int(target): tuple(sources)
                for target, sources in parse_group_topology(
                    cmds.getAttr(f"{controller}.topologyVersion"),
                    cmds.getAttr(f"{controller}.groupTopology"),
                ).items()
            }
        except MorphTopologyError as exc:
            diagnostic = f"morph_topology:{exc.diagnostic.code}:{exc.diagnostic.detail}"
            converter.morph_binding_diagnostics.append(diagnostic)
            raise RuntimeError(diagnostic) from exc
        except (RuntimeError, ValueError) as exc:
            diagnostic = f"morph_topology:malformed:{exc}"
            converter.morph_binding_diagnostics.append(diagnostic)
            raise RuntimeError(diagnostic) from exc

    owned_dag_nodes = (
        _root_owned_dag_nodes(target_model)
        if target_model and cmds.objExists(target_model)
        else set()
    )
    blend_shapes = cmds.ls(type="blendShape") or []
    for bs_node in blend_shapes:
        if target_model and not _blendshape_is_owned_by_root(bs_node, target_model, owned_dag_nodes):
            continue
        stored_names = read_blendshape_morph_names(bs_node)
        stored_entries = read_blendshape_morph_entries(bs_node) if controller else {}
        for i in blendshape_weight_indices(cmds, bs_node):
            alias = cmds.aliasAttr(f"{bs_node}.weight[{i}]", query=True)
            global_index = stored_entries.get(i, {}).get("index")
            mapping = (
                (controller, f"inputWeight[{int(global_index)}]", alias or f"weight[{i}]")
                if global_index is not None
                else (bs_node, f"weight[{i}]", alias or f"weight[{i}]")
            )
            if alias:
                register_morph_mapping(converter, alias, mapping)

            original_name = stored_names.get(i)
            if original_name:
                register_morph_mapping(converter, original_name, mapping)
            elif alias:
                for candidate in get_original_morph_name_candidates(alias):
                    register_morph_mapping(converter, candidate, mapping)

    network_metadata = list(iter_morph_network_metadata(
        root_group=target_model if target_model else None,
        # UV morphs are not drawn in Maya, but their keys must survive a VMD round trip.
        morph_types={"bone", "group", "material", "uv", *(f"additional_uv{i}" for i in range(1, 5))},
        required_attrs=("weight",),
    ))
    providers_by_index = defaultdict(list)
    providers_by_name = defaultdict(list)
    for metadata in network_metadata:
        if metadata.index is not None:
            providers_by_index[metadata.index].append(metadata.node)
        if metadata.name:
            providers_by_name[metadata.name].append(metadata.node)
    ambiguous_nodes = set()
    for index, nodes in providers_by_index.items():
        if len(nodes) > 1:
            ambiguous_nodes.update(nodes)
            converter.morph_binding_diagnostics.append(
                f"duplicate_morph_provider:{index}:{','.join(sorted(nodes))}"
            )
    for name, nodes in providers_by_name.items():
        if len(nodes) > 1:
            ambiguous_nodes.update(nodes)
            converter.morph_binding_diagnostics.append(
                f"duplicate_named_provider:{name}:{','.join(sorted(nodes))}"
            )

    for metadata in network_metadata:
        morph_node = metadata.node
        if target_model and not _network_is_owned_by_root(morph_node, target_model):
            continue
        if morph_node in ambiguous_nodes:
            continue
        original_name = metadata.name
        if not original_name:
            continue

        uses_controller = controller is not None and metadata.index is not None
        source_plug = (
            f"{controller}.inputWeight[{metadata.index}]"
            if uses_controller
            else f"{morph_node}.weight"
        )
        output_indices = [metadata.index]
        if uses_controller and metadata.morph_type == "group":
            output_indices = [
                target
                for target, sources in controller_topology.items()
                if any(source == metadata.index for source, _rate in sources)
            ]
        final_plugs = sorted({
            plug
            for output_index in output_indices
            for plug in (cmds.listConnections(
                f"{controller}.outputWeight[{output_index}]" if uses_controller else source_plug,
                source=False,
                destination=True,
                plugs=True,
            ) or [])
        })
        if target_model and not final_plugs:
            converter.morph_binding_diagnostics.append(f"disconnected_morph_provider:{morph_node}")

        mapping = tuple(source_plug.split(".", 1)) + (original_name,)
        register_morph_mapping(converter, original_name, mapping)
        safe_name = morph_node
        for suffix in ("_boneMorph", "_groupMorph", "_materialMorph"):
            if safe_name.endswith(suffix):
                safe_name = safe_name[: -len(suffix)]
                break
        register_morph_mapping(converter, safe_name, mapping)
        if metadata.name_english:
            register_morph_mapping(converter, metadata.name_english, mapping)
        converter.morph_bindings.setdefault(original_name, []).append({
            "source_plug": source_plug,
            "morph_type": metadata.morph_type,
            "morph_index": metadata.index,
            "final_input_plugs": tuple(final_plugs),
        })
    _add_truncated_track_names(converter.morph_name_mapping)


def truncated_track_names(name: str) -> Set[str]:
    """Return the VMD track names a name longer than 15 bytes can be cut to."""
    encoded = encodeCp932String(name)
    if len(encoded) <= 15:
        return set()
    # Writers either cut inside a CP932 character or drop it.
    return {decodePMDString(encoded[:15]), decodePMDString(encodePMDString(name, 15))}


def _add_truncated_track_names(mapping) -> None:
    """Let the 15-byte VMD track names reach longer PMX names when unambiguous."""
    owners = defaultdict(list)
    for name, entry in mapping.items():
        for track in truncated_track_names(name):
            owners[track].append(entry)
    for track, entries in owners.items():
        if track and track not in mapping and all(entry == entries[0] for entry in entries):
            mapping[track] = entries[0]


def get_original_morph_name_candidates(alias: str) -> List[str]:
    """Return original VMD/PMX morph name candidates for a Maya alias."""
    candidates = []
    if not alias:
        return candidates

    try:
        from mmd_tools.core.unicode_converter import get_converter

        converter = get_converter()
        for source_map in (converter.unicode_to_ascii, converter.exact_match):
            for original_name, converted_name in source_map.items():
                if converted_name == alias:
                    candidates.append(original_name)
    except Exception:
        pass

    unique_candidates = []
    for candidate in candidates:
        if candidate and candidate not in unique_candidates:
            unique_candidates.append(candidate)
    return unique_candidates

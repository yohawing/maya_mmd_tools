"""Minimum scene-data collector for PMX export.

Collects one or more polygon meshes from the Maya scene and returns a dict
compatible with ``PmxExporter.export_pmx_model``.

Coordinate conventions
----------------------
This collector exports Maya world-space geometry back into MMD basis by
flipping Z for positions/normals and reversing face winding. Spatial values
stored in the scene are already in effective PMX units because import scale
is applied at import boundaries.
"""

from contextlib import contextmanager
import json
import math
from pathlib import Path, PureWindowsPath
from typing import Optional

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from maya import cmds

from mmd_tools.converters.material_shader_parameters import (
    ATTR_MMD_DIFFUSE_ALPHA,
    ATTR_MMD_EDGE_ALPHA,
)
from mmd_tools.converters.morph_converter import (
    MorphConverter,
    _order_morphs_by_index_if_grouped,
)
from mmd_tools.core.constants import (
    ATTR_MMD_ADDITIONAL_UVS_JSON,
    ATTR_MMD_AMBIENT_COLOR,
    ATTR_MMD_BONE_INDEX,
    ATTR_MMD_BONE_FLAGS,
    ATTR_MMD_BONE_NAME,
    ATTR_MMD_BONE_NAME_EN,
    ATTR_MMD_BONE_OFFSET,
    ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON,
    ATTR_MMD_BONE_PARENT_INDEX,
    ATTR_MMD_CONNECTION_BONE,
    ATTR_MMD_CONNECT_BONE_INDEX,
    ATTR_MMD_CONNECT_INDEX,
    ATTR_MMD_DEFORM_LAYER,
    ATTR_MMD_DIFFUSE_COLOR,
    ATTR_MMD_DISPLAY_FRAMES_JSON,
    ATTR_MMD_DRAW_FLAGS,
    ATTR_MMD_EDGE_COLOR,
    ATTR_MMD_EDGE_SIZE,
    ATTR_MMD_IK_LIMIT_ANGLE,
    ATTR_MMD_IK_LINKS,
    ATTR_MMD_IK_LOOP,
    ATTR_MMD_IK_TARGET,
    ATTR_MMD_IK_TARGET_INDEX,
    ATTR_MMD_EXTERNAL_PARENT_KEY,
    ATTR_MMD_FIXED_AXIS,
    ATTR_MMD_GRANT_PARENT,
    ATTR_MMD_GRANT_PARENT_INDEX,
    ATTR_MMD_GRANT_RATE,
    ATTR_MMD_LOCAL_X_AXIS,
    ATTR_MMD_LOCAL_Z_AXIS,
    ATTR_MMD_MATERIAL,
    ATTR_MMD_MATERIAL_NAME,
    ATTR_MMD_MATERIAL_NAME_EN,
    ATTR_MMD_MEMO,
    ATTR_MMD_MATERIAL_INDEX,
    ATTR_MMD_MODEL_NAME,
    ATTR_MMD_SHARED_TOON_FLAG,
    ATTR_MMD_SHININESS,
    ATTR_MMD_SPECULAR_COLOR,
    ATTR_MMD_SOURCE_TO_LOCAL_INDICES,
    ATTR_MMD_SOURCE_VERTEX_INDICES,
    ATTR_MMD_SPHERE_MODE,
    ATTR_MMD_SPHERE_PATH,
    ATTR_MMD_SPHERE_TEXTURE_INDEX,
    ATTR_MMD_TEXTURE_INDEX,
    ATTR_MMD_TEXTURE_TABLE_JSON,
    ATTR_MMD_TOON_PATH,
    ATTR_MMD_TOON_TEXTURE_INDEX,
    ATTR_MMD_PMX_REST_POSITION,
    ATTR_MMD_PMX_ADDITIONAL_UV_COUNT,
    ATTR_MMD_PMX_SOFT_BODY_COUNT,
    ATTR_MMD_AXIS_DIRECTION,
    ATTR_MMD_X_AXIS_DIRECTION,
    ATTR_MMD_Z_AXIS_DIRECTION,
)
from mmd_tools.core import maya_material_utils
from mmd_tools.core.coordinate_transform import maya_point_to_mmd
from mmd_tools.core.display_frame_metadata import display_frames_from_json
from mmd_tools.core.logger import get_logger
from mmd_tools.core.model_registry import ModelRegistryError, list_model_registry_members
from mmd_tools.core.pmx_data.bone import PmxBoneFlag
from mmd_tools.core.morph_metadata_reader import (
    parse_blendshape_morph_entries,
)

logger = get_logger(__name__)


_PMX_TEXTURE_REFERENCE_FIELDS = (
    ("texture_index", "source_texture_index"),
    ("sphere_texture_index", "source_sphere_texture_index"),
    ("toon_texture_index", "source_toon_texture_index"),
)
_PMX_TEXTURE_PROVENANCE_FIELDS = (
    ("texture_path", "texture_index", "source_texture_index"),
    ("sphere_texture_path", "sphere_texture_index", "source_sphere_texture_index"),
    ("toon_texture_path", "toon_texture_index", "source_toon_texture_index"),
)


def _get_mesh_shape(node: str) -> str:
    """Return the mesh shape node, resolving from transform if needed.

    Args:
        node: Transform or mesh shape node name.

    Returns:
        Mesh shape node name.

    Raises:
        ValueError: If no mesh shape is found under *node*.
    """
    if cmds.nodeType(node) == "mesh":
        return node
    shapes = cmds.listRelatives(node, shapes=True, type="mesh", fullPath=True) or []
    if not shapes:
        raise ValueError(f"No mesh shape found under '{node}'")
    return shapes[0]


def _mesh_source_vertex_indices(
    transform: str,
    shape: str,
    vertex_count: int,
) -> list[int]:
    """Return local Maya vertex indices mapped to imported PMX source indices."""

    for node in (transform, shape):
        if not cmds.attributeQuery(ATTR_MMD_SOURCE_VERTEX_INDICES, node=node, exists=True):
            continue
        values = cmds.getAttr(f"{node}.{ATTR_MMD_SOURCE_VERTEX_INDICES}")
        if not isinstance(values, (list, tuple)):
            raise ValueError(f"{node}.{ATTR_MMD_SOURCE_VERTEX_INDICES} is not an integer array")
        if len(values) != vertex_count:
            # The mesh was edited after import, so the import-time map is stale.
            break
        result = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(
                    f"{node}.{ATTR_MMD_SOURCE_VERTEX_INDICES} contains an invalid index"
                )
            result.append(value)
        return result
    return list(range(vertex_count))


def _source_vertex_map_is_stale(transform: str, shape: str, vertex_count: int) -> bool:
    """Return whether the mesh was edited since its source vertex map was saved."""
    for node in (transform, shape):
        if cmds.attributeQuery(ATTR_MMD_SOURCE_VERTEX_INDICES, node=node, exists=True):
            values = cmds.getAttr(f"{node}.{ATTR_MMD_SOURCE_VERTEX_INDICES}")
            return isinstance(values, (list, tuple)) and len(values) != vertex_count
    return False


def _mesh_source_vertex_aliases(
    transform: str,
    shape: str,
    vertex_count: int,
) -> list[list[int]]:
    """Return every imported PMX source represented by each Maya vertex."""

    for node in (transform, shape):
        if not cmds.attributeQuery(ATTR_MMD_SOURCE_TO_LOCAL_INDICES, node=node, exists=True):
            continue
        values = cmds.getAttr(f"{node}.{ATTR_MMD_SOURCE_TO_LOCAL_INDICES}")
        if not isinstance(values, (list, tuple)):
            raise ValueError(
                f"{node}.{ATTR_MMD_SOURCE_TO_LOCAL_INDICES} is not an integer array"
            )
        aliases = [[] for _ in range(vertex_count)]
        for source_index, local_index in enumerate(values):
            if (
                isinstance(local_index, bool)
                or not isinstance(local_index, int)
                or local_index < -1
                or local_index >= vertex_count
            ):
                raise ValueError(
                    f"{node}.{ATTR_MMD_SOURCE_TO_LOCAL_INDICES} contains an invalid local index"
                )
            if local_index >= 0:
                aliases[local_index].append(source_index)
        if any(not source_indices for source_indices in aliases):
            raise ValueError(
                f"{node}.{ATTR_MMD_SOURCE_TO_LOCAL_INDICES} does not cover every Maya vertex"
            )
        return aliases

    return [[source_index] for source_index in _mesh_source_vertex_indices(transform, shape, vertex_count)]


def _get_model_name(node: str) -> str:
    """Return the MMD model name on *node*, falling back to its short DAG name."""
    if cmds.attributeQuery(ATTR_MMD_MODEL_NAME, node=node, exists=True):
        val = cmds.getAttr(f"{node}.{ATTR_MMD_MODEL_NAME}")
        if val:
            return val
    return node.rsplit("|", 1)[-1]


def _get_attr(node: str, attr: str, default=None):
    """Return attr value if it exists, otherwise *default*."""
    if cmds.attributeQuery(attr, node=node, exists=True):
        value = cmds.getAttr(f"{node}.{attr}")
        if value is not None:
            return value
    return default


def _has_attr(node: str | None, attr: str) -> bool:
    """Return whether a Maya attribute can be queried on an existing node."""
    if not node:
        return False
    try:
        return bool(cmds.attributeQuery(attr, node=node, exists=True))
    except (RuntimeError, TypeError):
        # Collector unit tests and stale scene paths may hand us a DAG name
        # that no longer exists.  Missing provenance is handled by the
        # caller's fail-closed policy; probing it must not abort collection.
        return False


def _read_soft_body_payload(*nodes: str | None):
    """Return an export-blocking sentinel for imported PMX soft bodies."""
    for node in nodes:
        if not _has_attr(node, ATTR_MMD_PMX_SOFT_BODY_COUNT):
            continue
        count = _get_attr(node, ATTR_MMD_PMX_SOFT_BODY_COUNT, None)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return {"count": count}
        if count > 0:
            return [{"count": count}]
    return None


def _read_additional_uv_storage(
    transform: str,
    shape: str,
    vertex_count: int,
    expected_channel_count: int | None = None,
) -> tuple[list[list[list[float]]] | None, str | None]:
    """Read the canonical imported PMX additional-UV payload.

    The payload is stored on the mesh transform because the importer already
    keeps MMD semantic attributes there.  A shape attribute is accepted as a
    compatibility fallback for scenes authored by tools that target the mesh
    shape directly.  Invalid or stale storage is reported to the caller so
    export validation can fail closed instead of manufacturing zero values.
    """
    storage_node = None
    recorded_channel_count = None
    for node in (transform, shape):
        if (
            recorded_channel_count is None
            and node
            and _has_attr(node, ATTR_MMD_PMX_ADDITIONAL_UV_COUNT)
        ):
            recorded_channel_count = _get_attr(node, ATTR_MMD_PMX_ADDITIONAL_UV_COUNT, None)
        if (
            storage_node is None
            and node
            and _has_attr(node, ATTR_MMD_ADDITIONAL_UVS_JSON)
        ):
            storage_node = node

    if expected_channel_count is None and recorded_channel_count is not None:
        if (
            isinstance(recorded_channel_count, bool)
            or not isinstance(recorded_channel_count, int)
            or not 0 <= recorded_channel_count <= 4
        ):
            return None, "additional_uvs_storage"
        expected_channel_count = recorded_channel_count

    if storage_node is None:
        if expected_channel_count not in (None, 0):
            return None, "additional_uvs_storage"
        return None, None

    raw_value = _get_attr(storage_node, ATTR_MMD_ADDITIONAL_UVS_JSON, None)
    try:
        payload = json.loads(raw_value) if isinstance(raw_value, str) else raw_value
    except (TypeError, ValueError, json.JSONDecodeError):
        return None, "additional_uvs_storage"

    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        return None, "additional_uvs_storage"

    channel_count = payload.get("channel_count")
    stored_vertex_count = payload.get("vertex_count")
    source_vertex_count = payload.get("source_vertex_count")
    source_indices = payload.get("source_vertex_indices")
    values = payload.get("additional_uvs")
    if (
        isinstance(channel_count, bool)
        or not isinstance(channel_count, int)
        or not 0 <= channel_count <= 4
        or isinstance(stored_vertex_count, bool)
        or not isinstance(stored_vertex_count, int)
        or stored_vertex_count != vertex_count
        or isinstance(source_vertex_count, bool)
        or not isinstance(source_vertex_count, int)
        or source_vertex_count < vertex_count
        or not isinstance(source_indices, list)
        or len(source_indices) != vertex_count
        or not isinstance(values, list)
        or len(values) != vertex_count
    ):
        return None, "additional_uvs_storage"
    if expected_channel_count is not None and channel_count != expected_channel_count:
        return None, "additional_uvs_storage"

    normalized = []
    for vertex_index, (source_index, channels) in enumerate(zip(source_indices, values)):
        if (
            isinstance(source_index, bool)
            or not isinstance(source_index, int)
            or source_index < 0
            or source_index >= source_vertex_count
            or not isinstance(channels, list)
            or len(channels) != channel_count
        ):
            return None, "additional_uvs_storage"
        normalized_channels = []
        for channel in channels:
            if not isinstance(channel, list) or len(channel) != 4:
                return None, "additional_uvs_storage"
            normalized_channel = []
            for value in channel:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    return None, "additional_uvs_storage"
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    return None, "additional_uvs_storage"
                if not math.isfinite(value):
                    return None, "additional_uvs_storage"
                normalized_channel.append(value)
            normalized_channels.append(normalized_channel)
        normalized.append(normalized_channels)
    return normalized, None


def _collect_display_frames(root: str) -> list[dict]:
    """Return root-level PMX display-frame metadata collected during import."""
    return display_frames_from_json(_get_attr(root, ATTR_MMD_DISPLAY_FRAMES_JSON, ""))


def _read_texture_table(root: str | None) -> list[str] | None:
    """Read the imported PMX texture table without reconstructing missing entries."""
    if not root:
        return None
    raw_value = _get_attr(root, ATTR_MMD_TEXTURE_TABLE_JSON, None)
    if raw_value in (None, ""):
        return None
    try:
        table = json.loads(raw_value) if isinstance(raw_value, str) else raw_value
    except (TypeError, ValueError):
        return None
    if not isinstance(table, list) or not all(isinstance(path, str) for path in table):
        return None
    return list(table)


def _resolve_material_texture_indices(materials: list[dict], texture_table: list[str]) -> None:
    """Restore writer-facing texture indices from the authoritative PMX table."""
    for material in materials:
        had_semantic_missing = "semantic_missing" in material
        semantic_missing = list(material.get("semantic_missing") or [])
        for payload_key, source_key in _PMX_TEXTURE_REFERENCE_FIELDS:
            source_index = material.get(source_key)
            if isinstance(source_index, bool) or not isinstance(source_index, int):
                continue
            if source_index < 0 or source_index >= len(texture_table):
                if "texture_table" not in semantic_missing:
                    semantic_missing.append("texture_table")
                continue
            material[payload_key] = source_index
            material.pop(source_key, None)

        unresolved_path = any(
            material.get(path_key)
            and not (
                isinstance(material.get(index_key), int)
                and not isinstance(material.get(index_key), bool)
                and 0 <= material[index_key] < len(texture_table)
            )
            for path_key, index_key in (
                ("texture_path", "texture_index"),
                ("sphere_texture_path", "sphere_texture_index"),
            )
        )
        unresolved_source = any(
            source_key in material for _, source_key in _PMX_TEXTURE_REFERENCE_FIELDS
        )
        if unresolved_path or unresolved_source:
            if "texture_table" not in semantic_missing:
                semantic_missing.append("texture_table")
        else:
            semantic_missing = [
                field for field in semantic_missing if field != "texture_table"
            ]
        if had_semantic_missing or semantic_missing:
            material["semantic_missing"] = semantic_missing


def _collect_texture_table_from_materials(materials: list[dict]) -> list[str] | None:
    """Build a PMX texture table from complete relative-path provenance.

    Explicit source indices are treated as authoritative.  A table with a
    missing slot or conflicting paths cannot be reconstructed safely, so this
    helper returns ``None`` and leaves the materials fail-closed.  Materials
    with a path but no authored index may use a newly appended table entry;
    that assignment does not replace an authored index.
    """
    indexed_paths: dict[int, str] = {}
    unindexed_paths: list[tuple[dict, str, str]] = []

    for material in materials:
        shared_toon = material.get("shared_toon_flag") == 1
        for path_key, payload_key, source_key in _PMX_TEXTURE_PROVENANCE_FIELDS:
            if payload_key == "toon_texture_index" and shared_toon:
                continue

            path = material.get(path_key)
            path_missing = path is None or path == ""
            if source_key in material:
                index = material[source_key]
                if (
                    isinstance(index, bool)
                    or not isinstance(index, int)
                    or index < 0
                ):
                    if (
                        isinstance(index, int)
                        and not isinstance(index, bool)
                        and index < 0
                        and path_missing
                    ):
                        continue
                    return None
            elif payload_key in material:
                index = material[payload_key]
                if (
                    isinstance(index, bool)
                    or not isinstance(index, int)
                    or index < 0
                ):
                    if (
                        isinstance(index, int)
                        and not isinstance(index, bool)
                        and index < 0
                        and path_missing
                    ):
                        continue
                    return None
            else:
                index = None
            has_index = index is not None

            if has_index and (not isinstance(path, str) or not path):
                return None
            if not isinstance(path, str) or not path:
                continue

            if has_index:
                previous_path = indexed_paths.get(index)
                if previous_path is not None and previous_path != path:
                    return None
                indexed_paths[index] = path
            else:
                unindexed_paths.append((material, payload_key, path))

    if not indexed_paths and not unindexed_paths:
        return None

    if indexed_paths:
        max_index = max(indexed_paths)
        texture_table: list[str | None] = [None] * (max_index + 1)
        for index, path in indexed_paths.items():
            texture_table[index] = path
        if any(path is None for path in texture_table):
            return None
        complete_table = [path for path in texture_table if path is not None]
    else:
        complete_table = []

    path_to_index = {path: index for index, path in enumerate(complete_table)}
    for material, payload_key, path in unindexed_paths:
        index = path_to_index.get(path)
        if index is None:
            index = len(complete_table)
            complete_table.append(path)
            path_to_index[path] = index
        material[payload_key] = index
        semantic_missing = material.get("semantic_missing")
        if isinstance(semantic_missing, list):
            material["semantic_missing"] = [
                field for field in semantic_missing if field != payload_key
            ]

    return complete_table


def _apply_texture_table(model_data: dict, model_root: str | None) -> None:
    """Attach the authoritative PMX table and resolve material indices.

    Imported roots own an authoritative table.  Only a genuinely absent root
    table may fall back to complete material path provenance; malformed root
    metadata remains fail-closed rather than being silently reconstructed.
    """
    texture_table = _read_texture_table(model_root)
    if texture_table is None:
        if model_root and _get_attr(model_root, ATTR_MMD_TEXTURE_TABLE_JSON, None) not in (None, ""):
            return
        texture_table = _collect_texture_table_from_materials(model_data.get("materials", []))
        if texture_table is None:
            return
    else:
        path_to_index = {path: index for index, path in enumerate(texture_table)}
        for material in model_data.get("materials", []):
            shared_toon = material.get("shared_toon_flag") == 1
            for path_key, payload_key, source_key in _PMX_TEXTURE_PROVENANCE_FIELDS:
                if payload_key == "toon_texture_index" and shared_toon:
                    continue
                path = material.get(path_key)
                if (
                    not isinstance(path, str)
                    or not path
                    or payload_key in material
                    or source_key in material
                ):
                    continue
                index = path_to_index.get(path)
                if index is None:
                    index = len(texture_table)
                    texture_table.append(path)
                    path_to_index[path] = index
                material[payload_key] = index
    _resolve_material_texture_indices(model_data.get("materials", []), texture_table)
    model_data["textures"] = texture_table


def _maya_to_mmd_vector(values) -> list[float]:
    """Convert a Maya XYZ vector to MMD basis by flipping Z."""
    return list(maya_point_to_mmd(values))


def _list_export_mesh_shapes(root: str) -> list:
    """Return non-intermediate mesh shapes under *root* in deterministic DAG order."""
    if cmds.nodeType(root) == "mesh":
        shapes = [root]
    else:
        direct_shapes = cmds.listRelatives(root, shapes=True, type="mesh", fullPath=True) or []
        child_shapes = cmds.listRelatives(root, allDescendents=True, type="mesh", fullPath=True) or []
        shapes = direct_shapes + child_shapes

    unique_shapes = []
    seen = set()
    for shape in sorted(shapes):
        if shape in seen:
            continue
        seen.add(shape)
        try:
            if cmds.getAttr(f"{shape}.intermediateObject"):
                continue
        except Exception:
            pass
        unique_shapes.append(shape)
    return unique_shapes


def _find_skin_cluster(shape: str) -> str | None:
    """Return the first skinCluster in the mesh history, if any."""
    history = cmds.listHistory(shape, pruneDagObjects=True) or []
    for node in history:
        if cmds.nodeType(node) == "skinCluster":
            return node
    return None


def _authored_corner_normals(mesh_fn: om.MFnMesh, space: int) -> list[om.MVector]:
    """Return one normal per face corner from the normals Maya actually displays.

    ``getVertexNormals`` recomputes geometric averages and drops locked custom
    normals. Corners follow the flat ``MFnMesh.getVertices`` order.
    """
    normals = [om.MVector(normal) for normal in mesh_fn.getNormals(space)]
    _, normal_ids = mesh_fn.getNormalIds()
    corner_normals = [normals[normal_id] for normal_id in normal_ids]
    if any(normal.length() < 1e-6 for normal in normals):
        geometric = mesh_fn.getVertexNormals(False, space)
        _, vertex_ids = mesh_fn.getVertices()
        corner_normals = [
            normal if normal.length() >= 1e-6 else om.MVector(geometric[vertex_id])
            for vertex_id, normal in zip(vertex_ids, corner_normals)
        ]
    return [normal.normal() for normal in corner_normals]


def _corner_uvs(mesh_fn: om.MFnMesh, corner_count: int) -> list[tuple[float, float]]:
    """Return one PMX UV per face corner, using the origin for unmapped faces.

    PMX puts the V origin at the top, so invert the flip applied by the importer.
    """
    if mesh_fn.numUVs() == 0:
        return [(0.0, 0.0)] * corner_count
    uvs = [(float(u), 1.0 - float(v)) for u, v in zip(*mesh_fn.getUVs())]
    uv_counts, uv_ids = mesh_fn.getAssignedUVs()
    face_vertex_counts, _ = mesh_fn.getVertices()
    corner_uvs = []
    uv_offset = 0
    for vertex_count, uv_count in zip(face_vertex_counts, uv_counts):
        if uv_count:
            corner_uvs.extend(uvs[uv_id] for uv_id in uv_ids[uv_offset:uv_offset + uv_count])
        else:
            corner_uvs.extend([(0.0, 0.0)] * vertex_count)
        uv_offset += uv_count
    return corner_uvs


def _split_vertices_by_corner(
    vertex_count: int,
    vertex_ids: list[int],
    corner_uvs: list[tuple[float, float]],
    corner_normals: list[om.MVector],
) -> tuple[list[int], list[int], list[tuple[float, float]], list[om.MVector]]:
    """Assign one PMX vertex to every distinct UV/normal of each Maya vertex.

    PMX stores one UV and one normal per vertex. The first variant keeps the
    Maya vertex index; additional variants are appended after all of them.

    Returns:
        ``(corner_outputs, output_sources, uvs, normals)``: the PMX vertex per
        corner, then the Maya vertex, UV and normal per PMX vertex.
    """
    output_sources = list(range(vertex_count))
    uvs = [(0.0, 0.0)] * vertex_count
    normals = [om.MVector(0.0, 0.0, 0.0)] * vertex_count
    variants = [[] for _ in range(vertex_count)]
    corner_outputs = []
    for vertex_id, uv, normal in zip(vertex_ids, corner_uvs, corner_normals):
        for output_index in variants[vertex_id]:
            if uvs[output_index] == uv and normals[output_index].isEquivalent(normal, 1e-4):
                break
        else:
            output_index = vertex_id
            if variants[vertex_id]:
                output_index = len(output_sources)
                output_sources.append(vertex_id)
                uvs.append(uv)
                normals.append(normal)
            else:
                uvs[output_index] = uv
                normals[output_index] = normal
            variants[vertex_id].append(output_index)
        corner_outputs.append(output_index)
    return corner_outputs, output_sources, uvs, normals


def _skin_input_geometry(
    skin_cluster: str,
    output_path: om.MDagPath,
    output_fn: om.MFnMesh,
) -> tuple[list[om.MPoint], list[om.MVector]]:
    """Return world-space points and corner normals feeding one skinCluster output.

    PMX vertices describe the model's rest geometry. Reading the visible
    output shape would instead bake the current joint pose into those vertices
    while tagged PMX bones still export their stored rest positions.
    """

    selection = om.MSelectionList()
    selection.add(skin_cluster)
    skin_object = selection.getDependNode(0)
    skin_fn = oma.MFnSkinCluster(skin_object)
    logical_index = skin_fn.indexForOutputShape(output_path.node())
    input_element = (
        om.MFnDependencyNode(skin_object)
        .findPlug("input", False)
        .elementByLogicalIndex(logical_index)
    )
    input_object = input_element.child(0).asMObject()
    if input_object.isNull() or not input_object.hasFn(om.MFn.kMesh):
        raise ValueError(
            f"skinCluster '{skin_cluster}' input geometry is unavailable"
        )
    input_fn = om.MFnMesh(input_object)
    if (
        input_fn.numVertices != output_fn.numVertices
        or input_fn.numPolygons != output_fn.numPolygons
        or any(
            list(input_fn.getPolygonVertices(index))
            != list(output_fn.getPolygonVertices(index))
            for index in range(output_fn.numPolygons)
        )
    ):
        raise ValueError(
            f"skinCluster '{skin_cluster}' input geometry topology does not match its output"
        )

    geometry_matrix = _skin_matrix(
        om.MFnDependencyNode(skin_object),
        "geomMatrix",
        skin_cluster,
    )
    normal_matrix = geometry_matrix.inverse().transpose()
    points = [
        point * geometry_matrix
        for point in input_fn.getPoints(om.MSpace.kObject)
    ]
    normals = [
        (om.MVector(normal) * normal_matrix).normal()
        for normal in _authored_corner_normals(input_fn, om.MSpace.kObject)
    ]
    return points, normals


def _skin_matrix(
    dependency_fn: om.MFnDependencyNode,
    attribute: str,
    skin_cluster: str,
    logical_index: int | None = None,
) -> om.MMatrix:
    """Read one finite, invertible skinCluster matrix plug."""

    plug = dependency_fn.findPlug(attribute, False)
    if logical_index is not None:
        plug = plug.elementByLogicalIndex(logical_index)
    try:
        matrix = om.MFnMatrixData(plug.asMObject()).matrix()
        values = [float(matrix[index]) for index in range(16)]
        determinant = float(matrix.det4x4())
    except (RuntimeError, TypeError, ValueError) as exc:
        raise ValueError(
            f"skinCluster '{skin_cluster}' {attribute} is unavailable"
        ) from exc
    if not all(math.isfinite(value) for value in values + [determinant]):
        raise ValueError(
            f"skinCluster '{skin_cluster}' {attribute} is non-finite"
        )
    if abs(determinant) <= 1.0e-12:
        raise ValueError(
            f"skinCluster '{skin_cluster}' {attribute} is singular"
        )
    return matrix


def _skin_bind_positions(skin_cluster: str) -> dict[str, list[float]]:
    """Return influence UUIDs mapped to bind-world joint positions."""

    selection = om.MSelectionList()
    selection.add(skin_cluster)
    skin_object = selection.getDependNode(0)
    skin_fn = oma.MFnSkinCluster(skin_object)
    dependency_fn = om.MFnDependencyNode(skin_object)
    positions = {}
    for influence_path in skin_fn.influenceObjects():
        logical_index = skin_fn.indexForInfluenceObject(influence_path)
        bind_world = _skin_matrix(
            dependency_fn,
            "bindPreMatrix",
            skin_cluster,
            logical_index,
        ).inverse()
        joint = influence_path.fullPathName()
        positions[_joint_identity(joint)] = [
            float(bind_world[index]) for index in range(12, 15)
        ]
    return positions


def _find_blend_shapes(shape: str) -> list[str]:
    """Return blendShape nodes in the mesh history."""
    history = cmds.listHistory(shape, pruneDagObjects=True) or []
    return [node for node in history if cmds.nodeType(node) == "blendShape"]


@contextmanager
def _neutral_blend_shapes(shape: str):
    """Disable active blendShapes while the rest geometry of *shape* is read.

    Their targets are exported as vertex morphs, so an expression left on in
    the scene must not also be baked into the PMX rest vertices.
    """
    active = {
        node: envelope
        for node in _find_blend_shapes(shape)
        if (envelope := cmds.getAttr(f"{node}.envelope"))
        and any(
            cmds.getAttr(f"{node}.weight[{index}]")
            for index in cmds.getAttr(f"{node}.weight", multiIndices=True) or []
        )
    }
    if not active:
        yield
        return
    was_modified = cmds.file(query=True, modified=True)
    undo_enabled = cmds.undoInfo(query=True, state=True)
    disabled = []
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        for node in active:
            try:
                cmds.setAttr(f"{node}.envelope", 0.0)
            except RuntimeError as exc:
                raise ValueError(
                    f"Cannot disable blendShape '{node}' because its envelope is locked or connected. "
                    "Set its morph weights to 0 or unlock the envelope before exporting."
                ) from exc
            disabled.append(node)
        yield
    finally:
        for node in disabled:
            cmds.setAttr(f"{node}.envelope", active[node])
        cmds.undoInfo(stateWithoutFlush=undo_enabled)
        cmds.file(modified=was_modified)


def _joint_identity(joint: str) -> str:
    """Return a stable scene identity for a joint across short/long DAG names."""
    uuids = cmds.ls(joint, uuid=True) or []
    if uuids:
        return uuids[0]
    long_names = cmds.ls(joint, long=True) or []
    return long_names[0] if long_names else joint


_PMX_DEFAULT_BONE_FLAGS = int(
    PmxBoneFlag.DISPLAY
    | PmxBoneFlag.OPERATABLE
    | PmxBoneFlag.ROTATABLE
    | PmxBoneFlag.MOVABLE
)
_PMX_IK_FLAG = int(PmxBoneFlag.IK)
_PMX_CONNECT_BONE_FLAG = int(PmxBoneFlag.CONNECT_BONE)
_PMX_GRANT_FLAGS = int(PmxBoneFlag.GRANT_PARENT_ROTATE | PmxBoneFlag.GRANT_PARENT_MOVE)
_PMX_AXIS_FIXED_FLAG = int(PmxBoneFlag.AXIS_FIXED)
_PMX_LOCAL_AXIS_FLAG = int(PmxBoneFlag.LOCAL_AXIS)
_PMX_EXTERNAL_PARENT_FLAG = int(PmxBoneFlag.EXTERNAL_PARENT_DEFORM)


def _normalize_maya_vector(value: object) -> object:
    """Unwrap Maya's one-item compound-vector return without hiding bad data."""
    if isinstance(value, (list, tuple)) and len(value) == 1:
        nested = value[0]
        if isinstance(nested, (list, tuple)):
            return nested
    return value


def _present_attrs(joint: str, attrs: tuple[str, ...]) -> dict[str, bool]:
    """Return custom-attribute presence for one joint."""
    return {attr: cmds.attributeQuery(attr, node=joint, exists=True) for attr in attrs}


def _same_authored_value(left: object, right: object) -> bool:
    """Compare two Maya attribute values without coercing malformed values."""
    left = _normalize_maya_vector(left)
    right = _normalize_maya_vector(right)
    try:
        result = left == right
        return result if isinstance(result, bool) else bool(result)
    except (TypeError, ValueError):
        return False


def _append_semantic_missing(missing: list[str], field_name: str) -> None:
    """Record one missing or ambiguous PMX field exactly once."""
    if field_name not in missing:
        missing.append(field_name)


def _register_bone_reference_alias(
    aliases: dict[str, Optional[int]],
    alias: object,
    export_index: int,
) -> None:
    """Register one unambiguous authored bone-name alias."""
    if not isinstance(alias, str) or not alias:
        return
    if alias in aliases and aliases[alias] != export_index:
        aliases[alias] = None
        return
    aliases[alias] = export_index


def _resolve_ik_bone_reference(
    value: object,
    source_to_export: dict[int, Optional[int]],
    name_to_export: dict[str, Optional[int]],
) -> object:
    """Map an imported source index or authored name to export order.

    Unresolved references become ``None`` so the payload validator can report
    the failure before the writer is called; they are never guessed as an
    already-exported index.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return source_to_export.get(value)
    if isinstance(value, str):
        return name_to_export.get(value)
    return value


def _resolve_ik_links(
    value: object,
    source_to_export: dict[int, Optional[int]],
    name_to_export: dict[str, Optional[int]],
) -> object:
    """Resolve the ``bone`` member of each canonical IK-link dictionary."""
    if not isinstance(value, (list, tuple)):
        return value
    resolved_links = []
    for link in value:
        if not isinstance(link, dict):
            resolved_links.append(link)
            continue
        resolved_link = dict(link)
        if "bone" in resolved_link:
            resolved_link["bone"] = _resolve_ik_bone_reference(
                resolved_link["bone"], source_to_export, name_to_export
            )
        resolved_links.append(resolved_link)
    return resolved_links


def _resolve_authored_reference(
    values: list[object],
    source_to_export: dict[int, Optional[int]],
    name_to_export: dict[str, Optional[int]],
    *,
    allow_minus_one: bool = False,
) -> tuple[object, bool]:
    """Resolve one or more authored references and detect conflicts."""
    candidates = [
        value
        for value in values
        if not (isinstance(value, str) and not value)
    ]
    if not candidates:
        return None, True

    resolved = [
        -1
        if allow_minus_one and value == -1 and not isinstance(value, bool)
        else _resolve_ik_bone_reference(value, source_to_export, name_to_export)
        for value in candidates
    ]
    if any(value is None for value in resolved):
        return None, True
    if any(value != resolved[0] for value in resolved[1:]):
        return None, True
    return resolved[0], False


def _collect_vector_alias(
    joint: str,
    present: dict[str, bool],
    attrs: tuple[str, ...],
    payload: dict,
    payload_name: str,
    semantic_missing: list[str],
) -> bool:
    """Collect one vector from equivalent canonical/legacy aliases."""
    values = [
        _normalize_maya_vector(_get_attr(joint, attr))
        for attr in attrs
        if present[attr]
    ]
    if not values:
        return False
    payload[payload_name] = values[0]
    if len(values) > 1 and not all(_same_authored_value(values[0], value) for value in values[1:]):
        payload[payload_name] = None
        _append_semantic_missing(semantic_missing, payload_name)
    return True


def _collect_bone_semantic_metadata(
    joint: str,
    raw_flags: object,
    source_to_export: dict[int, Optional[int]],
    name_to_export: dict[str, Optional[int]],
) -> dict:
    """Collect non-IK PMX bone semantics from canonical Maya attributes.

    Missing attributes on legacy joints intentionally retain writer defaults.
    Once a conditional attribute is authored, however, malformed, conflicting,
    or unresolved values are retained as explicit semantic-missing payload so
    preflight can reject them instead of guessing.
    """
    present = _present_attrs(
        joint,
        (
            ATTR_MMD_DEFORM_LAYER,
            ATTR_MMD_PMX_REST_POSITION,
            ATTR_MMD_BONE_OFFSET,
            ATTR_MMD_CONNECTION_BONE,
            ATTR_MMD_CONNECT_INDEX,
            ATTR_MMD_CONNECT_BONE_INDEX,
            ATTR_MMD_GRANT_PARENT,
            ATTR_MMD_GRANT_PARENT_INDEX,
            ATTR_MMD_GRANT_RATE,
            ATTR_MMD_FIXED_AXIS,
            ATTR_MMD_AXIS_DIRECTION,
            ATTR_MMD_LOCAL_X_AXIS,
            ATTR_MMD_X_AXIS_DIRECTION,
            ATTR_MMD_LOCAL_Z_AXIS,
            ATTR_MMD_Z_AXIS_DIRECTION,
            ATTR_MMD_EXTERNAL_PARENT_KEY,
        ),
    )
    metadata = {}
    semantic_missing: list[str] = []

    if present[ATTR_MMD_DEFORM_LAYER]:
        metadata["transform_layer"] = _get_attr(joint, ATTR_MMD_DEFORM_LAYER)
    if present[ATTR_MMD_PMX_REST_POSITION]:
        # Do not fall back to the live transform when the canonical value is
        # present but malformed; the validator must see the authored value.
        metadata["position"] = _normalize_maya_vector(
            _get_attr(joint, ATTR_MMD_PMX_REST_POSITION)
        )

    valid_flags = isinstance(raw_flags, int) and not isinstance(raw_flags, bool)
    flags = int(raw_flags) if valid_flags else 0

    if flags & _PMX_CONNECT_BONE_FLAG:
        reference_attrs = (
            ATTR_MMD_CONNECT_INDEX,
            ATTR_MMD_CONNECT_BONE_INDEX,
            ATTR_MMD_CONNECTION_BONE,
        )
        reference_present = [attr for attr in reference_attrs if present[attr]]
        if reference_present:
            value, invalid = _resolve_authored_reference(
                [_get_attr(joint, attr) for attr in reference_present],
                source_to_export,
                name_to_export,
                allow_minus_one=True,
            )
            metadata["connect_bone_index"] = value
            if invalid:
                _append_semantic_missing(semantic_missing, "connect_bone_index")
    elif present[ATTR_MMD_BONE_OFFSET]:
        metadata["connect_position_offset"] = _normalize_maya_vector(
            _get_attr(joint, ATTR_MMD_BONE_OFFSET)
        )

    if flags & _PMX_GRANT_FLAGS:
        parent_attrs = (ATTR_MMD_GRANT_PARENT_INDEX, ATTR_MMD_GRANT_PARENT)
        parent_present = [attr for attr in parent_attrs if present[attr]]
        grant_related_present = bool(parent_present or present[ATTR_MMD_GRANT_RATE])
        if grant_related_present:
            if parent_present:
                value, invalid = _resolve_authored_reference(
                    [_get_attr(joint, attr) for attr in parent_present],
                    source_to_export,
                    name_to_export,
                )
            else:
                value, invalid = None, True
            metadata["grant_parent_bone_index"] = value
            if invalid:
                _append_semantic_missing(semantic_missing, "grant_parent_bone_index")
            if present[ATTR_MMD_GRANT_RATE]:
                metadata["grant_rate"] = _get_attr(joint, ATTR_MMD_GRANT_RATE)
            else:
                _append_semantic_missing(semantic_missing, "grant_rate")

    if flags & _PMX_AXIS_FIXED_FLAG:
        fixed_present = _collect_vector_alias(
            joint,
            present,
            (ATTR_MMD_FIXED_AXIS, ATTR_MMD_AXIS_DIRECTION),
            metadata,
            "axis_direction",
            semantic_missing,
        )
        if not fixed_present and any(
            present[attr] for attr in (ATTR_MMD_FIXED_AXIS, ATTR_MMD_AXIS_DIRECTION)
        ):
            _append_semantic_missing(semantic_missing, "axis_direction")

    if flags & _PMX_LOCAL_AXIS_FLAG:
        x_present = _collect_vector_alias(
            joint,
            present,
            (ATTR_MMD_LOCAL_X_AXIS, ATTR_MMD_X_AXIS_DIRECTION),
            metadata,
            "x_axis_direction",
            semantic_missing,
        )
        z_present = _collect_vector_alias(
            joint,
            present,
            (ATTR_MMD_LOCAL_Z_AXIS, ATTR_MMD_Z_AXIS_DIRECTION),
            metadata,
            "z_axis_direction",
            semantic_missing,
        )
        local_axis_present = any(
            present[attr]
            for attr in (
                ATTR_MMD_LOCAL_X_AXIS,
                ATTR_MMD_X_AXIS_DIRECTION,
                ATTR_MMD_LOCAL_Z_AXIS,
                ATTR_MMD_Z_AXIS_DIRECTION,
            )
        )
        if local_axis_present and not x_present:
            _append_semantic_missing(semantic_missing, "x_axis_direction")
        if local_axis_present and not z_present:
            _append_semantic_missing(semantic_missing, "z_axis_direction")

    if flags & _PMX_EXTERNAL_PARENT_FLAG and present[ATTR_MMD_EXTERNAL_PARENT_KEY]:
        metadata["key_value"] = _get_attr(joint, ATTR_MMD_EXTERNAL_PARENT_KEY)

    if semantic_missing:
        metadata["semantic_missing"] = semantic_missing
    return metadata


def _collect_ik_metadata(
    joint: str,
    source_to_export: dict[int, Optional[int]],
    name_to_export: dict[str, Optional[int]],
) -> dict:
    """Collect the supported IK subset from one indexed Maya joint.

    The helper deliberately retains malformed values for validation instead of
    dropping them.  This keeps incomplete or stale authoring fail-closed.
    """
    ik_attrs = (
        ATTR_MMD_BONE_FLAGS,
        ATTR_MMD_IK_TARGET,
        ATTR_MMD_IK_TARGET_INDEX,
        ATTR_MMD_IK_LOOP,
        ATTR_MMD_IK_LIMIT_ANGLE,
        ATTR_MMD_IK_LINKS,
    )
    present = {attr: cmds.attributeQuery(attr, node=joint, exists=True) for attr in ik_attrs}
    raw_flags = _get_attr(joint, ATTR_MMD_BONE_FLAGS) if present[ATTR_MMD_BONE_FLAGS] else None
    has_ik_flag = (
        isinstance(raw_flags, int)
        and not isinstance(raw_flags, bool)
        and bool(int(raw_flags) & _PMX_IK_FLAG)
    )

    # The bone presenter creates these attributes on ordinary bones so the UI
    # can edit them later.  Attribute presence alone therefore cannot mean
    # that IK was authored.  Treat the presenter defaults as empty, while
    # retaining non-default or malformed values for fail-closed validation.
    raw_target = _get_attr(joint, ATTR_MMD_IK_TARGET) if present[ATTR_MMD_IK_TARGET] else None
    raw_target_index = (
        _get_attr(joint, ATTR_MMD_IK_TARGET_INDEX)
        if present[ATTR_MMD_IK_TARGET_INDEX]
        else None
    )
    raw_loop_count = _get_attr(joint, ATTR_MMD_IK_LOOP) if present[ATTR_MMD_IK_LOOP] else None
    raw_limit_angle = (
        _get_attr(joint, ATTR_MMD_IK_LIMIT_ANGLE)
        if present[ATTR_MMD_IK_LIMIT_ANGLE]
        else None
    )
    raw_links = _get_attr(joint, ATTR_MMD_IK_LINKS) if present[ATTR_MMD_IK_LINKS] else None
    if isinstance(raw_links, str):
        try:
            raw_links = json.loads(raw_links)
        except (TypeError, ValueError):
            pass

    has_nonempty_links = not (
        raw_links is None
        or raw_links == ""
        or (isinstance(raw_links, (list, tuple)) and not raw_links)
    )
    has_ik_payload = (
        raw_target not in (None, "")
        or raw_target_index not in (None, -1)
        or raw_loop_count is not None and raw_loop_count != 10
        or raw_limit_angle is not None and raw_limit_angle != 2.0
        or has_nonempty_links
    )
    if not has_ik_flag and not has_ik_payload:
        if present[ATTR_MMD_BONE_FLAGS]:
            return {"bone_flag": raw_flags}
        return {}

    metadata = {}
    if present[ATTR_MMD_BONE_FLAGS]:
        # Preserve the complete authored flag word.  The old IK-only slice
        # replaced this with a writer default and silently lost non-IK bits.
        metadata["bone_flag"] = raw_flags
    elif has_ik_flag:
        metadata["bone_flag"] = _PMX_DEFAULT_BONE_FLAGS | _PMX_IK_FLAG

    target_index = None
    if present[ATTR_MMD_IK_TARGET_INDEX]:
        target_index = _resolve_ik_bone_reference(
            raw_target_index, source_to_export, name_to_export
        )
        if raw_target not in (None, ""):
            name_index = _resolve_ik_bone_reference(
                raw_target, source_to_export, name_to_export
            )
            if target_index is None or name_index is None or target_index != name_index:
                target_index = None
    elif present[ATTR_MMD_IK_TARGET]:
        target_index = _resolve_ik_bone_reference(
            raw_target, source_to_export, name_to_export
        )
    if present[ATTR_MMD_IK_TARGET_INDEX] or present[ATTR_MMD_IK_TARGET]:
        metadata["ik_target_bone_index"] = target_index

    for payload_key, attr in (
        ("ik_loop_count", ATTR_MMD_IK_LOOP),
        ("ik_limit_angle", ATTR_MMD_IK_LIMIT_ANGLE),
    ):
        if present[attr]:
            metadata[payload_key] = {
                ATTR_MMD_IK_LOOP: raw_loop_count,
                ATTR_MMD_IK_LIMIT_ANGLE: raw_limit_angle,
            }[attr]

    if present[ATTR_MMD_IK_LINKS]:
        metadata["ik_links"] = _resolve_ik_links(
            raw_links, source_to_export, name_to_export
        )
    return metadata


def _collect_bones_from_joints(
    joints: list[str],
    bind_positions: Optional[dict[str, list[float]]] = None,
) -> tuple[list[dict], dict[str, int]]:
    """Collect exporter bones from MMD-tagged joints in metadata order."""

    def sort_key(joint):
        stored_index = _get_attr(joint, ATTR_MMD_BONE_INDEX)
        if stored_index is None:
            return (1, joint)
        return (0, int(stored_index))

    ordered = sorted(joints, key=sort_key)
    export_index_by_joint = {joint: index for index, joint in enumerate(ordered)}
    stored_to_export = {}
    for joint, index in export_index_by_joint.items():
        stored_index = _get_attr(joint, ATTR_MMD_BONE_INDEX)
        if stored_index is not None:
            stored_to_export[int(stored_index)] = index

    ik_source_to_export: dict[int, Optional[int]] = {}
    ik_name_to_export: dict[str, Optional[int]] = {}
    for joint, index in export_index_by_joint.items():
        stored_index = _get_attr(joint, ATTR_MMD_BONE_INDEX)
        if isinstance(stored_index, int) and not isinstance(stored_index, bool):
            if stored_index in ik_source_to_export and ik_source_to_export[stored_index] != index:
                ik_source_to_export[stored_index] = None
            else:
                ik_source_to_export[stored_index] = index
        aliases = (
            joint,
            joint.rsplit("|", 1)[-1],
            _get_attr(joint, ATTR_MMD_BONE_NAME),
            _get_attr(joint, ATTR_MMD_BONE_NAME_EN),
        )
        for alias in aliases:
            _register_bone_reference_alias(ik_name_to_export, alias, index)

    bones = []
    for joint in ordered:
        parent_index = -1
        stored_parent = _get_attr(joint, ATTR_MMD_BONE_PARENT_INDEX)
        if stored_parent is not None:
            parent_index = stored_to_export.get(int(stored_parent), -1)
        else:
            parent = (cmds.listRelatives(joint, parent=True, type="joint") or [None])[0]
            if parent in export_index_by_joint:
                parent_index = export_index_by_joint[parent]

        position = (bind_positions or {}).get(_joint_identity(joint))
        if position is None:
            position = cmds.xform(joint, query=True, worldSpace=True, translation=True)
        flags_present = cmds.attributeQuery(ATTR_MMD_BONE_FLAGS, node=joint, exists=True)
        raw_flags = _get_attr(joint, ATTR_MMD_BONE_FLAGS) if flags_present else None
        bone = {
            "name": _get_attr(joint, ATTR_MMD_BONE_NAME, joint.rsplit("|", 1)[-1]),
            "name_english": _get_attr(joint, ATTR_MMD_BONE_NAME_EN, ""),
            "position": _maya_to_mmd_vector(position),
            "parent_index": parent_index,
            "source_joint": joint,
        }
        bone.update(
            _collect_bone_semantic_metadata(
                joint,
                raw_flags,
                ik_source_to_export,
                ik_name_to_export,
            )
        )
        bone.update(
            _collect_ik_metadata(
                joint,
                ik_source_to_export,
                ik_name_to_export,
            )
        )
        bones.append(bone)
    return bones, export_index_by_joint


def _collect_skin_bones(skin_cluster: str) -> tuple[list[dict], dict[str, int]]:
    """Collect exporter bone dicts from skinCluster influences."""
    influences = cmds.skinCluster(skin_cluster, query=True, influence=True) or []
    return _collect_bones_from_joints(
        influences,
        bind_positions=_skin_bind_positions(skin_cluster),
    )


def _collect_model_bones(root: str) -> list[dict]:
    """Collect every MMD metadata joint below a model root, including zero-weight bones."""
    joints = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or []
    tagged_joints = [
        joint
        for joint in joints
        if cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=joint, exists=True)
    ]
    bones, _export_index_by_joint = _collect_bones_from_joints(tagged_joints)
    return bones


def _joint_export_index_from_dag_path(path: om.MDagPath, export_index_by_joint: dict[str, int]) -> int:
    """Return exporter bone index for an influence dag path."""
    candidates = [
        path.fullPathName(),
        path.partialPathName(),
        path.fullPathName().rsplit("|", 1)[-1],
        path.partialPathName().rsplit("|", 1)[-1],
    ]
    for candidate in candidates:
        if candidate in export_index_by_joint:
            return export_index_by_joint[candidate]
    raise KeyError(path.fullPathName())


def _normalize_export_skin_pairs(pairs: list[tuple[int, float]]) -> dict:
    """Normalize, trim, and format one vertex's exporter skin weights."""
    pairs = [(bone_index, float(weight)) for bone_index, weight in pairs if float(weight) > 1e-8]
    if not pairs:
        pairs = [(0, 1.0)]
    pairs.sort(key=lambda pair: pair[1], reverse=True)
    pairs = pairs[:4]
    total = sum(weight for _bone_index, weight in pairs)
    if total > 0.0:
        pairs = [(bone_index, weight / total) for bone_index, weight in pairs]
    if len(pairs) == 3:
        pairs.append((pairs[-1][0], 0.0))
    return {
        "bone_indices": [bone_index for bone_index, _weight in pairs],
        "bone_weights": [weight for _bone_index, weight in pairs],
    }


def _source_bone_index_map(bones: list[dict]) -> dict[int, int]:
    """Return unique imported PMX bone indices mapped to merged export indices."""
    source_to_export: dict[int, int | None] = {}
    for export_index, bone in enumerate(bones):
        source_joint = bone.get("source_joint")
        if not source_joint:
            continue
        source_index = _get_attr(source_joint, ATTR_MMD_BONE_INDEX)
        if isinstance(source_index, bool) or not isinstance(source_index, int):
            continue
        if source_index in source_to_export and source_to_export[source_index] != export_index:
            source_to_export[source_index] = None
        else:
            source_to_export[source_index] = export_index
    return {
        source_index: export_index
        for source_index, export_index in source_to_export.items()
        if export_index is not None
    }


def _remap_merged_vertex_bone_indices(
    vertex: dict,
    local_to_merged: dict[int, int],
    source_to_merged: Optional[dict[int, int]] = None,
) -> list[int]:
    """Resolve mesh-local skin indices or canonical PMX SDEF source indices."""
    indices = vertex.get("bone_indices", [0])
    is_sdef = vertex.get("weight_transform_type") == 3
    index_map = source_to_merged if is_sdef and source_to_merged is not None else local_to_merged
    try:
        return [index_map[index] for index in indices]
    except KeyError as exc:
        index_kind = "source PMX" if is_sdef else "mesh-local"
        raise ValueError(
            f"vertex references unresolved {index_kind} bone index {exc.args[0]}"
        ) from exc


_VERTEX_INDEXED_SEMANTIC_MORPH_TYPES = {
    "uv",
    "additional_uv1",
    "additional_uv2",
    "additional_uv3",
    "additional_uv4",
}


def _remap_vertex_indexed_morph_offsets(
    morphs: list[dict],
    output_indices_by_source: dict[int, list[int]],
    *,
    drop_unavailable: bool = False,
) -> list[dict]:
    """Map source-PMX UV morph indices onto collected output vertices.

    ``drop_unavailable`` is for edited meshes, whose vertices no longer map to
    the imported PMX: such offsets are left out with a warning.
    """

    remapped = []
    for morph in morphs:
        if morph.get("type") not in _VERTEX_INDEXED_SEMANTIC_MORPH_TYPES:
            remapped.append(morph)
            continue
        remapped_morph = dict(morph)
        remapped_offsets = []
        offset_by_output = {}
        dropped = 0
        for offset_index, offset in enumerate(morph.get("offsets", ())):
            source_index = offset.get("vertex_index") if isinstance(offset, dict) else None
            if isinstance(source_index, bool) or not isinstance(source_index, int):
                raise ValueError(
                    f"morph {morph.get('name')!r} offset {offset_index} "
                    "has invalid source vertex index"
                )
            output_indices = output_indices_by_source.get(source_index, ())
            if not output_indices:
                if drop_unavailable:
                    dropped += 1
                    continue
                raise ValueError(
                    f"morph {morph.get('name')!r} references unavailable source vertex "
                    f"{source_index}"
                )
            for output_index in output_indices:
                remapped_offset = dict(offset)
                remapped_offset["vertex_index"] = output_index
                previous = offset_by_output.get(output_index)
                if previous is not None:
                    previous_payload = {
                        key: value for key, value in previous.items() if key != "vertex_index"
                    }
                    current_payload = {
                        key: value for key, value in remapped_offset.items() if key != "vertex_index"
                    }
                    if previous_payload != current_payload:
                        raise ValueError(
                            f"morph {morph.get('name')!r} has conflicting offsets for "
                            f"welded output vertex {output_index}"
                        )
                    continue
                offset_by_output[output_index] = remapped_offset
                remapped_offsets.append(remapped_offset)
        if dropped:
            logger.warning(
                "UV morph %s: %d offsets were not exported because the mesh was edited after import",
                morph.get("name"), dropped,
            )
        remapped_morph["offsets"] = remapped_offsets
        remapped.append(remapped_morph)
    return remapped


def _collect_vertex_skin_weights_api(
    skin_cluster: str,
    shape: str,
    vertex_count: int,
    export_index_by_joint: dict[str, int],
) -> Optional[list]:
    """Collect all skin weights in one MFnSkinCluster.getWeights call."""
    try:
        selection = om.MSelectionList()
        selection.add(skin_cluster)
        skin_obj = selection.getDependNode(0)
        skin_fn = oma.MFnSkinCluster(skin_obj)

        shape_selection = om.MSelectionList()
        shape_selection.add(shape)
        shape_path = shape_selection.getDagPath(0)

        component_fn = om.MFnSingleIndexedComponent()
        component = component_fn.create(om.MFn.kMeshVertComponent)
        component_fn.addElements(list(range(vertex_count)))

        weights, influence_count = skin_fn.getWeights(shape_path, component)
        influence_count = int(influence_count)
        if influence_count <= 0 or len(weights) < vertex_count * influence_count:
            return None

        influence_export_indices = [
            _joint_export_index_from_dag_path(path, export_index_by_joint)
            for path in skin_fn.influenceObjects()
        ]
        if len(influence_export_indices) < influence_count:
            return None

        vertex_weights = []
        for vertex_index in range(vertex_count):
            offset = vertex_index * influence_count
            pairs = [
                (influence_export_indices[influence_index], float(weights[offset + influence_index]))
                for influence_index in range(influence_count)
            ]
            vertex_weights.append(_normalize_export_skin_pairs(pairs))
        return vertex_weights
    except Exception:
        return None


def _collect_vertex_skin_weights_cmds(
    skin_cluster: str,
    shape: str,
    vertex_count: int,
    export_index_by_joint: dict[str, int],
) -> list:
    """Collect skin weights via cmds.skinPercent fallback."""
    influences = cmds.skinCluster(skin_cluster, query=True, influence=True) or []
    influence_export_indices = [export_index_by_joint[joint] for joint in influences]
    vertex_weights = []
    for vertex_index in range(vertex_count):
        weights = cmds.skinPercent(
            skin_cluster,
            f"{shape}.vtx[{vertex_index}]",
            query=True,
            value=True,
        ) or []
        vertex_weights.append(_normalize_export_skin_pairs(list(zip(influence_export_indices, weights))))
    return vertex_weights


def _collect_vertex_skin_weights(skin_cluster: str, shape: str, vertex_count: int, export_index_by_joint: dict[str, int]) -> list:
    """Collect per-vertex exporter skinning fields from a skinCluster."""
    api_weights = _collect_vertex_skin_weights_api(skin_cluster, shape, vertex_count, export_index_by_joint)
    if api_weights is not None:
        return api_weights
    return _collect_vertex_skin_weights_cmds(skin_cluster, shape, vertex_count, export_index_by_joint)


def _blendshape_aliases_by_index(blend_shape: str) -> dict[int, str]:
    """Return target index -> alias name for a blendShape node."""
    aliases = {}
    flat = cmds.aliasAttr(blend_shape, query=True) or []
    for alias, attr in zip(flat[0::2], flat[1::2]):
        if "[" not in attr or "]" not in attr:
            continue
        try:
            index = int(attr.rsplit("[", 1)[1].split("]", 1)[0])
        except ValueError:
            continue
        aliases[index] = alias
    return aliases


def _blendshape_stored_entries(blend_shape: str) -> dict[int, dict]:
    """Return blendShape target metadata stored by MorphConverter."""
    if not cmds.attributeQuery(ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON, node=blend_shape, exists=True):
        return {}
    try:
        raw = cmds.getAttr(f"{blend_shape}.{ATTR_MMD_BLENDSHAPE_MORPH_NAMES_JSON}") or "{}"
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    entries = parse_blendshape_morph_entries(parsed)
    if not isinstance(parsed, dict):
        return entries

    # Keep the original index value so grouped exports can reject bools and
    # other non-integer provenance instead of accepting parser coercion.
    for key, raw_entry in parsed.items():
        try:
            target_index = int(key)
        except (TypeError, ValueError):
            continue
        if target_index in entries and isinstance(raw_entry, dict) and "index" in raw_entry:
            entries[target_index]["index"] = raw_entry["index"]
    return entries


def _blendshape_stored_names(blend_shape: str) -> dict[int, str]:
    """Return target index -> raw PMX morph name stored by MorphConverter."""
    return {
        index: str(entry["name"])
        for index, entry in _blendshape_stored_entries(blend_shape).items()
    }


def _blendshape_target_indices(blend_shape: str) -> list[int]:
    """Return deterministic target indices from aliases, stored names, and weight plugs."""
    indices = set(_blendshape_aliases_by_index(blend_shape))
    indices.update(_blendshape_stored_names(blend_shape))
    try:
        indices.update(int(index) for index in (cmds.getAttr(f"{blend_shape}.w", multiIndices=True) or []))
    except Exception:
        pass
    return sorted(indices)


def _blendshape_geometry_index(blend_shape: str, shape: str) -> int:
    """Return the blendShape logical geometry index for *shape*."""
    geometries = cmds.blendShape(blend_shape, query=True, geometry=True) or []
    geometry_indices = cmds.blendShape(blend_shape, query=True, geometryIndices=True) or []
    if len(geometries) != len(geometry_indices):
        raise ValueError(
            f"blendShape '{blend_shape}' returned mismatched geometry names and indices"
        )

    shape_paths = set(cmds.ls(shape, long=True) or [shape])
    for geometry, geometry_index in zip(geometries, geometry_indices):
        if shape_paths.intersection(cmds.ls(geometry, long=True) or [geometry]):
            return int(geometry_index)
    raise ValueError(f"blendShape '{blend_shape}' has no geometry entry for shape '{shape}'")


def _stored_blendshape_target_offsets(
    blend_shape: str,
    shape: str,
    geometry_index: int,
    target_index: int,
    vertex_count: int,
    vertex_offset: int,
) -> list[dict]:
    """Read one full-weight target's sparse saved deltas without evaluating the DG."""
    group = f"{blend_shape}.inputTarget[{geometry_index}].inputTargetGroup[{target_index}]"
    item_indices = cmds.getAttr(f"{group}.inputTargetItem", multiIndices=True) or []
    if not item_indices and target_index in _blendshape_target_indices(blend_shape):
        # Weight indices are shared by all geometries on a blendShape, but a
        # target group need not exist for every geometry.
        return []
    if 6000 not in item_indices:
        raise ValueError(
            f"blendShape '{blend_shape}' target {target_index} geometry {geometry_index} "
            "has no full-weight inputTargetItem[6000]"
        )

    item = f"{group}.inputTargetItem[6000]"
    points = cmds.getAttr(f"{item}.inputPointsTarget")
    components = cmds.getAttr(f"{item}.inputComponentsTarget")
    if points is None and components is None:
        return []
    points = points or []
    components = components or []
    qualified_components = [
        component if ".vtx[" in component else f"{shape}.{component}"
        for component in components
    ]
    flattened = cmds.ls(qualified_components, flatten=True) or []
    if len(points) != len(flattened):
        raise ValueError(
            f"blendShape '{blend_shape}' target {target_index} geometry {geometry_index} "
            f"has {len(points)} points but {len(flattened)} components"
        )

    offsets = []
    for point, component in zip(points, flattened):
        try:
            vertex_index = int(component.rsplit(".vtx[", 1)[1].split("]", 1)[0])
        except (IndexError, ValueError) as exc:
            raise ValueError(
                f"blendShape '{blend_shape}' target {target_index} geometry {geometry_index} "
                f"has invalid vertex component '{component}'"
            ) from exc
        if not 0 <= vertex_index < vertex_count:
            raise ValueError(
                f"blendShape '{blend_shape}' target {target_index} geometry {geometry_index} "
                f"references out-of-range vertex {vertex_index}"
            )
        try:
            delta = [float(point[axis]) for axis in range(3)]
        except (IndexError, TypeError, ValueError) as exc:
            raise ValueError(
                f"blendShape '{blend_shape}' target {target_index} geometry {geometry_index} "
                f"has invalid point data {point!r}"
            ) from exc
        if all(abs(value) <= 1e-8 for value in delta):
            continue
        offsets.append({
            "vertex_index": vertex_index + vertex_offset,
            "position_offset": _maya_to_mmd_vector(delta),
        })
    return offsets


def _collect_vertex_morphs(shape: str, vertex_offset: int = 0) -> list[dict]:
    """Collect PMX VertexMorph dicts from blendShape targets on *shape*.

    The importer applies PMX vertex offsets in Maya mesh space by negating Z.
    Export inverts that local target delta back to PMX offset space.
    """
    vertex_count = int(cmds.polyEvaluate(shape, vertex=True))
    morphs = []

    for blend_shape in _find_blend_shapes(shape):
        target_indices = _blendshape_target_indices(blend_shape)
        if not target_indices:
            continue

        aliases = _blendshape_aliases_by_index(blend_shape)
        stored_entries = _blendshape_stored_entries(blend_shape)
        stored_names = {
            index: str(entry["name"])
            for index, entry in stored_entries.items()
        }
        geometry_index = _blendshape_geometry_index(blend_shape, shape)
        for target_index in target_indices:
            offsets = _stored_blendshape_target_offsets(
                blend_shape,
                shape,
                geometry_index,
                target_index,
                vertex_count,
                vertex_offset,
            )
            # A source PMX vertex morph may intentionally have no offsets.
            # Keep its authored index so Group/Flip references stay aligned.
            if not offsets and "index" not in stored_entries.get(target_index, {}):
                continue

            morph_name = stored_names.get(target_index) or aliases.get(target_index) or f"VertexMorph{target_index}"
            morph_payload = {
                "type": "vertex",
                "name": morph_name,
                "name_english": morph_name,
                "panel": 4,
                "offsets": offsets,
            }
            stored_entry = stored_entries.get(target_index, {})
            if "index" in stored_entry:
                morph_payload["index"] = stored_entry["index"]
            morphs.append(morph_payload)

    return morphs


def _make_material_dict(mat_name: str) -> dict:
    """Return a minimal material dict with the given name (without ``face_count``)."""
    return {
        "name": mat_name,
        "diffuse": [0.8, 0.8, 0.8, 1.0],
        "specular": [0.5, 0.5, 0.5],
        "specular_coefficient": 5.0,
        "ambient": [0.3, 0.3, 0.3],
        "draw_flag": 0x01 | 0x02 | 0x10,
        "edge_color": [0.0, 0.0, 0.0, 1.0],
        "edge_size": 1.0,
        "texture_index": -1,
        "sphere_texture_index": -1,
        "sphere_mode": 0,
        "shared_toon_flag": 0,
        "toon_texture_index": -1,
        "memo": "",
    }


def _read_shader_attr(shader: str, attr: str) -> tuple[bool, object]:
    """Read one custom shader attribute without manufacturing a fallback value."""
    if not cmds.attributeQuery(attr, node=shader, exists=True):
        return False, None
    value = cmds.getAttr(f"{shader}.{attr}")
    return value is not None, value


def _read_shader_scalar(shader: str, attr: str, converter) -> tuple[bool, object]:
    """Read and convert a scalar shader attribute, treating malformed data as missing."""
    if converter is int:
        return _read_shader_integer(shader, attr)
    present, value = _read_shader_attr(shader, attr)
    if not present:
        return False, None
    try:
        return True, converter(value)
    except (TypeError, ValueError):
        return False, None


def _shader_texture_provenance(shader: str) -> tuple[bool, str | None]:
    """Return whether a main texture file node is connected and its source path."""
    try:
        from mmd_tools.core import maya_material_utils

        file_node = maya_material_utils.find_material_texture_file_node(shader)
        if not file_node:
            return False, None
        return True, maya_material_utils.get_mmd_original_texture_path(file_node)
    except Exception:
        # A tagged shader must not lose a connected texture merely because
        # provenance inspection failed. Treat the connection as unknown and
        # let the writer-facing validator reject the incomplete semantics.
        return True, None


def _read_shader_texture_path(
    shader: str,
    attr: str,
    *,
    resolve_file_node: bool = False,
) -> tuple[bool, str | None, bool]:
    """Read a texture path without exporting a Maya-resolved absolute path."""
    present, value = _read_shader_scalar(shader, attr, str)
    if present and not value:
        connected, _ = _shader_texture_provenance(shader) if resolve_file_node else (False, None)
        return False, None, connected
    if not present:
        if not resolve_file_node:
            return False, None, False
        connected, original_path = _shader_texture_provenance(shader)
        return bool(original_path), original_path, connected
    if not (Path(value).is_absolute() or PureWindowsPath(value).is_absolute()):
        return present, value, False
    if not resolve_file_node:
        return False, value, False

    connected, original_path = _shader_texture_provenance(shader)
    return bool(original_path), original_path or value, connected


def _read_shader_integer(shader: str, attr: str) -> tuple[bool, int | None]:
    """Read an integer attribute without silently truncating fractional values."""
    present, value = _read_shader_attr(shader, attr)
    if not present or isinstance(value, bool):
        return False, None
    try:
        numeric_value = float(value)
    except (TypeError, ValueError, OverflowError):
        return False, None
    if not numeric_value.is_integer():
        return False, None
    return True, int(numeric_value)


def _read_shader_vector(shader: str, attr: str, size: int) -> tuple[bool, list[float] | None]:
    """Read a Maya vector attribute in either flat or single-item nested form."""
    present, value = _read_shader_attr(shader, attr)
    if not present:
        return False, None
    if isinstance(value, (list, tuple)) and len(value) == 1 and isinstance(value[0], (list, tuple)):
        value = value[0]
    try:
        if len(value) != size:
            return False, None
        return True, [float(component) for component in value]
    except (TypeError, ValueError):
        return False, None


def _collect_mmd_material_dict(shader: str) -> dict:
    """Read persisted PMX semantic values from an MMD-tagged shader.

    Missing semantic values are omitted instead of being replaced with the
    ordinary Maya/default material values.  ``semantic_missing`` is kept in a
    stable order so later validation can distinguish incomplete authoring from
    an authored PMX default.
    """
    material = {}
    semantic_missing = []

    material_index_present, material_index = _read_shader_attr(
        shader,
        ATTR_MMD_MATERIAL_INDEX,
    )
    if (
        material_index_present
        and isinstance(material_index, int)
        and not isinstance(material_index, bool)
        and material_index >= 0
    ):
        material["source_material_index"] = material_index
    else:
        semantic_missing.append("source_material_index")

    string_fields = [("name", ATTR_MMD_MATERIAL_NAME)]
    string_fields.append(("name_english", ATTR_MMD_MATERIAL_NAME_EN))
    for payload_key, attr in string_fields:
        present, value = _read_shader_scalar(shader, attr, str)
        if present:
            material[payload_key] = value
        else:
            semantic_missing.append(payload_key)

    diffuse_present, diffuse = _read_shader_vector(shader, ATTR_MMD_DIFFUSE_COLOR, 3)
    alpha_present, diffuse_alpha = _read_shader_scalar(shader, ATTR_MMD_DIFFUSE_ALPHA, float)
    if diffuse_present and alpha_present:
        material["diffuse"] = diffuse + [diffuse_alpha]
    else:
        semantic_missing.append("diffuse")

    vector_fields = (
        ("specular", ATTR_MMD_SPECULAR_COLOR),
        ("ambient", ATTR_MMD_AMBIENT_COLOR),
    )
    for payload_key, attr in vector_fields:
        present, value = _read_shader_vector(shader, attr, 3)
        if present:
            material[payload_key] = value
        else:
            semantic_missing.append(payload_key)

    scalar_fields = [("specular_coefficient", ATTR_MMD_SHININESS, float)]
    scalar_fields.extend(
        (
            ("draw_flag", ATTR_MMD_DRAW_FLAGS, int),
            ("edge_size", ATTR_MMD_EDGE_SIZE, float),
            ("texture_index", ATTR_MMD_TEXTURE_INDEX, int),
            ("sphere_texture_index", ATTR_MMD_SPHERE_TEXTURE_INDEX, int),
            ("sphere_mode", ATTR_MMD_SPHERE_MODE, int),
            ("shared_toon_flag", ATTR_MMD_SHARED_TOON_FLAG, int),
            ("toon_texture_index", ATTR_MMD_TOON_TEXTURE_INDEX, int),
            ("memo", ATTR_MMD_MEMO, str),
        )
    )
    for payload_key, attr, converter in scalar_fields:
        present, value = _read_shader_scalar(shader, attr, converter)
        if present:
            material[payload_key] = value
        else:
            semantic_missing.append(payload_key)

    edge_present, edge_color = _read_shader_vector(shader, ATTR_MMD_EDGE_COLOR, 3)
    edge_alpha_present, edge_alpha = _read_shader_scalar(shader, ATTR_MMD_EDGE_ALPHA, float)
    if edge_present and edge_alpha_present:
        material["edge_color"] = edge_color + [edge_alpha]
    else:
        semantic_missing.append("edge_color")

    # These paths are provenance only.  No texture table or index remapping is
    # inferred from them in this collector slice.
    texture_present, texture_path, texture_connected = _read_shader_texture_path(
        shader,
        "mmd_texture_path",
        resolve_file_node=True,
    )
    sphere_present, sphere_path, _ = _read_shader_texture_path(shader, ATTR_MMD_SPHERE_PATH)
    toon_present = False
    toon_path = None
    if material.get("shared_toon_flag") == 0:
        toon_present, toon_path, _ = _read_shader_texture_path(shader, ATTR_MMD_TOON_PATH)
    if not texture_present and (texture_path or texture_connected):
        semantic_missing.append("texture_path")
    if not sphere_present and sphere_path:
        semantic_missing.append("sphere_texture_path")
    if not toon_present and toon_path:
        semantic_missing.append("toon_texture_path")
    if texture_present:
        material["texture_path"] = texture_path
        if texture_connected and material.get("texture_index") == -1:
            # A newly authored file connection has valid provenance but no
            # imported PMX table slot yet. Omitting the sentinel lets the
            # root-level table builder allocate one without reinterpreting
            # unrelated path + -1 metadata as textured.
            material.pop("texture_index", None)
    if sphere_present:
        material["sphere_texture_path"] = sphere_path
    if toon_present:
        material["toon_texture_path"] = toon_path
    if texture_present and (
        not isinstance(material.get("texture_index"), int)
        or material["texture_index"] < 0
    ) and "texture_table" not in semantic_missing:
        semantic_missing.append("texture_table")
    if sphere_present and (
        not isinstance(material.get("sphere_texture_index"), int)
        or material["sphere_texture_index"] < 0
    ) and "texture_table" not in semantic_missing:
        semantic_missing.append("texture_table")

    # Root-level table resolution restores these authored indices later;
    # shared toon indices are built-in PMX values and remain usable.
    texture_reference_fields = _PMX_TEXTURE_REFERENCE_FIELDS
    texture_table_missing = False
    for payload_key, source_key in texture_reference_fields:
        value = material.get(payload_key)
        if not isinstance(value, int) or value < 0:
            continue
        if payload_key == "toon_texture_index" and material.get("shared_toon_flag") == 1:
            continue
        material[source_key] = material.pop(payload_key)
        texture_table_missing = True
    if texture_table_missing and "texture_table" not in semantic_missing:
        semantic_missing.append("texture_table")

    material["semantic_missing"] = semantic_missing
    return material


def _collect_shader_material_dict(sg_node_name: str) -> dict:
    """Collect one SG material, preserving legacy behavior for untagged shaders."""
    shaders = cmds.listConnections(f"{sg_node_name}.surfaceShader") or []
    if not shaders:
        return _make_material_dict(sg_node_name)

    shader = shaders[0]
    tagged, tag_value = _read_shader_attr(shader, ATTR_MMD_MATERIAL)
    if tagged and bool(tag_value):
        return _collect_mmd_material_dict(shader)
    material = _make_material_dict(_resolve_shader_name(sg_node_name, shader=shader))
    for attr in ("baseColor", "color"):
        if not cmds.attributeQuery(attr, node=shader, exists=True):
            continue
        plug = f"{shader}.{attr}"
        file_nodes = cmds.listConnections(plug, source=True, destination=False, type="file")
        if file_nodes:
            path = maya_material_utils.get_mmd_original_texture_path(file_nodes[0]) or cmds.getAttr(
                f"{file_nodes[0]}.fileTextureName"
            )
            material["diffuse"] = [1.0, 1.0, 1.0, 1.0]
            if path:
                # The texture table assigns the index.
                material["texture_path"] = path
                del material["texture_index"]
        elif cmds.listConnections(plug, source=True, destination=False):
            logger.warning(
                "The color of material %s is not exported: only a file texture "
                "connected directly to it is supported.", shader,
            )
        else:
            color = cmds.getAttr(f"{shader}.{attr}")
            if isinstance(color, (list, tuple)) and len(color) == 1 and len(color[0]) == 3:
                material["diffuse"] = [*(float(value) for value in color[0]), 1.0]
        break
    return material


def _index_unregistered_materials(root: str, materials: list[dict]) -> None:
    """Give materials added outside the model registry the next PMX indices.

    Includes duplicated MMD shaders, which carry a copy of the original index.
    """
    try:
        members = list_model_registry_members(root, "material")
    except ModelRegistryError:
        # Reported by the authoring metadata reader when it matters.
        members = None
    if not members:
        return
    registered = set(cmds.ls(members, long=True) or [])
    new_index_by_group: dict[str, int] = {}
    for material in materials:
        group = material.get(_SOURCE_MATERIAL_BINDING_KEY, "")
        shaders = cmds.listConnections(f"{group}.surfaceShader") if group else None
        if registered.intersection(cmds.ls(shaders, long=True) if shaders else ()):
            continue
        material["source_material_index"] = new_index_by_group.setdefault(
            group, len(registered) + len(new_index_by_group)
        )
        material["unregistered"] = True
    # A copied index marked its original as ambiguous; that is now resolved.
    for material in materials:
        if "source_material_index" in material and material.get("semantic_missing"):
            material["semantic_missing"] = [
                field for field in material["semantic_missing"] if field != "source_material_index"
            ]


def _resolve_shader_name(sg_node_name: str, shader: Optional[str] = None) -> str:
    """Return the display name for the shader connected to a shadingEngine node.

    Reads ``mmd_material_name`` if the attribute is present; otherwise falls
    back to the shader node name.  Falls back to *sg_node_name* when no
    ``surfaceShader`` connection exists.
    """
    if shader is None:
        shaders = cmds.listConnections(f"{sg_node_name}.surfaceShader") or []
        if not shaders:
            return sg_node_name
        shader = shaders[0]
    if cmds.attributeQuery(ATTR_MMD_MATERIAL_NAME, node=shader, exists=True):
        val = cmds.getAttr(f"{shader}.{ATTR_MMD_MATERIAL_NAME}")
        if val:
            return val
    return shader


def _order_material_groups_by_source_index(
    material_groups: list[tuple[dict, list[list[int]]]],
) -> list[tuple[dict, list[list[int]]]]:
    """Order material/face groups by canonical PMX source material index.

    The source index is authoritative only when every PMX material group has
    a valid, distinct, non-negative integer index.  Otherwise the supplied
    order is retained.  Duplicate valid indices are marked as missing so the
    validator can reject the ambiguous provenance without silently remapping
    either material or face group.
    """
    source_indices = [
        material.get("source_material_index")
        for material, _group_faces in material_groups
    ]
    indices_are_valid = (
        source_indices
        and all(
            isinstance(source_index, int)
            and not isinstance(source_index, bool)
            and source_index >= 0
            and "source_material_index"
            not in (material.get("semantic_missing") or [])
            for (material, _group_faces), source_index in zip(material_groups, source_indices)
        )
    )
    if indices_are_valid and len(set(source_indices)) == len(source_indices):
        return sorted(material_groups, key=lambda group: group[0]["source_material_index"])

    if indices_are_valid:
        duplicate_indices = {
            source_index
            for source_index in source_indices
            if source_indices.count(source_index) > 1
        }
        for material, _group_faces in material_groups:
            if material.get("source_material_index") not in duplicate_indices:
                continue
            semantic_missing = list(material.get("semantic_missing") or [])
            if "source_material_index" not in semantic_missing:
                semantic_missing.append("source_material_index")
            material["semantic_missing"] = semantic_missing

    return material_groups


_SOURCE_MATERIAL_BINDING_KEY = "_source_shading_engine"


def _coalesce_repeated_material_groups(
    material_groups: list[tuple[dict, list[list[int]]]],
) -> list[tuple[dict, list[list[int]]]]:
    """Merge repeated PMX material groups only when their Maya binding agrees.

    One shadingEngine can be assigned to faces on several mesh shapes.  Maya
    reports that assignment once per shape, while PMX expects one material
    record whose face count covers every assigned face.  Repeated source
    indices are therefore safe to merge only when both the shadingEngine
    identity and the complete semantic payload are identical.  Ambiguous
    duplicates are left intact for ``_order_material_groups_by_source_index``
    to mark fail-closed.
    """
    result: list[tuple[dict, list[list[int]]]] = []
    first_group_by_index: dict[int, int] = {}
    for group in material_groups:
        material = group[0]
        source_index = material.get("source_material_index")
        is_valid = (
            isinstance(source_index, int)
            and not isinstance(source_index, bool)
            and source_index >= 0
            and "source_material_index" not in (material.get("semantic_missing") or [])
        )
        if not is_valid or source_index not in first_group_by_index:
            if is_valid:
                first_group_by_index[source_index] = len(result)
            result.append(group)
            continue

        first_position = first_group_by_index[source_index]
        first_material, first_faces = result[first_position]
        binding = first_material.get(_SOURCE_MATERIAL_BINDING_KEY)
        ignored = {"face_count", _SOURCE_MATERIAL_BINDING_KEY}
        if (
            not isinstance(binding, str)
            or not binding
            or material.get(_SOURCE_MATERIAL_BINDING_KEY) != binding
            or {key: value for key, value in material.items() if key not in ignored}
            != {key: value for key, value in first_material.items() if key not in ignored}
        ):
            result.append(group)
            continue

        combined_material = dict(first_material)
        combined_material["face_count"] += material["face_count"]
        result[first_position] = (combined_material, [*first_faces, *group[1]])
    return result


def _strip_material_binding_provenance(materials: list[dict]) -> None:
    """Remove collector-private Maya binding identities from export payloads."""
    for material in materials:
        material.pop(_SOURCE_MATERIAL_BINDING_KEY, None)


def _material_face_groups(
    materials: list[dict],
    faces: list[list[int]],
) -> list[tuple[dict, list[list[int]]]] | None:
    """Pair contiguous polygon faces with materials using their index counts.

    ``collect_from_mesh`` stores each material's fan-triangulated index count,
    while ``faces`` stores the original polygon vertex lists.  Return ``None``
    for an inconsistent payload so a model-root merge can retain its existing
    safe order rather than guessing a material/face correspondence.
    """
    groups = []
    face_index = 0
    for material in materials:
        face_count = material.get("face_count")
        if isinstance(face_count, bool) or not isinstance(face_count, int) or face_count < 0:
            return None

        group_faces = []
        index_count = 0
        while face_index < len(faces) and index_count < face_count:
            face = faces[face_index]
            group_faces.append(face)
            index_count += max(0, len(face) - 2) * 3
            face_index += 1
        if index_count != face_count:
            return None
        groups.append((material, group_faces))

    if face_index != len(faces):
        return None
    return groups


def _collect_materials_per_face(shape: str, fn, polygons: list[list[int]]) -> tuple:
    """Return ``(materials, faces)`` with polygons grouped by per-face material.

    Uses ``MFnMesh.getConnectedShaders`` to obtain the per-polygon shading-group
    assignment for instance 0.  Materials are ordered by first polygon
    occurrence so the output is deterministic, except that a complete set of
    PMX-tagged groups with distinct ``source_material_index`` values is ordered
    by that source provenance.  Each material dict has ``face_count`` set to the
    fan-triangulated index count for its polygon group.

    All materials reference the same global vertex array.

    Args:
        shape: Mesh shape node name.
        fn: ``MFnMesh`` handle for *shape*.
        polygons: Output vertex indices of every polygon, in polygon order.

    Returns:
        Tuple ``(materials, faces)`` where *faces* is a flat list of polygon
        vertex-index lists ordered contiguously per material.
    """
    import maya.api.OpenMaya as om

    num_polys = fn.numPolygons
    shading_groups_obj, poly_shader_indices = fn.getConnectedShaders(0)

    if len(shading_groups_obj) == 0:
        # No shaders on this mesh — return one default material for all faces.
        faces = [list(reversed(polygon)) for polygon in polygons]
        mat = _make_material_dict("Default")
        mat["face_count"] = sum(max(0, len(f) - 2) * 3 for f in faces)
        return [mat], faces

    dep_fn = om.MFnDependencyNode()
    sg_names = []
    for sg_obj in shading_groups_obj:
        dep_fn.setObject(sg_obj)
        sg_names.append(dep_fn.name())

    # When the whole object shares one shader Maya returns an empty index array.
    if len(poly_shader_indices) == 0:
        poly_sg_keys = [sg_names[0]] * num_polys
    else:
        poly_sg_keys = []
        for poly_id in range(num_polys):
            idx = int(poly_shader_indices[poly_id])
            # idx == -1 or out of range means unassigned (rare but guard it).
            poly_sg_keys.append(sg_names[idx] if 0 <= idx < len(sg_names) else "__unassigned__")

    # Group polygons by SG in order of first occurrence.
    mat_order = []
    poly_by_sg = {}
    for poly_id, sg_key in enumerate(poly_sg_keys):
        if sg_key not in poly_by_sg:
            poly_by_sg[sg_key] = []
            mat_order.append(sg_key)
        poly_by_sg[sg_key].append(poly_id)

    material_groups = []
    for sg_key in mat_order:
        poly_ids = poly_by_sg[sg_key]
        group_faces = [polygons[i] for i in poly_ids]
        mat = (
            _make_material_dict("Default")
            if sg_key == "__unassigned__"
            else _collect_shader_material_dict(sg_key)
        )
        if sg_key != "__unassigned__":
            mat[_SOURCE_MATERIAL_BINDING_KEY] = sg_key
        group_faces = [list(reversed(face)) for face in group_faces]
        mat["face_count"] = sum(max(0, len(f) - 2) * 3 for f in group_faces)

        material_groups.append((mat, group_faces))

    material_groups = _order_material_groups_by_source_index(material_groups)

    materials = []
    faces = []
    for mat, group_faces in material_groups:
        materials.append(mat)
        faces.extend(group_faces)

    return materials, faces


class ExportSceneCollector:
    """Collect minimum PMX-compatible data from Maya polygon meshes.

    This is a *minimum* collector: it captures per-vertex positions, normals,
    UVs (splitting vertices at UV seams and hard edges), polygon connectivity, per-face
    material assignment, skinCluster weights, vertex blendShape morphs, and
    root-level bone/material morph metadata.  It converts positions, normals,
    and face winding back to MMD basis.  Spatial scene values are already stored
    in effective PMX units by the importer.

    Example::

        collector = ExportSceneCollector()
        maya_data = collector.collect_from_mesh("pCubeTransform")
        exporter = PmxExporter()
        exporter.export_pmx_model("/tmp/out.pmx", maya_data)
    """

    def collect(self, options: dict) -> dict:
        """Collect model data from common export options.

        ``target_model`` / ``model_root`` collect all descendant meshes.
        ``target_mesh`` / ``export_mesh`` / ``mesh`` collect a single mesh.
        """
        model_root = options.get("target_model") or options.get("model_root")
        if model_root:
            return self.collect_from_model_root(model_root)
        else:
            target_mesh = options.get("target_mesh") or options.get("export_mesh") or options.get("mesh")
            if not target_mesh:
                raise ValueError("ExportSceneCollector requires target_model, model_root, or target_mesh")
            return self.collect_from_mesh(target_mesh)

    def collect_from_mesh(
        self,
        transform_or_shape: str,
        *,
        _resolve_texture_table: bool = True,
        _preserve_material_bindings: bool = False,
        expected_additional_uv_count: int | None = None,
    ) -> dict:
        """Collect scene data from a single polygon mesh transform or shape.

        Coordinate system: Maya world-space (Y-up, right-handed, units in cm).
        No MMD basis conversion is applied.  All vertices receive ``bone_indices
        = [0]`` (BDEF1) so that the default root bone created by the exporter is
        valid.

        Per-face material assignment is preserved: polygons are grouped by their
        shading-group in first-occurrence order, and ``faces`` in the returned
        dict reflects that grouping so that each material's ``face_count`` covers
        a contiguous block of triangulated indices.

        Args:
            transform_or_shape: Transform or mesh shape node name.
            _resolve_texture_table: Resolve complete PMX material texture
                provenance for direct collection.  Model-root collection
                disables this until all mesh materials have been merged.
            _preserve_material_bindings: Retain collector-private shadingEngine
                provenance for model-root material coalescing.
            expected_additional_uv_count: Optional PMX channel count recorded on
                an imported model root.  A missing or mismatched mesh payload
                is treated as semantic loss when this is non-zero.

        Returns:
            Dict with keys ``model_name``, ``vertices``, ``faces``,
            ``materials``, ``bones`` (``None`` → exporter creates root bone)
            suitable for ``PmxExporter.export_pmx_model``.

        Raises:
            ValueError: If no polygon mesh shape is found under the node.
        """
        import maya.api.OpenMaya as om

        shape = _get_mesh_shape(transform_or_shape)

        # Derive transform for model_name lookup
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        transform = parents[0] if parents else shape

        model_name = _get_model_name(transform)

        # Build MFnMesh handle
        sel = om.MSelectionList()
        sel.add(shape)
        dag = sel.getDagPath(0)
        fn = om.MFnMesh(dag)

        vertex_count = fn.numVertices
        skin_cluster = _find_skin_cluster(shape)
        bones = None
        skin_weights = None
        if skin_cluster:
            bones, export_index_by_joint = _collect_skin_bones(skin_cluster)
            skin_weights = _collect_vertex_skin_weights(skin_cluster, shape, vertex_count, export_index_by_joint)

        with _neutral_blend_shapes(shape):
            if skin_cluster:
                points, corner_normals = _skin_input_geometry(skin_cluster, dag, fn)
            else:
                points = fn.getPoints(om.MSpace.kWorld)
                corner_normals = _authored_corner_normals(fn, om.MSpace.kWorld)

        face_vertex_counts, vertex_ids = fn.getVertices()
        corner_outputs, output_sources, uvs, normals = _split_vertices_by_corner(
            vertex_count,
            vertex_ids,
            _corner_uvs(fn, len(vertex_ids)),
            corner_normals,
        )
        polygons = []
        corner_offset = 0
        for corner_count in face_vertex_counts:
            polygons.append(corner_outputs[corner_offset:corner_offset + corner_count])
            corner_offset += corner_count

        additional_uv_values, additional_uv_error = _read_additional_uv_storage(
            transform,
            shape,
            vertex_count,
            expected_additional_uv_count,
        )
        vertices = []
        for i, uv, n in zip(output_sources, uvs, normals):
            p = points[i]
            vertex_data = {
                "position": _maya_to_mmd_vector([p.x, p.y, p.z]),
                "normal": _maya_to_mmd_vector([n.x, n.y, n.z]),
                "uv": [uv[0], uv[1]],
                "bone_indices": skin_weights[i]["bone_indices"] if skin_weights else [0],
                "bone_weights": skin_weights[i]["bone_weights"] if skin_weights else [],
            }
            if additional_uv_values is not None:
                vertex_data["additional_uvs"] = additional_uv_values[i]
            semantic_missing = [error for error in (additional_uv_error,) if error]
            if semantic_missing:
                vertex_data["semantic_missing"] = semantic_missing
            vertices.append(vertex_data)

        # Collect per-face material assignments and group faces contiguously.
        materials, faces = _collect_materials_per_face(shape, fn, polygons)

        morphs = _collect_vertex_morphs(shape)
        split_outputs: dict[int, list[int]] = {}
        for output_index in range(vertex_count, len(output_sources)):
            split_outputs.setdefault(output_sources[output_index], []).append(output_index)
        for morph in morphs:
            morph["offsets"].extend(
                [
                    {**offset, "vertex_index": output_index}
                    for offset in morph["offsets"]
                    for output_index in split_outputs.get(offset["vertex_index"], ())
                ]
            )

        model_data = {
            "model_name": model_name,
            "vertices": vertices,
            "faces": faces,
            "materials": materials,
            # None → exporters auto-create a default root bone at origin
            "bones": bones,
            "morphs": morphs,
        }
        if _preserve_material_bindings:
            source_vertex_indices = _mesh_source_vertex_indices(transform, shape, vertex_count)
            if _source_vertex_map_is_stale(transform, shape, vertex_count):
                model_data["_source_vertices_stale"] = True
                source_vertex_aliases = [[] for _ in range(vertex_count)]
            else:
                source_vertex_aliases = _mesh_source_vertex_aliases(transform, shape, vertex_count)
            model_data["_source_vertex_indices"] = [source_vertex_indices[i] for i in output_sources]
            model_data["_source_vertex_aliases"] = [source_vertex_aliases[i] for i in output_sources]
        soft_body_payload = _read_soft_body_payload(transform, shape)
        if soft_body_payload is not None:
            model_data["soft_bodies"] = soft_body_payload
        if _resolve_texture_table:
            _apply_texture_table(model_data, None)
        if not _preserve_material_bindings:
            _strip_material_binding_provenance(materials)
        return model_data

    def collect_from_model_root(self, root: str) -> dict:
        """Collect and merge all polygon meshes below an MMD model root.

        This keeps the same minimum-slice limitations as ``collect_from_mesh``:
        world-space geometry is converted back to MMD basis. Material groups remain paired
        with their global-index-adjusted faces; complete PMX source material
        provenance restores their canonical order after the merge.
        """
        shapes = _list_export_mesh_shapes(root)
        if not shapes:
            raise ValueError(f"No mesh shapes found under model root '{root}'")

        merged_vertices = []
        merged_faces = []
        merged_materials = []
        merged_material_groups = []
        can_reorder_material_groups = True
        merged_bones = _collect_model_bones(root)
        vertex_morphs_by_name = {}
        global_bone_by_key = {
            _joint_identity(bone["source_joint"]): index
            for index, bone in enumerate(merged_bones)
            if bone.get("source_joint")
        }
        source_bone_to_global = _source_bone_index_map(merged_bones)
        output_indices_by_source: dict[int, list[int]] = {}
        source_vertices_stale = False
        vertex_offset = 0
        expected_additional_uv_count = _get_attr(
            root,
            ATTR_MMD_PMX_ADDITIONAL_UV_COUNT,
            None,
        )
        if isinstance(expected_additional_uv_count, bool) or not isinstance(
            expected_additional_uv_count,
            int,
        ):
            expected_additional_uv_count = None
        for shape in shapes:
            collect_kwargs = {
                "_resolve_texture_table": False,
                "_preserve_material_bindings": True,
            }
            if expected_additional_uv_count is not None:
                collect_kwargs["expected_additional_uv_count"] = expected_additional_uv_count
            mesh_data = self.collect_from_mesh(shape, **collect_kwargs)
            local_bones = mesh_data["bones"] or []
            bone_index_map = {}
            added_global_indices = set()
            for local_index, bone in enumerate(local_bones):
                source_joint = bone.get("source_joint")
                key = (
                    _joint_identity(source_joint)
                    if source_joint
                    else f"{bone.get('name')}:{bone.get('name_english')}:{bone.get('position')}"
                )
                if key not in global_bone_by_key:
                    global_bone_by_key[key] = len(merged_bones)
                    merged_bones.append(dict(bone))
                    added_global_indices.add(global_bone_by_key[key])
                    source_joint = bone.get("source_joint")
                bone_index_map[local_index] = global_bone_by_key[key]
            for local_index, bone in enumerate(local_bones):
                if bone_index_map[local_index] not in added_global_indices:
                    continue
                parent_index = bone.get("parent_index", -1)
                merged_bones[bone_index_map[local_index]]["parent_index"] = bone_index_map.get(parent_index, -1)

            mesh_vertices = []
            for vertex in mesh_data["vertices"]:
                merged_vertex = dict(vertex)
                if local_bones:
                    merged_vertex["bone_indices"] = _remap_merged_vertex_bone_indices(
                        vertex,
                        bone_index_map,
                        source_bone_to_global,
                    )
                mesh_vertices.append(merged_vertex)

            source_vertex_indices = mesh_data.get(
                "_source_vertex_indices",
                list(range(len(mesh_vertices))),
            )
            if (
                not isinstance(source_vertex_indices, list)
                or len(source_vertex_indices) != len(mesh_vertices)
            ):
                raise ValueError(
                    f"mesh '{shape}' has invalid PMX source vertex provenance"
                )
            mesh_edited = bool(mesh_data.get("_source_vertices_stale"))
            source_vertices_stale = source_vertices_stale or mesh_edited
            source_vertex_aliases = mesh_data.get("_source_vertex_aliases")
            if (
                not isinstance(source_vertex_aliases, list)
                or len(source_vertex_aliases) != len(mesh_vertices)
            ):
                source_vertex_aliases = [[source_index] for source_index in source_vertex_indices]
            for local_index, source_indices in enumerate(source_vertex_aliases):
                if not isinstance(source_indices, list) or not (source_indices or mesh_edited):
                    raise ValueError(
                        f"mesh '{shape}' has invalid PMX source vertex aliases"
                    )
                for source_index in source_indices:
                    if isinstance(source_index, bool) or not isinstance(source_index, int) or source_index < 0:
                        raise ValueError(
                            f"mesh '{shape}' has invalid PMX source vertex aliases"
                        )
                    output_indices_by_source.setdefault(source_index, []).append(
                        vertex_offset + local_index
                    )

            merged_vertices.extend(mesh_vertices)
            mesh_faces = [
                [index + vertex_offset for index in face]
                for face in mesh_data["faces"]
            ]
            merged_faces.extend(mesh_faces)
            mesh_materials = mesh_data["materials"]
            merged_materials.extend(mesh_materials)
            mesh_material_groups = _material_face_groups(mesh_materials, mesh_faces)
            if mesh_material_groups is None:
                can_reorder_material_groups = False
            else:
                merged_material_groups.extend(mesh_material_groups)
            for morph in mesh_data.get("morphs", []):
                key = (morph.get("type"), morph.get("name"))
                if key not in vertex_morphs_by_name:
                    vertex_morphs_by_name[key] = dict(morph)
                    vertex_morphs_by_name[key]["offsets"] = []
                vertex_morphs_by_name[key]["offsets"].extend(
                    {
                        **offset,
                        "vertex_index": int(offset["vertex_index"]) + vertex_offset,
                    }
                    for offset in morph.get("offsets", [])
                )
            vertex_offset += len(mesh_vertices)

        morphs = list(vertex_morphs_by_name.values())
        morph_converter = MorphConverter()
        morphs.extend(
            _remap_vertex_indexed_morph_offsets(
                morph_converter.collect_morphs_from_scene_for_export(
                    root_group=root,
                    require_contiguous=False,
                ),
                output_indices_by_source,
                drop_unavailable=source_vertices_stale,
            )
        )
        topology_validator = getattr(
            morph_converter, "validate_controller_topology_for_export", None
        )
        if callable(topology_validator):
            topology_validator(root, morphs)
        morphs = _order_morphs_by_index_if_grouped(
            morphs,
            strip_index=True,
            require_contiguous=True,
        )

        bone_index_by_joint: dict[str, int] = {}
        for index, bone in enumerate(merged_bones):
            source_joint = bone.get("source_joint")
            if source_joint:
                bone_index_by_joint[source_joint] = index
                for long_name in cmds.ls(source_joint, long=True) or []:
                    bone_index_by_joint[long_name] = index
                bone_index_by_joint[source_joint.rsplit("|", 1)[-1]] = index

        from .physics_export_collector import collect_physics_from_scene
        rigid_bodies, joints = collect_physics_from_scene(
            root,
            bone_index_by_joint,
        )

        model_data = {
            "model_name": _get_model_name(root),
            "vertices": merged_vertices,
            "faces": merged_faces,
            "materials": merged_materials,
            "bones": merged_bones or None,
            "morphs": morphs,
            "display_frames": _collect_display_frames(root),
            "rigid_bodies": rigid_bodies,
            "joints": joints,
        }
        soft_body_payload = _read_soft_body_payload(root)
        if soft_body_payload is not None:
            model_data["soft_bodies"] = soft_body_payload
        _apply_texture_table(model_data, root)
        _index_unregistered_materials(root, merged_materials)

        if (
            can_reorder_material_groups
            and len(merged_material_groups) == len(merged_materials)
            and sum(len(group_faces) for _material, group_faces in merged_material_groups)
            == len(merged_faces)
        ):
            ordered_material_groups = _order_material_groups_by_source_index(
                _coalesce_repeated_material_groups(merged_material_groups),
            )
            model_data["materials"] = [
                material for material, _group_faces in ordered_material_groups
            ]
            model_data["faces"] = [
                face
                for _material, group_faces in ordered_material_groups
                for face in group_faces
            ]
        _strip_material_binding_provenance(model_data["materials"])
        return model_data

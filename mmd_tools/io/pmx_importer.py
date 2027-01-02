"""
PMXファイルをMayaシーンにインポートするためのモジュール。
"""

import json
import math
import os
import time
from typing import Any, Callable, Dict, Optional

from maya import cmds

from mmd_tools.core import maya_attribute_utils, maya_name_utils
from mmd_tools.core.exceptions import MMDImportException

from ..converters import BoneConverter, MeshConverter, MorphConverter
from ..converters.bone_morph_runtime import build_bone_morph_graph
from ..converters.material_morph_runtime import build_material_morph_graph
from ..core.logger import get_logger
from .model_import_pipeline import ModelImportPipeline
from ..core.constants import (
    ATTR_MMD_COMMENT,
    ATTR_MMD_COMMENT_EN,
    ATTR_MMD_DISPLAY_FRAMES_JSON,
    ATTR_MMD_IMPORT_SCALE,
    ATTR_MMD_MODEL_NAME,
    ATTR_MMD_MODEL_NAME_EN,
    ATTR_MMD_MORPH_DATA,
    ATTR_MMD_PMX_SOFT_BODY_COUNT,
    ATTR_MMD_TEXTURE_TABLE_JSON,
)
from ..core.display_frame_metadata import display_frames_to_json
from ..core.namespace_utils import NamespaceUtils

# ロガーを取得
logger = get_logger("mmd_tools.io.pmx_importer")


def _require_effective_import_scale(value: Any) -> float:
    """Return a finite positive PMX-to-Maya scale before scene mutation."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MMDImportException("PMX import scale must be a finite positive number")
    scale = float(value)
    if not math.isfinite(scale) or scale <= 0.0:
        raise MMDImportException("PMX import scale must be a finite positive number")
    return scale


def _validate_morph_runtime_requirements(morph_converter: Any, pmx_data: Any) -> None:
    """Validate the morph node contract, including mixed-module sessions.

    Maya keeps Python modules alive after a plug-in unload.  A test or a GUI
    hot-reload can therefore leave ``pmx_importer`` from one source revision
    holding a ``MorphConverter`` class from another.  Keep the check at the
    importer boundary so that this transient state does not become the less
    useful ``AttributeError`` seen during PMX import.
    """
    validator = getattr(morph_converter, "validate_runtime_requirements", None)
    if callable(validator):
        validator(pmx_data)
        return

    settings = getattr(morph_converter, "settings", {}) or {}
    if not settings.get("import_morphs", True) or not getattr(pmx_data, "morphs", None):
        return
    if "mmdMorphController" not in (cmds.allNodeTypes() or []):
        raise RuntimeError(
            "Required node type 'mmdMorphController' is unavailable. "
            "Load or reload the maya_mmd_tools plugin before importing a PMX with morphs."
        )
    logger.warning(
        "Using compatibility morph preflight for a stale MorphConverter class; "
        "reload mmd_tools modules before the next test run"
    )


def _serialize_pmx_morph_data(morphs: Any) -> str:
    """Serialize authoritative PMX morph metadata for the model root.

    MorphPresenter uses the raw Japanese morph name as its scene key.  Keep the
    PMX type value intact so later UI features can distinguish UV and PMX 2.1
    morphs without reconstructing it from Maya nodes.
    """
    metadata = []
    for index, morph in enumerate(morphs or []):
        name_jp = str(getattr(morph, "name", "") or "")
        morph_type = getattr(morph, "morph_type", 0)
        metadata.append(
            {
                "name_jp": name_jp,
                "name_en": str(getattr(morph, "name_english", "") or ""),
                "panel": int(getattr(morph, "panel", 0)),
                "type": int(morph_type),
                "index": index,
            }
        )
    return json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))


def _serialize_pmx_texture_table(textures: Any) -> str:
    """Serialize the authoritative PMX texture table for the model root."""
    if not isinstance(textures, (list, tuple)):
        return "[]"
    return json.dumps(
        [str(texture_path) for texture_path in textures],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _pmx_soft_body_count(pmx_data: Any) -> int:
    """Resolve imported PMX soft-body count before scene conversion.

    Soft bodies are not represented by Maya's current physics importer.  The
    count is nevertheless retained as root/mesh provenance so model export
    can reject the unsupported section instead of silently dropping it.
    """
    try:
        return len(getattr(pmx_data, "soft_bodies", []) or [])
    except Exception as exc:
        logger.error("Failed to inspect PMX soft-body section", exc_info=True)
        raise MMDImportException("Failed to inspect PMX soft-body section") from exc


def _record_import_profile(
    pipeline,
    mesh_converter,
    morph_converter,
    bone_converter,
    morph_result,
    bone_morph_runtime_result,
    material_morph_runtime_result,
) -> None:
    """Copy converter profiles and morph totals into the pipeline profile when enabled."""
    if pipeline.profile is None:
        return
    pipeline.profile["phase_timings"] = pipeline.phase_timings
    pipeline.profile["mesh_converter"] = dict(mesh_converter.profile)
    pipeline.profile["morph_converter"] = dict(morph_converter.profile)
    pipeline.profile["bone_converter"] = dict(bone_converter.profile)
    pipeline.profile["texture_issues"] = list(mesh_converter.unresolved_textures)
    pipeline.profile["morph_result"] = {
        "morphs_converted": morph_result.get("morphs_converted"),
        "total_morphs": morph_result.get("total_morphs"),
        "blend_shape_nodes": len(morph_result.get("blend_shape_nodes", []) or []),
        "bone_morph_nodes": len(morph_result.get("bone_morph_nodes", []) or []),
        "material_morph_nodes": len(morph_result.get("material_morph_nodes", []) or []),
        "vertex_morphs_skipped_by_material": morph_result.get(
            "vertex_morphs_skipped_by_material",
            0,
        ),
    }
    pipeline.profile["bone_morph_runtime"] = bone_morph_runtime_result
    pipeline.profile["material_morph_runtime"] = material_morph_runtime_result
    logger.debug("PMX import phase timings: %s", pipeline.profile["phase_timings"])
    logger.debug("Mesh converter profile: %s", pipeline.profile["mesh_converter"])
    logger.debug("Morph converter profile: %s", pipeline.profile["morph_converter"])
    logger.debug("Bone converter profile: %s", pipeline.profile["bone_converter"])


def import_pmx_file(
    parser: Any,
    filepath: str,
    scale: float = 1.0,
    options: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[int], None]] = None,
    is_pmd: bool = False,
) -> Optional[str]:
    """
    PMXファイルをMayaシーンにインポートします。

    Args:
        parser (PmxParser): PMXファイルを解析したパーサーオブジェクト
        filepath (str): インポートするPMXファイルのパス
        scale (float): スケール値（互換性のため）
        options (dict): インポートオプション
        progress_callback (Callable[[int], None]): フェーズ進捗通知コールバック。
        is_pmd (bool): PMDから変換されたデータとしてPMD専用属性を作成するかどうか。

    Returns:
        str: 作成したモデルルートノード名。

    Raises:
        MMDImportException: PMX/PMD 変換済みデータのインポートに失敗した場合。
    """
    scale = _require_effective_import_scale(scale)
    if options is None:
        options = {}
    pipeline = ModelImportPipeline(
        logger=logger,
        filepath=filepath,
        scale=scale,
        options=options,
        progress_callback=progress_callback,
    )

    logger.info("Starting PMX file import: %s", filepath)

    logger.debug("Scale factor: %f", scale)

    model_name = maya_name_utils.sanitize_text(parser.header.get_name())
    soft_body_count = _pmx_soft_body_count(parser)
    if soft_body_count:
        logger.warning(
            "PMX import retained unsupported soft-body provenance: count=%d",
            soft_body_count,
        )
    namespace = pipeline.resolve_namespace(model_name, custom_namespace=options.get("custom_namespace"))
    bone_converter = BoneConverter()
    morph_converter = MorphConverter(scale=scale)
    try:
        bone_converter.validate_pmx_local_axes(parser.bones)
        _validate_morph_runtime_requirements(morph_converter, parser)
    except Exception as e:
        logger.error("PMX import preflight failed: %s - %s", filepath, str(e))
        raise MMDImportException(f"Failed to import PMX file {filepath}: {e}") from e

    try:
        # namespace context内でモデルを構築
        with NamespaceUtils.namespace_context(namespace):
            pipeline.emit_progress(15)
            # ルートグループを作成
            root_group = pipeline.create_root_group(
                model_name,
                {
                    ATTR_MMD_MODEL_NAME: parser.header.model_name,
                    ATTR_MMD_MODEL_NAME_EN: parser.header.model_name_english,
                    ATTR_MMD_COMMENT: parser.header.comment,
                    ATTR_MMD_COMMENT_EN: parser.header.comment_english,
                    ATTR_MMD_DISPLAY_FRAMES_JSON: display_frames_to_json(
                        getattr(parser, "display_frames", [])
                    ),
                    ATTR_MMD_MORPH_DATA: _serialize_pmx_morph_data(
                        getattr(parser, "morphs", [])
                    ),
                    ATTR_MMD_PMX_SOFT_BODY_COUNT: soft_body_count,
                    ATTR_MMD_TEXTURE_TABLE_JSON: _serialize_pmx_texture_table(
                        getattr(parser, "textures", [])
                    ),
                    # Phase 1: runtime bake で VMD インポート時に PMX ソースを容易に見つけるため
                    "mmd_source_file": filepath,
                },
            )
            # set_custom_attributes() would store a float, which cannot hold 0.1 exactly.
            cmds.addAttr(root_group, longName=ATTR_MMD_IMPORT_SCALE, attributeType="double", defaultValue=1.0)
            cmds.setAttr(f"{root_group}.{ATTR_MMD_IMPORT_SCALE}", scale)
            model_registry = pipeline.create_model_registry(root_group)

            pipeline.emit_progress(18)

            # メッシュを変換
            logger.debug("Converting mesh...")
            mesh_converter = MeshConverter(filepath, scale=scale)
            mesh_converter.cpp_fast_load_geometry = options.get("_cpp_fast_load_geometry")
            phase_start = time.perf_counter()
            mesh_group, mesh_name = mesh_converter.convert_pmx_mesh(parser, root_group, is_pmd=is_pmd)
            pipeline.connect_shader_nodes_to_root(
                root_group,
                mesh_converter.created_shaders,
                model_registry=model_registry,
            )
            pipeline.connect_texture_nodes_to_root(
                root_group,
                mesh_converter.created_texture_file_nodes,
                model_registry=model_registry,
            )
            pipeline.record_phase("mesh_conversion_sec", phase_start)
            pipeline.emit_progress(35)

            # mesh_name が list かどうかで分岐
            mesh_names = mesh_name if isinstance(mesh_name, list) else [mesh_name]
            if soft_body_count:
                for mesh_node in mesh_names:
                    if mesh_node and cmds.objExists(mesh_node):
                        maya_attribute_utils.set_custom_attributes(
                            mesh_node,
                            {ATTR_MMD_PMX_SOFT_BODY_COUNT: soft_body_count},
                        )
            logger.debug("Mesh conversion complete: group=%s, name=%s", mesh_group, mesh_name)

            logger.debug("Converting morphs...")
            phase_start = time.perf_counter()
            # Plug-in reloads can retain a converter with the original two-argument
            # method. Optional progress must not invalidate that import contract.
            morph_converter.progress_callback = lambda value: pipeline.emit_progress(35 + value * 15 // 100)
            morph_result = morph_converter.convert_pmx_morphs(parser, mesh_name)
            pipeline.record_phase("morph_conversion_sec", phase_start)
            pipeline.emit_progress(50)
            logger.debug("Morph conversion complete")

            # network morph ノードをモデルルートに message 接続で紐付ける
            pipeline.connect_morph_nodes_to_root(
                root_group,
                morph_result,
                model_registry=model_registry,
            )
            pipeline.emit_progress(52)
            morph_converter.build_morph_controller(parser, root_group, morph_result)
            pipeline.emit_progress(55)

            # ボーンを変換
            logger.debug("Converting bones...")
            phase_start = time.perf_counter()
            maya_joints, skin_cluster = bone_converter.convert_pmx_bones(
                parser,
                mesh_name,
                root_group,
                setup_rig=options.get("setup_rig", True),
                setup_bone_orientation=options.get("setup_bone_orientation", True),
                pmx_filepath=filepath,
                scale=scale,
            )
            pipeline.record_phase("bone_and_skin_conversion_sec", phase_start)
            pipeline.emit_progress(70)
            logger.debug(
                "Bone conversion complete: %d joints, %d meshes",
                len(maya_joints) if maya_joints else 0,
                len(mesh_names),
            )

            logger.debug("Building bone morph runtime graph...")
            phase_start = time.perf_counter()
            bone_morph_runtime_result = build_bone_morph_graph(root_group)
            pipeline.record_phase("bone_morph_runtime_sec", phase_start)
            logger.debug("Bone morph runtime graph result: %s", bone_morph_runtime_result)
            for warning in bone_morph_runtime_result.get("warnings") or []:
                logger.warning(
                    "Bone morph runtime warning: code=%s detail=%s",
                    warning.get("code") or warning.get("reason"),
                    warning.get("detail"),
                )

            pipeline.emit_progress(72)
            pipeline.convert_physics(
                file_kind="pmx",
                parser=parser,
                maya_joints=maya_joints,
                root_group=root_group,
                model_registry=model_registry,
            )

            pipeline.emit_progress(80)

            # MMD ライトコントローラ（操作可能なヌル）を作成（get-or-create）。
            # シェーダーへの結線は dx11 uniform 生成（refresh）後に行うため、
            # ここでは transform 名だけ控えておく。
            light_ctrl = pipeline.create_light_controller()

            # PMX spatial values are scaled at each import boundary.
            pipeline.apply_scale_and_select(root_group)
            try:
                # Generated dx11 uniforms (DiffuseColorRGB etc.) only materialize
                # after VP2 refresh; material morph routing must run after this.
                pipeline.sync_dx11_uniforms(mesh_converter, refresh_if_dx11=True)
            except Exception:
                logger.debug("Failed to synchronize dx11 generated uniforms", exc_info=True)

            pipeline.emit_progress(84)

            # Material morph colour route needs post-sync plugs; do not re-sync.
            logger.debug("Building material morph runtime graph...")
            phase_start = time.perf_counter()
            material_morph_runtime_result = build_material_morph_graph(root_group)
            pipeline.record_phase("material_morph_runtime_sec", phase_start)
            pipeline.emit_progress(90)
            logger.debug("Material morph runtime graph result: %s", material_morph_runtime_result)

            # MMD ライトコントローラを各 dx11Shader に結線（uniform 生成後）。
            pipeline.wire_light_controller(mesh_converter, light_ctrl)

            # Python MMD shader output requires the CM-on/de-gamma contract.
            pipeline.setup_view()
            _record_import_profile(
                pipeline,
                mesh_converter,
                morph_converter,
                bone_converter,
                morph_result,
                bone_morph_runtime_result,
                material_morph_runtime_result,
            )
            if mesh_converter.unresolved_texture_count:
                logger.warning(
                    "%d texture(s) could not be loaded. Use Resolve textures to repair them.",
                    mesh_converter.unresolved_texture_count,
                )
        logger.info("PMX file import completed: %s", os.path.basename(filepath))
        return root_group  # ルートノードの名前を返す

    except Exception as e:
        logger.error("Failed to import PMX file: %s - %s", filepath, str(e), exc_info=True)
        # エラー時のnamespaceクリーンアップ
        pipeline.cleanup_namespace(namespace)
        raise MMDImportException(f"Failed to import PMX file {filepath}: {e}") from e

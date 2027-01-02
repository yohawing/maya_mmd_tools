"""
VMDファイル（モーションデータ）をMayaシーンにインポートするためのモジュール。
"""

import os
from typing import Any, Callable, Dict, Optional

from maya import cmds
from ..converters import vmd_profile
from ..converters.vmd_converter import VmdConverter
from ..core.exceptions import MMDImportException
from ..core.logger import get_logger
from ..core.namespace_utils import NamespaceUtils
from ..core.native.mmd_anim_runtime import is_mmd_runtime_available
from ..scene import SceneModels


def _normalize_vmd_fps(value: Any, logger=None) -> int:
    """Return the supported Maya scene FPS while preserving VMD frame numbers."""
    try:
        fps = int(value)
    except (TypeError, ValueError, OverflowError):
        fps = 30
    if fps not in (24, 30, 60):
        if logger is not None:
            logger.warning(
                f"Invalid scene_fps={value} (only 24, 30, or 60 allowed), falling back to 30"
            )
        return 30
    return fps


def _resolve_quaternion_interpolation(options: Dict[str, Any]) -> bool:
    """Resolve the sparse rotation interpolation policy for one VMD import.

    Quaternion slerp is an experimental Control Rig feature.  Keep the
    legacy joint-side import unchanged unless the caller explicitly opts in,
    while making the normal ``use_mmd_control_rig=True`` route activate the
    experimentally validated mode.  An explicit option remains authoritative
    for probes and compatibility callers.
    """
    create_control_rig = bool(options.get("use_mmd_control_rig", False))
    override = options.get("use_quaternion_interpolation")
    if override is None:
        return create_control_rig
    return bool(override)


def _try_recover_physics_drivers(target_model, logger, profile):
    """Attempt to reconnect orphaned physics drivers after VMD import.

    Only runs in development mode since the live physics graph is not
    public-ready.  Fail-soft: never raises.
    """
    if not target_model or not cmds.objExists(target_model):
        return
    try:
        from ..services.settings_service import SettingsService

        if not SettingsService().is_development_mode():
            return
    except Exception:
        return
    try:
        from ..converters.physics_scene_builder import recover_physics_driver_connections

        result = recover_physics_driver_connections(target_model, logger=logger)
        if result.get("recovered", 0) > 0:
            logger.info(
                "event=physics_driver_recovery recovered=%d skipped=%d",
                result["recovered"],
                result.get("skipped", 0),
            )
            profile["physics_driver_recovery"] = result
    except Exception as exc:
        logger.debug("Physics driver recovery failed: %s", exc, exc_info=True)


def _refresh_collider_authoring_poses(target_model):
    """Refresh the authoring pose of each collider on the model."""
    from ..core.collider_authoring import refresh_collider_authoring_pose

    try:
        collider_shapes = (
            cmds.listRelatives(
                target_model,
                allDescendents=True,
                fullPath=True,
                type="mmdRigidBodyShape",
            )
            if cmds.objExists(target_model)
            else []
        ) or []
    except RuntimeError:
        # mayapy can import/animate a rig without loading the
        # optional Python collider-shape registration.
        collider_shapes = []
    for shape in collider_shapes:
        transforms = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if transforms:
            display_scale = float(cmds.getAttr(f"{transforms[0]}.scaleX"))
            refresh_collider_authoring_pose(
                transforms[0], shape, display_scale
            )


def _connect_live_runtime_node(target_model, pmx_path, filepath, logger):
    """Create the live runtime node and connect its outputs to the model."""
    if not pmx_path or not os.path.exists(pmx_path):
        logger.warning(
            "Skipping live runtime node creation: PMX file path could not be resolved"
        )
    else:
        try:
            from mmd_tools.core.native.mmd_anim_runtime import (
                connect_runtime_node_outputs_to_model,
                create_runtime_node_for_model,
            )
            node = create_runtime_node_for_model(target_model, pmx_path, filepath)
            logger.debug(f"Created live runtime node: {node}")
            dg_result = connect_runtime_node_outputs_to_model(node, target_model, pmx_path=pmx_path)
            logger.info(
                "Live runtime DG connection: bones=%d morphs=%d skipped=%d warnings=%d",
                len(dg_result.get("connected_bones", [])),
                len(dg_result.get("connected_morphs", [])),
                len(dg_result.get("skipped", [])),
                len(dg_result.get("warnings", [])),
            )
            for warning in dg_result.get("warnings", []):
                logger.warning(f"Live runtime DG connection warning: {warning}")
        except Exception as e:
            logger.warning(f"Failed to create live node: {e}")


def import_vmd_file(
    parser: Any,
    filepath: str,
    options: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> bool:
    """
    VMDファイルをMayaシーンにインポートします。

    Bake mode は mmd-anim final-pose bake、Rig mode は sparse key + live rig として読み込みます。

    Args:
        parser (VmdParser または VmdData): VMDファイルを解析したオブジェクト
        filepath (str): インポートするVMDファイルのパス
        options (dict): インポートオプション
            - target_model: 対象モデル
            - scene_animation_only: Camera Motion（camera/lightのみ）をモデル処理なしで読み込む
            - pmx_path: 対応する PMX ファイルのパス
            - pmx_bytes: 生 PMX バイト
            - bake_motion: True の場合はリグ経由ではなく runtime bake を優先
            - use_mmd_control_rig: True の場合は MMD Control Rig を作成/再利用し、直接キーを作成
            - use_quaternion_interpolation: sparse回転をQuaternion slerp評価する。Control Rig直接importは既定True、legacyは既定False。
            - use_vmd_rotation_time_curve: Control Rig回転BezierをanimCurveTTとして保持するDevelopモード機能。
            - bake_physics: True かつ bake_motion のとき native physics bake を試行する（default False）
            - reduce_bake_keys: True かつ bake_motion のとき runtime pose reduction を試行する（default False）
            - reduce_translate_tolerance / reduce_rotate_tolerance_radians / reduce_morph_tolerance: reduction tolerances
            - scene_fps: VMDインポート時のMayaシーンFPS (24, 30, or 60, default 30)。VMDフレーム番号はリスケールせず、シーンのタイムユニットのみ変更。
            - use_animation_layers: 通常読込でアニメーションレイヤーを使用する（既定True）。Falseでも既存レイヤーは削除しない。
        progress_callback (Callable[[int], None]): フェーズ進捗通知コールバック。

    Returns:
        bool: インポートが成功したかどうか

    Raises:
        MMDImportException: VMD インポート処理に失敗した場合。
    """
    if options is None:
        options = {}

    def _emit_progress(value: int) -> None:
        if progress_callback is not None:
            try:
                progress_callback(value)
            except Exception:
                logger.debug("Progress callback failed", exc_info=True)

    logger = get_logger("vmd_importer")
    logger.info(f"Starting VMD file import: {filepath}")

    try:
        _emit_progress(15)
        # Camera Motion はモデル解決を一切行わない独立経路。
        scene_animation_only = bool(options.get("scene_animation_only", False))
        target_namespace = None
        target_model = None if scene_animation_only else options.get("target_model")

        if scene_animation_only:
            if "target_model" in options:
                raise MMDImportException("Camera Motion must not specify target_model")
            # Same reason as the model check below: keys would be hidden by the clip.
            from ..time_editor import is_time_editor_driven
            if (getattr(parser, "camera_frames", None) and options.get("import_camera_animation", True)
                    and is_time_editor_driven(None)):
                raise MMDImportException(
                    "The MMD camera is driven by Time Editor clips. Use MMD > Tools > Time Editor > Import VMD as Clip to add more motion, "
                    "or remove the camera's clips before importing camera motion",
                    reason_code="time_editor_clip_owns_camera",
                )
        elif target_model:
            # Keys written under a Time Editor clip would be hidden by it (and
            # clear_existing_motion could break it). The clip import path
            # detaches the clips before calling this importer, so it passes.
            from ..time_editor import is_time_editor_driven
            if is_time_editor_driven(target_model):
                raise MMDImportException(
                    "This model is driven by Time Editor clips. Use MMD > Tools > Time Editor > Import VMD as Clip to add more motion, "
                    "or remove the model's clips before importing VMD motion",
                    reason_code="time_editor_clip_owns_model",
                )
            target_namespace = NamespaceUtils.get_namespace_from_node(target_model)
            if target_namespace:
                logger.debug(f"Target namespace: {target_namespace}")
        else:
            raise MMDImportException("VMD model motion requires an explicit target model")

        # Bake mode needs raw VMD bytes for mmd-anim final-pose evaluation.
        # Rig mode still receives these bytes, but VmdConverter rejects runtime
        # bake when live mmdCcdIk/mmdAppend rig connections are present.
        vmd_bytes = None
        try:
            with vmd_profile.scope("vmd_raw_bytes_read"):
                with open(filepath, "rb") as f:
                    vmd_bytes = f.read()
            vmd_profile.set_extra("vmd_bytes", len(vmd_bytes))
            _emit_progress(25)
        except Exception as e:
            logger.warning(f"Failed to read raw VMD bytes: {e}")

        # PMX ソースの解決（明示指定 > モデルに保存されたソース > ディレクトリ推定）
        pmx_bytes = options.get("pmx_bytes")
        pmx_path = options.get("pmx_path")

        if not pmx_bytes and not pmx_path and target_model:
            # モデルインポート時に保存した "mmd_source_file" を優先取得
            try:
                if cmds.objExists(f"{target_model}.mmd_source_file"):
                    stored = cmds.getAttr(f"{target_model}.mmd_source_file")
                    if stored and os.path.exists(stored):
                        pmx_path = stored
                        logger.debug(f"Restored PMX source from model: {pmx_path}")
            except Exception:
                logger.debug("Failed to restore PMX source from target model", exc_info=True)

        _emit_progress(35)

        # VMDコンバーターを使用してアニメーションを変換
        converter = VmdConverter()
        converter.use_animation_layers = bool(options.get("use_animation_layers", True))
        # Apply VMD import FPS setting (sets Maya scene time unit; VMD frame numbers are not rescaled)
        scene_fps = _normalize_vmd_fps(options.get("scene_fps", 30), logger)
        converter.fps = float(scene_fps)
        motion_scale = options.get("motion_scale", 1.0)
        if motion_scale is None:
            motion_scale = SceneModels().get_motion_scale(target_model)
        converter.motion_scale = float(motion_scale)
        converter.import_camera_animation = bool(options.get("import_camera_animation", True))
        converter.import_light_animation = bool(options.get("import_light_animation", True))
        converter.use_quaternion_interpolation = _resolve_quaternion_interpolation(options)
        converter.use_vmd_rotation_time_curve = bool(
            options.get("use_vmd_rotation_time_curve", False)
        )
        if converter.use_vmd_rotation_time_curve and not bool(
            options.get("use_mmd_control_rig", False)
        ):
            raise MMDImportException(
                "VMD Rotation Time Curve requires MMD Control Rig import",
                reason_code="vmd_rotation_time_curve_requires_control_rig",
            )
        if converter.use_vmd_rotation_time_curve and not converter.use_quaternion_interpolation:
            raise MMDImportException(
                "VMD Rotation Time Curve requires Quaternion interpolation",
                reason_code="vmd_rotation_time_curve_requires_quaternion",
            )
        profile = options.get("profile")
        if not isinstance(profile, dict):
            profile = {}
            options["profile"] = profile
        bake_physics = bool(options.get("bake_physics", False))
        reduce_bake_keys = bool(options.get("reduce_bake_keys", False))
        def _reduction_tolerance(name, default):
            try:
                value = float(options.get(name, default))
                return value if value >= 0.0 else default
            except (TypeError, ValueError, OverflowError):
                return default

        reduce_translate_tolerance = _reduction_tolerance("reduce_translate_tolerance", 5.0e-4)
        reduce_rotate_tolerance_radians = _reduction_tolerance("reduce_rotate_tolerance_radians", 1.0e-4)
        reduce_morph_tolerance = _reduction_tolerance("reduce_morph_tolerance", 1.0e-3)
        model_target_kwargs = {} if scene_animation_only else {"target_model": target_model}
        try:
            with vmd_profile.scope("vmd_converter_convert"):
                success = converter.convert(
                    parser,
                    target_namespace,
                    bake_motion=options.get("bake_motion", False),
                    clear_existing_motion=options.get("clear_existing_motion", False),
                    use_mmd_control_rig=bool(options.get("use_mmd_control_rig", False)),
                    vmd_bytes=vmd_bytes,
                    pmx_bytes=pmx_bytes,
                    pmx_path=pmx_path,
                    profile=profile,
                    progress_callback=progress_callback,
                    bake_physics=bake_physics,
                    reduce_bake_keys=reduce_bake_keys,
                    reduce_translate_tolerance=reduce_translate_tolerance,
                    reduce_rotate_tolerance_radians=reduce_rotate_tolerance_radians,
                    reduce_morph_tolerance=reduce_morph_tolerance,
                    scene_animation_only=scene_animation_only,
                    **model_target_kwargs,
                )
        finally:
            vmd_profile.flush("import_vmd_file")

        if success:
            logger.info("VMD file import completed")
            if not scene_animation_only:
                _try_recover_physics_drivers(target_model, logger, profile)
                _refresh_collider_authoring_poses(target_model)
            native_physics_used = bool(
                (profile.get("vmd_converter") or {})
                .get("native_physics_bake", {})
                .get("used")
            )
            if native_physics_used:
                profile["native_physics_bake_applied"] = True
            if not scene_animation_only and is_mmd_runtime_available():
                # Phase 2: ライブノードの自動作成オプション
                if options.get("use_live_runtime", False) and target_model:
                    _connect_live_runtime_node(target_model, pmx_path, filepath, logger)

            cmds.inViewMessage(
                amg=f"VMD animation imported successfully from: {filepath}",
                pos="midCenter",
                fade=True,
                fadeStayTime=2000,
                fadeOutTime=500,
            )
        else:
            cmds.warning("Failed to import VMD file")
            raise MMDImportException(f"Failed to import VMD file {filepath}")

        return success

    except MMDImportException:
        raise
    except Exception as e:
        logger.error(f"Failed to import VMD file {filepath}: {e}", exc_info=True)
        raise MMDImportException(f"Failed to import VMD file {filepath}: {e}") from e

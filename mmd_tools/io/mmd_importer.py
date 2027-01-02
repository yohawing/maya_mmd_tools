"""
MMDファイル（PMX、PMD、VMD）を解析し、Mayaシーンにインポートするためのメインモジュール。
"""

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from mmd_tools.core import settings, settings_keys
from mmd_tools.core import maya_viewport_utils
from mmd_tools.core.constants import DEFAULT_IMPORT_PHYSICS
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.core.import_strategy import resolve_model_import_strategy
from mmd_tools.core.mmd_parser import parse_mmd_file
from mmd_tools.control_rig.builder import build_mmd_control_rig
from mmd_tools.control_rig.motion import activate_mmd_control_rig
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.converters import vmd_profile
from mmd_tools.converters.material_morph_runtime import (
    VP2_API_OPENGL,
    VP2_API_OPENGL_CORE,
    detect_effective_vp2_draw_api,
)
from mmd_tools.converters.vmd_motion_kind import detect_vmd_motion_kind
from mmd_tools.io import pmx_importer, vmd_importer
from mmd_tools.io.cpp_fast_importer import fast_import
from mmd_tools.io.model_import_pipeline import ModelImportPipeline
from mmd_tools.core.logger import get_logger

logger = get_logger("mmd_tools.io.mmd_importer")

_OPTION_TO_SETTINGS_KEY = settings_keys.MODEL_OPTION_TO_SETTINGS_KEY

# A VP2-owned import is an explicit UI route.  Falling through to the Python
# importer after that route fails creates a valid-looking ordinary Maya mesh,
# which is materially different from what the caller requested.  Keep the
# code stable so presenters and tests can surface an actionable failure.
_NATIVE_VP2_IMPORT_FAILURE_CODE = "NATIVE_VP2_OWNERSHIP_UNAVAILABLE"


def _native_route_profile(options: Dict[str, Any]) -> Dict[str, Any]:
    """Return the optional structured native-import diagnostics bucket."""
    profile = options.get("profile")
    if not isinstance(profile, dict):
        profile = {}
        options["profile"] = profile
    return profile.setdefault("native_import", {})


def _raise_native_vp2_failure(options: Dict[str, Any], reason: str, error: Optional[Exception] = None) -> None:
    """Fail closed when an explicitly requested VP2 route cannot be used."""
    diagnostics = _native_route_profile(options)
    diagnostics.update(
        {
            "requested": True,
            "route": "cpp_fast_load_vp2",
            "status": "failed",
            "fallback": "blocked",
            "code": _NATIVE_VP2_IMPORT_FAILURE_CODE,
            "reason": str(reason),
        }
    )
    message = (
        "C++ Fast Load with VP2 ownership was requested, but mmdRenderShape "
        f"could not be created ({reason}). Python mesh fallback is blocked. "
        "Check the reported cause and the preceding Script Editor errors."
    )
    if error is None:
        raise MMDImportException(message)
    raise MMDImportException(message) from error


def _resolve_vmd_content_route(parsed_data: Any, options: Dict[str, Any]) -> None:
    """Select the model or scene-animation VMD route from parsed frame content.

    Camera/light-only VMD files do not need a model. Bone, morph, or IK display
    keys make the file model-owned (including mixed model/camera motions), so
    those files must target the model currently selected in the Manager.
    """
    motion_kind = detect_vmd_motion_kind(parsed_data)
    scene_animation_only = motion_kind in {"camera", "light"}
    options["scene_animation_only"] = scene_animation_only
    if scene_animation_only:
        options.pop("target_model", None)
        return
    if not options.get("target_model"):
        raise MMDImportException(
            "VMD model motion requires a current model. Select a model in the Manager first."
        )


def _record_physics_compatibility_warnings(parsed_data: Any, options: Dict[str, Any]) -> None:
    """Record narrow, non-blocking PMX physics compatibility warnings."""
    if not bool(options.get("import_physics", DEFAULT_IMPORT_PHYSICS)):
        return
    bodies = list(getattr(parsed_data, "rigid_bodies", ()) or ())
    for joint in getattr(parsed_data, "joints", ()) or ():
        body_indices = (joint.rigid_body_a_index, joint.rigid_body_b_index)
        if joint.joint_type != 0 or not all(0 <= index < len(bodies) for index in body_indices):
            continue
        locked_away_from_zero = any(
            minimum == maximum and minimum != 0.0
            for minimum, maximum in zip(
                joint.translation_limit_min,
                joint.translation_limit_max,
            )
        )
        has_unbound_dynamic_body = any(
            bodies[index].related_bone_index == -1 and bodies[index].physics_mode != 0
            for index in body_indices
        )
        if locked_away_from_zero and has_unbound_dynamic_body:
            break
    else:
        return
    profile = options.get("profile")
    if not isinstance(profile, dict):
        profile = {}
        options["profile"] = profile
    warning = {
        "code": "legacy_soft_constraint_behavior",
        "message": (
            "This model may rely on legacy MMD soft-constraint behavior. "
            "Modern Bullet can settle affected rigid bodies at a different position."
        ),
    }
    profile.setdefault("warnings", []).append(warning)
    logger.warning("PMX physics compatibility warning: %s", warning["message"])


def _schedule_uv_editor_refresh() -> None:
    """Refresh all open UV Editors once after a successful model import."""
    try:
        from maya import cmds, utils

        def _refresh_open_uv_editors() -> None:
            try:
                editors = cmds.getPanel(type="polyTexturePlacementPanel") or []
                for editor in editors:
                    try:
                        cmds.textureWindow(editor, edit=True, forceRebake=True)
                        cmds.textureWindow(editor, edit=True, refresh=True)
                    except Exception:
                        logger.debug("Failed to refresh UV Editor %s", editor, exc_info=True)
            except Exception:
                logger.debug("Failed to enumerate open UV Editors", exc_info=True)

        utils.executeDeferred(_refresh_open_uv_editors)
    except Exception:
        logger.debug("Failed to schedule UV Editor refresh", exc_info=True)


def _control_rig_warning(model_root: str, code: str, fallback: str, exc: Exception) -> Dict[str, Any]:
    """Build the import warning recorded when an opt-in Control Rig step fails."""
    return {
        "source": "mmd_importer",
        "code": code,
        "message": str(exc),
        "model_root": model_root,
        "exception_type": type(exc).__name__,
        "severity": "warning",
        "fallback": fallback,
    }


def _post_model_import_control_rig(root: Optional[Any], options: Dict[str, Any]) -> Optional[Any]:
    """Build and bind the opt-in MMD Control Rig after model import.

    C++ fast loading and the Python PMX/PMD importer both return the model
    root from :func:`import_mmd_file`.  Keeping this follow-up in one helper
    prevents the two routes from drifting and, importantly, keeps a rig build
    failure partial: the imported model remains usable and the caller can
    surface the structured profile warning.
    """
    if not root:
        return root

    _schedule_uv_editor_refresh()
    if not options.get("create_mmd_control_rig", False):
        return root

    profile = options.get("profile")
    if not isinstance(profile, dict):
        profile = {}
        options["profile"] = profile
    rig_profile = profile.setdefault("mmd_control_rig", {})
    rig_profile["requested"] = True
    model_root = str(root)
    rig_profile["model_root"] = model_root

    try:
        result = build_mmd_control_rig(model_root)
    except Exception as exc:
        warning = _control_rig_warning(
            model_root, "control_rig_create_failed", "model_imported_without_control_rig", exc
        )
        rig_profile["succeeded"] = False
        rig_profile["error"] = str(exc)
        # import_model() returns this top-level list for a successful model
        # import with non-fatal follow-up failures.
        profile.setdefault("warnings", []).append(warning)
        logger.warning(
            "MMD Control Rig build failed after model import (%s): %s",
            root,
            exc,
            exc_info=True,
        )
        return root

    created = bool(result.created)
    rig_profile["created"] = created
    rig_profile["reused"] = not created
    rig_profile["control_group"] = result.control_group
    rig_profile["selection_set"] = result.selection_set
    rig_profile["control_count"] = len(result.controls)

    try:
        metadata = activate_mmd_control_rig(model_root)
    except Exception as exc:
        warning = _control_rig_warning(
            model_root, "control_rig_bind_failed", "model_imported_with_attached_control_rig", exc
        )
        rig_profile["succeeded"] = False
        rig_profile["bound"] = False
        rig_profile["state"] = result.state
        rig_profile["owner"] = result.owner
        rig_profile["error"] = str(exc)
        profile.setdefault("warnings", []).append(warning)
        logger.warning(
            "MMD Control Rig bind failed after model import (%s): %s",
            root,
            exc,
            exc_info=True,
        )
        return root

    rig_profile["succeeded"] = True
    rig_profile["bound"] = True
    rig_profile["state"] = metadata["state"]
    rig_profile["owner"] = metadata.get("owner", result.owner)
    logger.info("MMD Control Rig created and bound for imported model: %s", root)
    return root


@contextmanager
def _scoped_settings_override(options: Dict[str, Any]):
    """Temporarily apply option values to global settings for the duration of a model import.

    Downstream converters that read settings directly will see the values from
    the options dict. Original values are restored unconditionally in a finally block.
    Only option keys present in both *options* and *_OPTION_TO_SETTINGS_KEY* are applied.
    """
    saved = {}
    for opt_key, settings_key in _OPTION_TO_SETTINGS_KEY.items():
        if opt_key in options:
            saved[settings_key] = settings.get(settings_key)
            settings.set(settings_key, options[opt_key])
    try:
        yield
    finally:
        for settings_key, original_value in saved.items():
            settings.set(settings_key, original_value)


def _emit_progress(progress_callback: Optional[Callable[[int], None]], value: int) -> None:
    if progress_callback is not None:
        try:
            progress_callback(value)
        except Exception:
            logger.debug("Progress callback failed", exc_info=True)


def _import_pmx_fast_load(
    filepath: str,
    import_scale: float,
    options: Dict[str, Any],
    progress_callback: Optional[Callable[[int], None]],
    vp2_ownership_requested: bool,
) -> Optional[Any]:
    """Import PMX geometry and run the model post-import steps."""
    _emit_progress(progress_callback, 10)
    mesh_only = options.get("cpp_fast_load_mesh_only", False)
    if options.get("create_mmd_control_rig", False):
        # The control-rig analyzer needs the indexed joints emitted by
        # the shared PMX authoring path.  A requested rig therefore takes
        # precedence over the mesh-only performance option.
        mesh_only = False
    base_name = options.get("custom_namespace") or Path(filepath).stem
    include_morphs = options.get(
        "import_morphs",
        settings.get(settings_keys.IMPORT_MORPH_IMPORT_MORPHS, True),
    )
    fast_kwargs = {
        "base_name": base_name,
        "scale": import_scale,
        "mesh_only": mesh_only,
        "include_morphs": include_morphs,
    }
    # VP2 ownership remains a separate option until its API is retired.
    # The UI chooses it from the active viewport device.
    if options.get("use_cpp_vp2_ownership", False):
        fast_kwargs["vp2_ownership"] = True
    if not mesh_only:
        fast_kwargs["options"] = options
        if progress_callback is not None:
            fast_kwargs["progress_callback"] = progress_callback
    try:
        fast_root = fast_import(filepath, **fast_kwargs)
    except Exception as exc:
        if vp2_ownership_requested:
            _raise_native_vp2_failure(options, f"fast importer error: {exc}", exc)
        raise
    if fast_root is not None:
        # Fast Load returns before the Python importer's scene setup.
        # Reuse its shared light policy, including get-or-create and opt-out.
        light_controller = ModelImportPipeline(
            logger=logger,
            filepath=filepath,
            scale=import_scale,
            options=options,
        ).create_light_controller()
        if light_controller:
            from maya import cmds

            cmds.select(fast_root, replace=True)
        _emit_progress(progress_callback, 97)
        if vp2_ownership_requested:
            diagnostics = _native_route_profile(options)
            diagnostics.update(
                {
                    "requested": True,
                    "route": "cpp_fast_load_vp2",
                    "status": "succeeded",
                    "fallback": "not_used",
                }
            )
        if vp2_ownership_requested and settings.get(
            settings_keys.IMPORT_VIEW_SETUP_COLOR_MANAGEMENT, True
        ):
            # Native MMD output is authored sRGB and must retain gamma-space
            # alpha blending.  The Python dx11Shader path uses the separate
            # CM-on/de-gamma contract in ModelImportPipeline.setup_view().
            maya_viewport_utils.setup_mmd_native_color_management()
        logger.info("C++ fast import succeeded: %s", fast_root)
        return _post_model_import_control_rig(fast_root, options)
    if vp2_ownership_requested:
        _raise_native_vp2_failure(options, "fast importer returned no model root")
    raise MMDImportException(
        "PMX import requires C++ Fast Load, but the native importer returned no model root. "
        "Check that the matching mmd_tools_cpp plugin and native runtime are installed."
    )


def import_mmd_file(
    filepath: str,
    scale: Optional[float] = None,
    options: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> Optional[Any]:
    """
    MMDファイルを解析し、Mayaシーンにインポートします。
    ファイルタイプに応じて適切なインポーターを呼び出します。

    Args:
        filepath (str): インポートするMMDファイルのパス。
        scale (float): インポート時のスケール値。(互換性のために残している)
        options (dict): インポートオプション。scaleを含むことができる。
        progress_callback (Callable[[int], None]): フェーズ進捗通知コールバック。

    Returns:
        str: インポートされたモデルのルートノード名。

    Raises:
        MMDImportException: ファイルの解析またはインポートに失敗した場合。
    """

    # デフォルトオプション
    if options is None:
        options = {}

    _emit_progress(progress_callback, 5)
    strategy = resolve_model_import_strategy(filepath, options)
    suffix = strategy.suffix
    # Precedence: explicit scale= kwarg > options["scale"] > mode-aware policy
    # (dev: persisted scale_factor, normal: DEFAULT_SCALE_FACTOR 1.0).
    # Explicit scale= remains an intentional public API override.
    if scale is not None:
        import_scale = scale
    elif "scale" in options:
        import_scale = options["scale"]
    else:
        from mmd_tools.services.settings_service import SettingsService

        import_scale = SettingsService().resolve_import_scale()

    # PMX always uses C++ geometry; PMD/VMD retain their format-specific parsers.
    vp2_ownership_requested = bool(options.get("use_cpp_vp2_ownership", False))
    if suffix == ".pmx":
        return _import_pmx_fast_load(
            filepath, import_scale, options, progress_callback, vp2_ownership_requested
        )

    parse_completed = False
    try:
        # 汎用パーサーでファイルを解析
        with vmd_profile.scope("vmd_parse" if suffix == ".vmd" else "model_parse"):
            parsed_data = parse_mmd_file(
                filepath,
                use_native_pmx_parse=strategy.use_native_pmx_parse,
                require_native_pmx_parse=strategy.require_native_pmx_parse,
            )
        parse_completed = True
        if suffix == ".vmd":
            vmd_profile.set_extra("vmd_path", str(Path(filepath).resolve()))
            for attr in ("bone_frames", "morph_frames", "camera_frames", "light_frames"):
                vmd_profile.set_extra(attr, len(getattr(parsed_data, attr, []) or []))
        _emit_progress(progress_callback, 12)

        # 手動reload後はクラスIDがずれて isinstance が失敗することがあるため、
        # ファイル拡張子でインポーターを選ぶ。
        if suffix == ".pmd":
            with _scoped_settings_override(options):
                model_root = pmx_importer.import_pmx_file(
                    parsed_data,
                    filepath,
                    import_scale,
                    options,
                    progress_callback=progress_callback,
                    is_pmd=True,
                )
            return _post_model_import_control_rig(model_root, options)

        elif suffix == ".vmd":
            _resolve_vmd_content_route(parsed_data, options)
            return vmd_importer.import_vmd_file(
                parsed_data,
                filepath,
                options,
                progress_callback=progress_callback,
            )

        else:
            raise MMDImportException(f"Unsupported data type returned from parser: {type(parsed_data)}")

    except Exception as e:
        if suffix == ".vmd" and options.get("bake_motion", False) and not parse_completed:
            logger.warning(
                "VMD parser failed in bake mode; attempting runtime bake from raw bytes: %s",
                e,
            )
            vmd_data = VmdData()
            vmd_data.source_file = str(Path(filepath).resolve())
            return vmd_importer.import_vmd_file(
                vmd_data,
                filepath,
                options,
                progress_callback=progress_callback,
            )
        if isinstance(e, MMDImportException):
            raise
        logger.error(f"Failed to import {filepath}: {e}", exc_info=True)
        raise MMDImportException(f"Failed to import {filepath}: {e}") from e


@dataclass(frozen=True)
class ImportResult:
    """Result of a model or motion import."""

    model_root: Optional[str]  # full DAG path of the model; None for camera/light-only motion
    warnings: List[Any]
    diagnostics: Dict[str, Any]  # keys are not guaranteed


def _collect_warnings(profile: Dict[str, Any]) -> List[Any]:
    """Collect structured warnings accumulated in an import profile."""
    warnings = list(profile.get("warnings") or [])
    warnings.extend(profile.get("vmd_converter", {}).get("warnings") or [])
    warnings.extend(profile.get("bone_converter", {}).get("warnings") or [])
    warnings.extend(profile.get("bone_converter", {}).get("rig_converter", {}).get("warnings") or [])
    warnings.extend(profile.get("bone_morph_runtime", {}).get("warnings") or [])
    warnings.extend(profile.get("texture_issues") or [])
    warnings.extend(profile.get("mesh_converter", {}).get("unresolved_textures") or [])
    return warnings


def _physics_bake_warnings(model_root: str, profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return a warning if a requested physics bake left out the rigid bodies of the model."""
    from ..physics.bodies import read_rigid_bodies

    routing = profile.get("vmd_converter", {}).get("native_physics_bake", {})
    if routing.get("used") or not read_rigid_bodies(model_root):
        return []
    reason = routing.get("reason") or "runtime_bake_not_used"
    return [{
        "source": "mmd_importer",
        "code": "physics_bake_not_used",
        "message": f"The motion was baked without physics ({reason})",
        "model_root": model_root,
        "severity": "warning",
        "fallback": "motion_baked_without_physics",
    }]


def _run_import(
    path: str,
    options: Dict[str, Any],
    progress_callback: Optional[Callable[[int], None]],
) -> Any:
    """Run :func:`import_mmd_file` and report every failure as MMDImportException."""
    try:
        imported = import_mmd_file(path, options=options, progress_callback=progress_callback)
    except MMDImportException:
        raise
    except Exception as exc:
        raise MMDImportException(str(exc)) from exc
    if not imported:
        raise MMDImportException(f"Failed to import {path}")
    return imported


def _full_path(node: Any) -> str:
    """Return the full DAG path of an existing node."""
    from maya import cmds

    return cmds.ls(node, long=True)[0]


def import_model(
    path: Union[str, "os.PathLike[str]"],
    *,
    scale: float = 0.1,
    use_namespace: bool = False,
    custom_namespace: Optional[str] = None,
    setup_rig: bool = True,
    setup_bone_orientation: bool = True,
    import_physics: bool = True,
    import_morphs: bool = True,
    create_mmd_control_rig: bool = False,
    separate_meshes_by_material: bool = False,
    auto_resolve_textures: bool = True,
    disable_backface_culling: bool = True,
    use_mmd_renderer: Optional[bool] = None,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> ImportResult:
    """Import a PMX or PMD model into the current scene.

    ``scale`` is the size of one PMX unit in Maya units. The model keeps it for its motion and poses.

    ``use_mmd_renderer`` lets the MMD renderer draw the meshes; None enables it unless the viewport uses OpenGL.

    Raises:
        MMDImportException: The model could not be imported.
    """
    path = os.fspath(path)
    if Path(path).suffix.lower() == ".vmd":
        raise MMDImportException(f"Not a PMX or PMD model: {path}")
    if use_mmd_renderer is None:
        use_mmd_renderer = detect_effective_vp2_draw_api() not in {VP2_API_OPENGL, VP2_API_OPENGL_CORE}
    profile: Dict[str, Any] = {}
    options = {
        "scale": scale,
        "use_namespace": use_namespace,
        "custom_namespace": custom_namespace,
        "setup_rig": setup_rig,
        "setup_bone_orientation": setup_bone_orientation,
        "import_physics": import_physics,
        "import_morphs": import_morphs,
        "create_mmd_control_rig": create_mmd_control_rig,
        "separate_meshes_by_material": separate_meshes_by_material,
        "auto_resolve_textures": auto_resolve_textures,
        "disable_backface_culling": disable_backface_culling,
        "use_cpp_vp2_ownership": use_mmd_renderer,
        # PMD only: always the Python parser, whatever the saved settings say.
        "use_native_pmx_parse": False,
        "require_native_pmx_parse": False,
        "profile": profile,
    }
    root = _run_import(path, options, progress_callback)
    return ImportResult(_full_path(root), _collect_warnings(profile), profile)


def import_vmd(
    path: Union[str, "os.PathLike[str]"],
    model_root: Optional[str] = None,
    *,
    pmx_bytes: Optional[bytes] = None,
    pmx_path: Optional[str] = None,
    scene_fps: int = 30,
    motion_scale: Optional[float] = None,
    use_animation_layers: bool = True,
    import_camera_animation: bool = True,
    import_light_animation: bool = True,
    clear_existing_motion: bool = False,
    use_mmd_control_rig: bool = False,
    use_quaternion_interpolation: Optional[bool] = None,
    use_vmd_rotation_time_curve: bool = False,
    bake_motion: bool = False,
    bake_physics: bool = False,
    reduce_bake_keys: bool = False,
    reduce_translate_tolerance: float = 5.0e-4,
    reduce_rotate_tolerance_radians: float = 1.0e-4,
    reduce_morph_tolerance: float = 1.0e-3,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> ImportResult:
    """Apply a VMD motion to a model, or to the scene camera and light.

    ``model_root`` is required for bone, morph or IK motion and ignored for camera/light-only files.
    ``pmx_bytes`` or ``pmx_path`` is the bake source; without one, the file the model was imported from is used.
    ``motion_scale`` scales movement; None uses the scale the model was imported at. For camera/light-only files
    None uses the scale all models in the scene share.
    ``scene_fps`` (24, 30 or 60) sets the scene frame rate; frame numbers are kept.
    ``bake_physics`` also turns on ``bake_motion``; the result has a warning if the physics could not be used.
    The ``reduce_*`` options work only when motion is baked.

    Raises:
        MMDImportException: The motion could not be imported.
    """
    path = os.fspath(path)
    if Path(path).suffix.lower() != ".vmd":
        raise MMDImportException(f"Not a VMD motion: {path}")
    profile: Dict[str, Any] = {}
    options = {
        "target_model": model_root,
        "pmx_bytes": pmx_bytes,
        "pmx_path": pmx_path,
        "scene_fps": scene_fps,
        "motion_scale": motion_scale,
        "use_animation_layers": use_animation_layers,
        "import_camera_animation": import_camera_animation,
        "import_light_animation": import_light_animation,
        "clear_existing_motion": clear_existing_motion,
        "use_mmd_control_rig": use_mmd_control_rig,
        "use_quaternion_interpolation": use_quaternion_interpolation,
        "use_vmd_rotation_time_curve": use_vmd_rotation_time_curve,
        "bake_motion": bake_motion or bake_physics,
        "bake_physics": bake_physics,
        "reduce_bake_keys": reduce_bake_keys,
        "reduce_translate_tolerance": reduce_translate_tolerance,
        "reduce_rotate_tolerance_radians": reduce_rotate_tolerance_radians,
        "reduce_morph_tolerance": reduce_morph_tolerance,
        "profile": profile,
    }
    _run_import(path, options, progress_callback)
    # The importer drops target_model from the options for camera/light-only files.
    root = options.get("target_model")
    warnings = _collect_warnings(profile)
    if bake_physics and root:
        warnings.extend(_physics_bake_warnings(root, profile))
    return ImportResult(_full_path(root) if root else None, warnings, profile)

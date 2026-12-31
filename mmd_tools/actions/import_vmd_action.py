"""Action boundary for VMD animation import execution."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from ..adapters import MayaCmdsAdapter
from ..io.mmd_importer import import_mmd_file
from ..validation.option_keys import unknown_option_error
from .import_model_action import INTERNAL_OPTIONS as _MODEL_INTERNAL, PUBLIC_OPTIONS as _MODEL_PUBLIC
from .import_result import (
    OUTCOME_FATAL,
    OUTCOME_PARTIAL,
    OUTCOME_SUCCESS,
    classify_import_outcome,
    warnings_from_options,
)

__all__ = [
    "OUTCOME_FATAL",
    "OUTCOME_PARTIAL",
    "OUTCOME_SUCCESS",
    "ImportVmdAction",
    "ImportVmdRequest",
    "ImportVmdResult",
]


PUBLIC_OPTIONS = frozenset({
    "target_model", "pmx_bytes", "pmx_path", "vmd_fps", "motion_scale", "use_animation_layers",
    "import_camera_animation", "import_light_animation", "clear_existing_motion",
    "create_mmd_control_rig", "use_quaternion_interpolation", "bake_mode",
    "use_native_physics_bake", "reduce_bake_keys", "reduce_translate_tolerance",
    "reduce_rotate_tolerance", "reduce_morph_tolerance",
})
INTERNAL_OPTIONS = frozenset({
    "profile", "scene_animation_only", "start_frame", "import_bone_animation",
    "import_morph_animation", "resample_curves", "use_vmd_rotation_time_curve",
    "use_live_runtime",
})
# The file presenter and probes merge model settings into VMD requests.
INTERNAL_OPTIONS |= (_MODEL_PUBLIC | _MODEL_INTERNAL) - PUBLIC_OPTIONS


@dataclass
class ImportVmdRequest:
    """Request data for importing a VMD animation."""

    file_path: str
    options: Dict[str, Any]
    create_new_scene: bool = False
    progress_callback: Optional[Callable[[int], None]] = None


@dataclass
class ImportVmdResult:
    """Result data returned by VMD animation import."""

    root_node: Any = None
    succeeded: bool = False
    error: Optional[Exception] = None
    warnings: List[Any] = field(default_factory=list)
    # success | partial | fatal. None means callers should derive from succeeded/error/warnings.
    outcome: Optional[str] = None


class ImportVmdAction:
    """Execute the Maya-side VMD animation import."""

    def __init__(
        self,
        importer: Optional[Callable[..., Any]] = None,
        new_scene: Optional[Callable[[], None]] = None,
        maya_adapter: Optional[MayaCmdsAdapter] = None,
    ):
        self._importer = importer
        self._maya_adapter = maya_adapter
        self._new_scene = new_scene or self._create_new_scene

    def execute(self, request: ImportVmdRequest) -> ImportVmdResult:
        """Run VMD import and convert backend failures into a result object."""
        try:
            error = unknown_option_error(request.options, PUBLIC_OPTIONS, INTERNAL_OPTIONS)
            if error is not None:
                raise error
            if request.create_new_scene:
                self._new_scene()
            importer = self._importer or import_mmd_file
            kwargs = {"options": request.options}
            if request.progress_callback is not None:
                kwargs["progress_callback"] = request.progress_callback
            root_node = importer(request.file_path, **kwargs)
        except Exception as exc:
            return ImportVmdResult(error=exc, outcome=OUTCOME_FATAL)
        warnings = warnings_from_options(request.options)
        return ImportVmdResult(
            root_node=root_node,
            succeeded=bool(root_node),
            warnings=warnings,
            outcome=classify_import_outcome(root_node, warnings),
        )

    def _create_new_scene(self) -> None:
        adapter = self._maya_adapter or MayaCmdsAdapter()
        adapter.new_scene(force=True)

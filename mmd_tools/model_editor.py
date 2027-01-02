"""Edit the materials, bones and morphs of a model in the Maya scene.

This module is the structural transaction boundary for product authoring.  It
computes complete immutable targets for generic structural edits, while the
adjacent Material swap uses a dedicated narrow transaction.  Binding
operations run without opening nested chunks and every path fails closed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import is_dataclass, replace
import math
from typing import Any, Callable, Iterable, List, Tuple, Union

from mmd_tools.adapters import maya_bone_authoring
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_material_authoring import MaterialReindexResult, MayaMaterialAuthoring
from mmd_tools.adapters.maya_morph_authoring import apply_morph_spec_change, maya_runtime_rebuilders
from mmd_tools.adapters.maya_scene_metadata_backend import MayaSceneMetadataBackend
from mmd_tools.adapters.scene_metadata_adapter import SceneMetadataAdapter
from mmd_tools.core import model_registry
from mmd_tools.core.bone_authoring import (
    BoneReference,
    BoneResetPlan,
    classify_bone_change,
    keep_bone_rest_and_tail,
    reindex_bones,
    replace_bone as replace_bone_spec,
    replace_bone_semantic as replace_bone_semantic_spec,
    unregister_bone,
    validate_bone_references,
)
from mmd_tools.core.display_frame_metadata import (
    display_frames_error,
    display_frames_from_json,
    display_frames_to_json,
)
from mmd_tools.core.material_authoring import (
    classify_material_change,
    delete_material,
    move_material as move_material_spec,
    reindex_materials,
)
from mmd_tools.core.model_spec import (
    MmdBoneSpec,
    MmdMaterialSpec,
    MmdModelInfo,
    MmdModelSpec,
    MmdMorphSpec,
)
from mmd_tools.core.material_read_projection import (
    MaterialAssignmentSummary,
    MaterialDetailProjection,
    MaterialListProjection,
    normalize_material_detail_projection,
    normalize_material_list_projection,
)
from mmd_tools.core.morph_authoring import (
    classify_morph_change,
    delete_morph as delete_morph_spec,
    MorphReindexResult,
    reindex_morphs as reindex_morphs_spec,
    replace_morph as replace_morph_spec,
    replace_morph_offsets as replace_morph_offsets_spec,
)
from mmd_tools.core.morph_metadata_reader import read_morph_entries
from mmd_tools.core.morph_read_projection import (
    MorphAuthoringReadSnapshot,
    normalize_morph_authoring_snapshot,
)
from mmd_tools.core.morph_topology import (
    MorphTopologyInspection,
    serialize_group_topology,
)
from mmd_tools.core.pmx_data.bone import PmxBoneFlag
from mmd_tools.core.pmx_data.display_frame import PmxDisplayFrame
from mmd_tools.core.logger import get_logger
from mmd_tools.core.constants import ATTR_MMD_BONE_INDEX, ATTR_MMD_DISPLAY_FRAMES_JSON
from mmd_tools.adapters.transaction_runner import TransactionFailure, TransactionRunner


logger = get_logger(__name__)
_REHYDRATED_SPEC_TYPE_IDS: set[int] = set()
_REHYDRATED_PROJECTION_TYPE_IDS: set[tuple[str, int]] = set()


class ModelEditorError(RuntimeError):
    """Raised when a structural Maya authoring transaction fails closed."""


def build_editor_parts(cmds_module: Any | None = None, *, registry_api: Any = model_registry) -> dict[str, Any]:
    """Create the arguments of ``ModelEditor`` that share one adapter and metadata backend."""
    cmds_adapter = MayaCmdsAdapter(cmds_module)
    metadata_backend = MayaSceneMetadataBackend(cmds_adapter)
    rebuilders = maya_runtime_rebuilders()

    def apply_morph_change(root: str, old_spec: Any, new_spec: Any) -> Any:
        return apply_morph_spec_change(
            root,
            old_spec,
            new_spec,
            cmds_adapter,
            registry_api=registry_api,
            runtime_rebuilders=rebuilders,
        )

    return {
        "metadata_adapter": SceneMetadataAdapter(metadata_backend),
        "metadata_backend": metadata_backend,
        "material_authoring": MayaMaterialAuthoring(
            cmds_adapter,
            registry_api=registry_api,
            mutation_boundary=metadata_backend.mark_mutation,
        ),
        "cmds_adapter": cmds_adapter,
        "morph_authoring": apply_morph_change,
    }


class ModelEditor:
    """Read and edit the MMD data of models. Create one with ``ModelEditor()`` and reuse it for every edit.

    Each edit is one undo step.
    """

    def __init__(
        self,
        metadata_adapter: Any | None = None,
        metadata_backend: Any | None = None,
        material_authoring: Any | None = None,
        cmds_adapter: Any | None = None,
        *,
        bone_api: Any = maya_bone_authoring,
        morph_authoring: Any | None = None,
    ) -> None:
        if metadata_adapter is None:
            parts = build_editor_parts()
            metadata_adapter = parts["metadata_adapter"]
            metadata_backend = parts["metadata_backend"]
            material_authoring = parts["material_authoring"]
            cmds_adapter = parts["cmds_adapter"]
            morph_authoring = parts["morph_authoring"]
        self._require_methods(metadata_adapter, ("read_spec",), "metadata_adapter")
        self._require_methods(
            metadata_backend,
            (
                "begin_write",
                "rebase_write_bindings",
                "apply_model_metadata",
                "apply_bone_metadata",
                "apply_material_metadata",
                "apply_morph_metadata",
                "commit_write",
                "rollback_write",
            ),
            "metadata_backend",
        )
        self._require_methods(
            material_authoring,
            ("create_material", "resolve_material", "delete_material"),
            "material_authoring",
        )
        self._require_methods(
            cmds_adapter,
            ("object_exists", "ls", "list_relatives", "xform"),
            "cmds_adapter",
        )
        self._require_methods(
            bone_api,
            (
                "capture_rest_position",
                "register_existing_joint",
                "apply_bone_reindex",
                "unregister_existing_joint",
            ),
            "bone_api",
        )
        self._metadata = metadata_adapter
        self._backend = metadata_backend
        self._materials = material_authoring
        self._cmds = cmds_adapter
        self._bones = bone_api
        self._morphs = morph_authoring

    def read_spec(self, model_root: str) -> MmdModelSpec:
        """Read the whole model from the scene."""
        return self._read_current(model_root, "read_spec")

    def read_material(self, model_root: str, material: Union[int, str]) -> MmdMaterialSpec:
        """Read one material, given by its name or PMX index, without reading the whole model."""
        root = self._canonical_existing_node(model_root)
        items = self.read_material_list_projection(root).items
        index, node = self._find_item(
            "material", material, ((item.index, item.semantic.name, item.maya_node) for item in items)
        )
        return self.read_material_value(root, index, node)

    def read_bone(self, model_root: str, bone: Union[int, str]) -> MmdBoneSpec:
        """Read one bone, given by its name or PMX index, without reading the whole model."""
        root = self._canonical_existing_node(model_root)
        try:
            references = self._backend.read_bone_references(root)
            index, node = self._find_item("bone", bone, ((ref.index, ref.name, ref.maya_node) for ref in references))
            return self._backend.read_bone_strict(root, node, index, references)
        except ModelEditorError:
            raise
        except Exception as exc:
            raise ModelEditorError(f"read_bone failed for root {model_root!r}: {exc}") from exc

    def read_morph(self, model_root: str, morph: Union[int, str]) -> MmdMorphSpec:
        """Read one morph, given by its name or PMX index, without reading the whole model."""
        root = self._canonical_existing_node(model_root)
        try:
            references = self._backend.read_morph_references(root)
        except Exception as exc:
            raise ModelEditorError(f"read_morph failed for root {model_root!r}: {exc}") from exc
        return self.read_morph_value(root, *self._find_item("morph", morph, references))

    @staticmethod
    def _find_item(kind: str, wanted: Union[int, str], items: Iterable[Tuple[int, str, str]]) -> Tuple[int, str]:
        """Return the index and node of the one ``(index, name, node)`` with this name or index."""
        by_index = not isinstance(wanted, str)
        matches = [(index, node) for index, name, node in items if (index if by_index else name) == wanted]
        if len(matches) == 1:
            return matches[0]
        if by_index:
            raise ModelEditorError(f"the model has no {kind} with index {wanted!r}")
        if not matches:
            raise ModelEditorError(f"the model has no {kind} named {wanted!r}; a PMX index also works")
        indices = ", ".join(str(index) for index, _node in sorted(matches))
        raise ModelEditorError(f"{len(matches)} {kind}s are named {wanted!r}; pass one of these indices: {indices}")

    def read_material_list_projection(self, model_root: str) -> MaterialListProjection:
        """Read one immutable Material list/assignment refresh generation."""

        reader = getattr(self._backend, "read_material_list_projection", None)
        if not callable(reader):
            raise ModelEditorError(
                "material list projection reader is unavailable"
            )
        try:
            result = reader(model_root)
        except Exception as exc:
            raise ModelEditorError(
                f"read_material_list_projection failed for root {model_root!r}: {exc}"
            ) from exc
        observed_result = result
        try:
            result, rehydrated = normalize_material_list_projection(result)
        except Exception as exc:
            raise ModelEditorError(
                "material list projection reader returned an invalid result: "
                f"{exc}"
            ) from exc
        if result.root_identity != model_root:
            raise ModelEditorError(
                "material list projection returned the wrong root"
            )
        if rehydrated:
            self._log_projection_rehydration("list", observed_result, result)
        return result

    def read_material_detail_projection(
        self,
        model_root: str,
        index: int,
        binding: str,
        assignment: MaterialAssignmentSummary,
    ) -> MaterialDetailProjection:
        """Read one immutable selected-material detail generation."""

        reader = getattr(self._backend, "read_material_detail_projection", None)
        if not callable(reader):
            raise ModelEditorError(
                "material detail projection reader is unavailable"
            )
        try:
            result = reader(model_root, index, binding, assignment)
        except Exception as exc:
            raise ModelEditorError(
                f"read_material_detail_projection failed for root {model_root!r}: {exc}"
            ) from exc
        observed_result = result
        try:
            result, rehydrated = normalize_material_detail_projection(result)
        except Exception as exc:
            raise ModelEditorError(
                "material detail projection reader returned an invalid result: "
                f"{exc}"
            ) from exc
        if (
            result.root_identity != model_root
            or result.material.index != index
            or result.material.maya_node != binding
        ):
            raise ModelEditorError(
                "material detail projection returned the wrong binding"
            )
        if rehydrated:
            self._log_projection_rehydration("detail", observed_result, result)
        return result

    def read_morph_authoring_snapshot(self, model_root: str) -> MorphAuthoringReadSnapshot:
        """Read one combined semantic/runtime Morph refresh generation."""
        reader = getattr(self._backend, "read_morph_authoring_snapshot", None)
        if not callable(reader):
            raise ModelEditorError(
                "morph authoring snapshot reader is unavailable"
            )
        try:
            result = reader(model_root)
        except Exception as exc:
            raise ModelEditorError(
                f"read_morph_authoring_snapshot failed for root {model_root!r}: {exc}"
            ) from exc
        observed_result = result
        try:
            result, rehydrated = normalize_morph_authoring_snapshot(result)
        except Exception as exc:
            raise ModelEditorError(
                "morph authoring snapshot reader returned an invalid result: "
                f"{exc}"
            ) from exc
        if result.projection.root_identity != model_root:
            raise ModelEditorError(
                "morph authoring snapshot returned the wrong root"
            )
        if rehydrated:
            self._log_morph_snapshot_rehydration(observed_result, result)
        return result

    def update_model_info(self, model_root: str, info: MmdModelInfo) -> MmdModelInfo:
        """Replace the names and comments of a model and return them as stored."""
        if not isinstance(info, MmdModelInfo):
            raise ModelEditorError("update_model_info requires an MmdModelInfo")
        current = self._read_current(model_root, "update_model_info")
        if info == current.model:
            return info
        target = replace(current, model=info)
        return self._execute(model_root, "update_model_info", target, lambda: target).model

    def begin_info_metadata_edit(self, model_root: str, attr: str) -> Any:
        """Begin one focus-spanning Info edit with a fixed root and target."""
        try:
            return self._backend.begin_info_metadata_edit(model_root, attr)
        except Exception as exc:
            raise ModelEditorError(
                f"begin_info_metadata_edit failed for root {model_root!r}: {exc}"
            ) from exc

    def update_info_metadata_edit(self, session: Any, value: str) -> bool:
        """Update the session target without reading unrelated scene data."""
        try:
            return self._backend.apply_info_metadata_edit(
                session.root, session, value
            )
        except Exception as exc:
            try:
                self._backend.rollback_info_metadata_edit(session.root, session)
            except Exception as rollback_exc:
                error = ModelEditorError(
                    f"update_info_metadata_edit failed: {exc}; rollback failed: {rollback_exc}"
                )
                error.rollback_pending = getattr(
                    rollback_exc, "rollback_pending", True
                )
                error.rollback_verified = False
                raise error from rollback_exc
            error = ModelEditorError(
                f"update_info_metadata_edit failed: {exc}"
            )
            error.rollback_pending = False
            error.rollback_verified = True
            raise error from exc

    def commit_info_metadata_edit(self, session: Any) -> bool:
        """Commit an Info edit after exact final readback."""
        try:
            return self._backend.commit_info_metadata_edit(session.root, session)
        except Exception as exc:
            try:
                self._backend.rollback_info_metadata_edit(session.root, session)
            except Exception as rollback_exc:
                error = ModelEditorError(
                    f"commit_info_metadata_edit failed: {exc}; rollback failed: {rollback_exc}"
                )
                error.rollback_pending = getattr(
                    rollback_exc, "rollback_pending", True
                )
                error.rollback_verified = False
                raise error from rollback_exc
            error = ModelEditorError(
                f"commit_info_metadata_edit failed: {exc}"
            )
            error.rollback_pending = False
            error.rollback_verified = True
            raise error from exc

    def rollback_info_metadata_edit(self, session: Any) -> None:
        """Rollback an incomplete Info edit without retargeting it."""
        try:
            self._backend.rollback_info_metadata_edit(session.root, session)
        except Exception as exc:
            error = ModelEditorError(
                f"rollback_info_metadata_edit failed: {exc}"
            )
            error.rollback_pending = getattr(exc, "rollback_pending", True)
            error.rollback_verified = False
            raise error from exc

    def inspect_morph_topology(self, model_root: str) -> MorphTopologyInspection:
        """Check whether the data that drives group and flip morphs matches their offsets."""
        inspect = getattr(self._backend, "inspect_morph_topology", None)
        if not callable(inspect):
            raise ModelEditorError(
                "morph topology inspection is unavailable"
            )
        result = inspect(model_root)
        if not isinstance(result, MorphTopologyInspection):
            raise ModelEditorError(
                "morph topology inspection returned an invalid result"
            )
        return result

    def repair_morph_topology(self, model_root: str) -> MorphTopologyInspection:
        """Rebuild the data that drives group and flip morphs from their offsets.

        Raises:
            ModelEditorError: There is nothing to repair, or an offset itself is wrong.
        """
        inspection = self.inspect_morph_topology(model_root)
        if not inspection.repairable:
            raise ModelEditorError("morph topology is not repairable")
        source = serialize_group_topology(inspection.expected)

        def mutate(_targets: tuple[Any, ...]) -> str:
            result = self._backend.apply_morph_topology_repair(model_root, source)
            if not isinstance(result, str):
                raise TypeError("morph topology repair returned an invalid result")
            return result

        def verify_and_commit(result: str, _targets: tuple[Any, ...]) -> None:
            try:
                self._backend.commit_morph_topology_repair(model_root, result)
            except Exception as exc:
                raise RuntimeError(f"verify/commit failed: {exc}") from exc

        self._run_transaction(
            model_root,
            "repair_morph_topology",
            (model_root,),
            lambda _targets: self._backend.begin_morph_topology_repair(
                model_root, source
            ),
            mutate,
            verify_and_commit,
        )
        return self.inspect_morph_topology(model_root)

    def begin_morph_preview(
        self, model_root: str, target_plugs: Sequence[str]
    ) -> Any:
        """Begin one event-spanning preview action with a fixed write-set."""
        try:
            return self._backend.begin_morph_preview(model_root, target_plugs)
        except Exception as exc:
            raise ModelEditorError(
                f"begin_morph_preview failed for root {model_root!r}: {exc}"
            ) from exc

    def update_morph_preview(self, session: Any, value: float) -> int:
        """Update every fixed target without rediscovering scene bindings."""
        try:
            values = (value,) * len(session.targets)
            return self._backend.apply_morph_preview(session.root, session, values)
        except Exception as exc:
            try:
                self._backend.rollback_morph_preview(session.root, session)
            except Exception as rollback_exc:
                raise ModelEditorError(
                    f"update_morph_preview failed: {exc}; rollback failed: {rollback_exc}"
                ) from rollback_exc
            raise ModelEditorError(
                f"update_morph_preview failed: {exc}"
            ) from exc

    def commit_morph_preview(self, session: Any) -> int:
        """Commit an event-spanning preview after exact target readback."""
        try:
            return self._backend.commit_morph_preview(session.root, session)
        except Exception as exc:
            try:
                self._backend.rollback_morph_preview(session.root, session)
            except Exception as rollback_exc:
                raise ModelEditorError(
                    f"commit_morph_preview failed: {exc}; rollback failed: {rollback_exc}"
                ) from rollback_exc
            raise ModelEditorError(
                f"commit_morph_preview failed: {exc}"
            ) from exc

    def rollback_morph_preview(self, session: Any) -> None:
        """Rollback an incomplete preview action without retargeting it."""
        try:
            self._backend.rollback_morph_preview(session.root, session)
        except Exception as exc:
            raise ModelEditorError(
                f"rollback_morph_preview failed: {exc}"
            ) from exc

    def reset_morph_preview(
        self, model_root: str, target_plugs: Sequence[str]
    ) -> int:
        """Reset a fixed target set in one synchronous transaction."""
        return self._apply_morph_preview_value(
            model_root, target_plugs, 0.0, "reset_morph_preview", "Reset MMD Morph Preview"
        )

    def set_morph_preview(
        self, model_root: str, target_plugs: Sequence[str], value: float
    ) -> int:
        """Apply one non-drag preview value as one synchronous UI action."""
        return self._apply_morph_preview_value(
            model_root, target_plugs, value, "set_morph_preview", "MMD Morph Preview"
        )

    def _apply_morph_preview_value(
        self,
        model_root: str,
        target_plugs: Sequence[str],
        value: float,
        operation: str,
        chunk_name: str,
    ) -> int:
        holder: dict[str, Any] = {}

        def begin(_targets: tuple[Any, ...]) -> None:
            holder["session"] = self._backend.begin_morph_preview(
                model_root, target_plugs, chunk_name=chunk_name
            )

        def mutate(_targets: tuple[Any, ...]) -> int:
            session = holder["session"]
            return self._backend.apply_morph_preview(
                model_root, session, (value,) * len(session.targets)
            )

        return TransactionRunner[int](
            operation,
            tuple(target_plugs),
            begin=begin,
            mutate=mutate,
            verify_and_commit=lambda result, _targets: self._backend.commit_morph_preview(
                model_root, holder["session"]
            ),
            rollback=lambda _targets: self._backend.rollback_morph_preview(
                model_root, holder["session"]
            ),
            error_factory=lambda failure: self._transaction_error(model_root, failure),
        ).run()

    def read_display_frames(self, model_root: str) -> List[PmxDisplayFrame]:
        """Read the display frames of a model in order."""
        if not self._cmds.attribute_exists(ATTR_MMD_DISPLAY_FRAMES_JSON, model_root):
            return []
        raw = self._cmds.get_attr(f"{model_root}.{ATTR_MMD_DISPLAY_FRAMES_JSON}")
        frames = []
        for values in display_frames_from_json(raw):
            frame = PmxDisplayFrame()
            vars(frame).update(values)
            frames.append(frame)
        return frames

    def replace_display_frames(self, model_root: str, frames: Sequence[PmxDisplayFrame]) -> None:
        """Replace all display frames of a model.

        ``Root`` with at least one bone and the facial frame, which holds only morphs, are required.

        Raises:
            ModelEditorError: A required frame or name is missing, or an element is not in the model.
        """
        payload = display_frames_to_json(frames)
        error = display_frames_error(
            display_frames_from_json(payload), *self._bone_and_morph_indices(model_root)
        )
        if error:
            raise ModelEditorError(error)
        begin = getattr(self._backend, "begin_display_frames_write", None)
        apply = getattr(self._backend, "apply_display_frames_write", None)
        commit = getattr(self._backend, "commit_display_frames_write", None)
        if not callable(begin) or not callable(apply) or not callable(commit):
            raise ModelEditorError(
                "display frame write requires narrow metadata transaction APIs"
            )

        def mutate(_targets: tuple[Any, ...]) -> str:
            apply(model_root, payload)
            return payload

        self._run_transaction(
            model_root,
            "replace_display_frames",
            (model_root, ATTR_MMD_DISPLAY_FRAMES_JSON),
            lambda _targets: begin(model_root),
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def _bone_and_morph_indices(self, model_root: str) -> tuple[set[int], set[int]]:
        """Return the PMX indices in use without reading the whole model."""
        joints = self._cmds.list_relatives(model_root, allDescendents=True, fullPath=True, type="joint") or []
        bones = {
            int(self._cmds.get_attr(f"{joint}.{ATTR_MMD_BONE_INDEX}"))
            for joint in joints
            if self._cmds.attribute_exists(ATTR_MMD_BONE_INDEX, joint)
        }
        return bones, {int(entry["index"]) for entry in read_morph_entries(self._cmds, model_root)}

    def read_material_value(
        self,
        model_root: str,
        index: int,
        binding: str,
    ) -> MmdMaterialSpec:
        """Read one selected material without reading unrelated metadata."""
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ModelEditorError("material index must be a non-negative integer")
        if not isinstance(binding, str) or not binding.strip():
            raise ModelEditorError("material binding must be a non-empty string")
        reader = getattr(self._metadata, "read_material_value", None)
        if not callable(reader):
            raise ModelEditorError(
                "read_material_value requires a selected-material metadata reader"
            )
        try:
            material = reader(model_root, binding, index)
        except Exception as exc:
            raise ModelEditorError(
                f"read_material_value failed for root {model_root!r}: {exc}"
            ) from exc
        if not isinstance(material, MmdMaterialSpec):
            raise ModelEditorError("selected-material reader returned an invalid material")
        if material.index != index or material.maya_node != binding:
            raise ModelEditorError("selected-material reader returned the wrong binding")
        return material

    def read_bone_value(
        self,
        model_root: str,
        index: int,
        binding: str,
    ) -> MmdBoneSpec:
        """Read one selected bone without reading unrelated model metadata."""
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ModelEditorError("bone index must be a non-negative integer")
        if not isinstance(binding, str) or not binding.strip():
            raise ModelEditorError("bone binding must be a non-empty string")
        reader = getattr(self._metadata, "read_bone_value", None)
        if not callable(reader):
            raise ModelEditorError(
                "read_bone_value requires a selected-bone metadata reader"
            )
        try:
            bone = reader(model_root, binding, index)
        except Exception as exc:
            raise ModelEditorError(
                f"read_bone_value failed for root {model_root!r}: {exc}"
            ) from exc
        if not isinstance(bone, MmdBoneSpec):
            raise ModelEditorError("selected-bone reader returned an invalid bone")
        if bone.index != index or bone.maya_node != binding:
            raise ModelEditorError("selected-bone reader returned the wrong binding")
        return bone

    def read_morph_value(
        self,
        model_root: str,
        index: int,
        binding: str,
    ) -> MmdMorphSpec:
        """Read one selected morph without enumerating the model spec."""
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ModelEditorError("morph index must be a non-negative integer")
        if not isinstance(binding, str) or not binding.strip():
            raise ModelEditorError("morph binding must be a non-empty string")
        reader = getattr(self._metadata, "read_morph_value", None)
        if not callable(reader):
            raise ModelEditorError(
                "read_morph_value requires a selected-morph metadata reader"
            )
        try:
            morph = reader(model_root, binding, index)
        except Exception as exc:
            raise ModelEditorError(
                f"read_morph_value failed for root {model_root!r}: {exc}"
            ) from exc
        if not isinstance(morph, MmdMorphSpec):
            raise ModelEditorError("selected-morph reader returned an invalid morph")
        if morph.index != index or morph.maya_node != binding:
            raise ModelEditorError("selected-morph reader returned the wrong binding")
        return morph

    def create_model(self, template_id: str, name: str, name_english: str = "") -> str:
        """Create a model from a bundled template and return its root.

        ``list_model_templates`` returns the template IDs.

        Raises:
            ValueError: The template does not exist.
        """
        from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer

        return MayaModelTemplateInitializer(
            self._cmds,
            metadata_backend_factory=lambda _adapter: self._backend,
            material_authoring_factory=lambda _adapter: self._materials,
        ).create(template_id, name, name_english).root

    # Material operations -------------------------------------------------
    def create_material(
        self,
        model_root: str,
    ) -> MmdMaterialSpec:
        """Add a material with default values. The shading engine of its ``maya_node`` assigns it to meshes."""
        next_index = self._narrow_next_material_index(model_root, "create_material")
        material = MmdMaterialSpec(
            name=f"Material {next_index}",
            name_english=f"Material {next_index}",
            index=next_index,
        )
        return self._execute_material_create(model_root, "create_material", material)

    def duplicate_material(
        self,
        model_root: str,
        source_index: int,
    ) -> MmdMaterialSpec:
        """Copy a material and add it at the end."""
        try:
            source = self._metadata.read_material_value_by_index(model_root, source_index)
            next_index = self._metadata.next_material_index(model_root)
        except Exception as exc:
            raise ModelEditorError(
                f"duplicate_material narrow read failed for root {model_root!r}: {exc}"
            ) from exc
        if not isinstance(source, MmdMaterialSpec):
            raise ModelEditorError("selected material reader returned an invalid material")
        duplicated = replace(
            source,
            index=next_index,
            name=f"{source.name} Copy",
            name_english=f"{source.name_english} Copy",
            maya_node=None,
        )
        if not isinstance(source.maya_node, str) or not source.maya_node.strip():
            raise ModelEditorError(
                "duplicate_material source has no canonical shader binding"
            )
        return self._execute_material_create(
            model_root,
            "duplicate_material",
            duplicated,
            source_shader=source.maya_node,
        )

    def update_material(
        self,
        model_root: str,
        material: MmdMaterialSpec,
        *,
        outline_enabled: bool | None = None,
    ) -> MmdMaterialSpec:
        """Update one material and return it as stored.

        ``outline_enabled`` switches the DX11 viewport outline; ``None`` leaves it alone.
        """
        if not isinstance(material, MmdMaterialSpec):
            raise ModelEditorError("update_material requires an MmdMaterialSpec")
        if outline_enabled is not None and type(outline_enabled) is not bool:
            raise ModelEditorError("material outline intent must be bool or None")
        binding = material.maya_node
        previous = self.read_material_value(model_root, material.index, binding)
        route = classify_material_change(previous, material)
        if route == "noop" and outline_enabled is None:
            return previous

        commit_owner = self._metadata if outline_enabled is None else self._backend
        if route == "binding":
            write = self._materials.apply_material_binding_patch
            begin = self._backend.begin_material_binding_patch
            commit = commit_owner.commit_material_binding_patch
        else:
            write = self._materials.apply_material_value_patch
            begin = self._backend.begin_material_value_patch
            commit = commit_owner.commit_material_value_patch
            native_available = getattr(
                self._materials, "native_material_value_patch_available", None
            )
            if outline_enabled is None and callable(native_available) and native_available():
                write = self._materials.try_apply_native_material_value_patch

        if outline_enabled is None:
            return self._execute_material_patch(
                model_root,
                "update_material",
                previous,
                material,
                binding,
                begin,
                lambda: write(model_root, previous, material),
                commit,
            )

        outline_target: dict[str, Any] = {}
        native_outline_available = getattr(
            self._materials, "native_material_outline_patch_available", None
        )
        use_native_outline = (
            route != "binding"
            and callable(native_outline_available)
            and native_outline_available()
        )

        def write_with_outline() -> MmdMaterialSpec:
            if use_native_outline:
                result = self._materials.try_apply_native_material_outline_patch(
                    model_root,
                    previous,
                    material,
                    outline_enabled,
                    outline_target_sink=outline_target,
                )
                if not outline_target:
                    raise ValueError("native material outline patch returned no outline target")
                return result
            result = previous if route == "noop" else write(model_root, previous, material)
            outline_target.update(
                self._materials.apply_material_outline(
                    binding, outline_enabled, material.edge_size
                )
            )
            return result

        return self._execute_material_patch(
            model_root,
            "update_material",
            previous,
            material,
            binding,
            lambda root, node, old, new: begin(root, node, old, new, outline_enabled),
            write_with_outline,
            lambda root, node, target: commit(root, node, target, outline_target),
        )

    def delete_material(self, model_root: str, index: int) -> MmdModelSpec:
        """Delete a material and renumber the ones after it."""
        current = self._read_current(model_root, "delete_material")
        target = self._pure("delete_material", lambda: delete_material(current, index))
        structural_change = getattr(self._materials, "apply_material_spec_change", None)
        if not callable(structural_change):
            raise ModelEditorError(
                "delete_material requires apply_material_spec_change; no Maya writes were performed"
            )
        if not target.materials:
            raise ModelEditorError(
                "delete_material cannot remove the final material because no replacement binding exists"
            )
        replacement_shader = target.materials[0].maya_node
        if not isinstance(replacement_shader, str) or not replacement_shader:
            raise ModelEditorError(
                "delete_material replacement has no Maya binding identity"
            )

        def bind() -> MmdModelSpec:
            result = structural_change(
                model_root,
                current,
                target,
                replacement_shader,
            )
            if not isinstance(result, MmdModelSpec):
                raise TypeError("apply_material_spec_change returned an invalid spec")
            return result

        return self._execute(model_root, "delete_material", target, bind)

    def reindex_materials(
        self,
        model_root: str,
        ordered_indices: Sequence[int],
    ) -> MmdModelSpec:
        """Reorder the materials. ``ordered_indices`` lists every current index in the new order."""
        current = self._read_current(model_root, "reindex_materials")
        target = self._pure(
            "reindex_materials",
            lambda: reindex_materials(current, ordered_indices),
        )
        structural_change = getattr(self._materials, "apply_material_spec_change", None)
        if not callable(structural_change):
            raise ModelEditorError(
                "reindex_materials requires apply_material_spec_change; no Maya writes were performed"
            )

        def bind() -> MmdModelSpec:
            result = structural_change(model_root, current, target, None)
            if not isinstance(result, MmdModelSpec):
                raise TypeError("apply_material_spec_change returned an invalid spec")
            return result

        return self._execute(model_root, "reindex_materials", target, bind)

    def move_material(
        self,
        model_root: str,
        index: int,
        new_position: int,
    ) -> MmdModelSpec:
        """Move one material while preserving the full-spec return contract."""
        current = self._read_current(model_root, "move_material")
        target = self._pure(
            "move_material",
            lambda: move_material_spec(current, index, new_position),
        )
        structural_change = getattr(self._materials, "apply_material_reindex", None)
        if not callable(structural_change):
            raise ModelEditorError(
                "move_material requires apply_material_reindex; no Maya writes were performed"
            )

        def bind() -> MmdModelSpec:
            result = structural_change(model_root, current, target)
            if not isinstance(result, MmdModelSpec):
                raise TypeError("material reindex binding operation returned an invalid spec")
            return result

        return self._execute(model_root, "move_material", target, bind)

    def move_material_fast(
        self,
        model_root: str,
        index: int,
        new_position: int,
    ) -> MaterialReindexResult:
        """Move one adjacent material without constructing a full model spec."""
        begin = getattr(self._backend, "begin_material_reindex", None)
        structural_change = getattr(self._materials, "apply_material_reindex_fast", None)
        commit = getattr(self._metadata, "commit_material_reindex", None)
        if not all(callable(item) for item in (begin, structural_change, commit)):
            raise ModelEditorError(
                "move_material_fast requires the narrow material reindex APIs; no Maya writes were performed"
            )
        return self._execute_material_reindex_fast(
            model_root,
            "move_material_fast",
            index,
            new_position,
            begin,
            structural_change,
            commit,
        )

    # Bone operations -----------------------------------------------------
    def register_joint(self, model_root: str, joint: str) -> MmdBoneSpec:
        """Add a joint below the model to its MMD bones, at the end of the list.

        Its bone name is the joint name. Change it with `update_bone`.
        """
        canonical = self._canonical_existing_node(joint)
        prepare = getattr(self._bones, "prepare_selected_joint_registration", None)
        begin = getattr(self._backend, "begin_bone_register", None)
        commit = getattr(self._metadata, "commit_bone_register", None)
        writer = getattr(self._bones, "register_selected_joint", None)
        if not all(callable(item) for item in (prepare, begin, commit, writer)):
            raise ModelEditorError(
                "register_joint requires narrow bone registration APIs; "
                "no Maya writes were performed"
            )
        try:
            bone = prepare(model_root, canonical, self._cmds)
        except Exception as exc:
            raise ModelEditorError(
                f"register_joint preflight failed for root {model_root!r}: {exc}"
            ) from exc
        if not isinstance(bone, MmdBoneSpec) or bone.maya_node != canonical:
            raise ModelEditorError(
                "selected-joint registration preflight returned an invalid bone"
            )

        def bind() -> MmdBoneSpec:
            result = writer(model_root, bone, self._cmds)
            if not isinstance(result, MmdBoneSpec):
                raise TypeError("selected-joint registration returned an invalid bone")
            return result

        return self._execute_bone_register(model_root, "register_joint", bone, begin, bind, commit)

    def register_bone(self, model_root: str, bone: MmdBoneSpec) -> MmdBoneSpec:
        """Register an existing descendant joint through a narrow transaction."""
        if not isinstance(bone, MmdBoneSpec) or bone.maya_node is None:
            raise ModelEditorError(
                "register_bone requires an MmdBoneSpec with maya_node"
            )
        canonical = self._canonical_existing_node(bone.maya_node)
        bound_bone = replace(bone, maya_node=canonical)
        if bound_bone.flags & PmxBoneFlag.CONNECT_BONE:
            bound_bone = replace(bound_bone, tail_offset=None)
        elif bound_bone.tail_offset is None:
            bound_bone = replace(bound_bone, tail_offset=(0.0, 0.0, 0.0))
        begin = getattr(self._backend, "begin_bone_register", None)
        commit = getattr(self._metadata, "commit_bone_register", None)
        writer = getattr(self._bones, "register_existing_joint", None)
        if not callable(begin) or not callable(commit) or not callable(writer):
            raise ModelEditorError(
                "register_bone requires narrow bone registration APIs; no Maya writes were performed"
            )

        def bind() -> MmdBoneSpec:
            writer(model_root, bound_bone, self._cmds)
            return bound_bone

        return self._execute_bone_register(
            model_root, "register_bone", bound_bone, begin, bind, commit
        )

    def capture_rest(
        self,
        model_root: str,
        index: int,
        joint: str,
    ) -> MmdBoneSpec:
        """Use the current position of a joint as the rest position of its bone.

        ``joint`` is the ``maya_node`` of the bone. Other bones keep their rest positions.
        """
        canonical = self._canonical_existing_node(joint)
        bone = self.read_bone_value(model_root, index, canonical)
        if bone.maya_node is None:
            raise ModelEditorError(f"bone {index} has no Maya binding identity")
        if canonical != bone.maya_node:
            raise ModelEditorError(
                f"joint {canonical!r} is not the binding for bone {index}"
            )
        try:
            position = self._bones.capture_rest_position(
                model_root,
                bone.maya_node,
                self._cmds,
            )
        except Exception as exc:
            raise ModelEditorError(
                f"capture_rest preflight failed for root {model_root!r}: {exc}"
            ) from exc
        target = replace(bone, pmx_rest_position=position)
        if classify_bone_change(bone, target) == "noop":
            return bone
        structural_patch = getattr(self._bones, "apply_bone_value_patch", None)
        begin = getattr(self._backend, "begin_bone_value_patch", None)
        commit = getattr(self._metadata, "commit_bone_value_patch", None)
        if not callable(structural_patch) or not callable(begin) or not callable(commit):
            raise ModelEditorError(
                "capture_rest requires narrow bone binding/metadata APIs; "
                "no Maya writes were performed"
            )

        def bind() -> MmdBoneSpec:
            result = structural_patch(model_root, bone, target, self._cmds)
            if not isinstance(result, MmdBoneSpec):
                raise TypeError("bone value patch binding operation returned an invalid bone")
            return result

        return self._execute_bone_value_patch(
            model_root,
            "capture_rest",
            bone,
            target,
            bone.maya_node,
            begin,
            bind,
            commit,
        )

    def replace_bone(
        self,
        model_root: str,
        bone: MmdBoneSpec,
        world_position: Sequence[float],
    ) -> MmdModelSpec:
        """Replace one bone and its Maya position in one undo transaction."""
        current = self._read_current(model_root, "replace_bone")
        if not isinstance(bone, MmdBoneSpec):
            raise ModelEditorError("replace_bone requires an MmdBoneSpec")
        previous = self._bone(current, bone.index)
        if bone.maya_node is None:
            bone = replace(bone, maya_node=previous.maya_node)
        if bone.maya_node != previous.maya_node:
            raise ModelEditorError(
                f"bone {bone.index} binding identity cannot change"
            )
        if (
            isinstance(world_position, (str, bytes, bytearray))
            or not isinstance(world_position, Sequence)
            or len(world_position) != 3
        ):
            raise ModelEditorError(
                "world_position must contain exactly three finite numbers"
            )
        values: list[float] = []
        for value in world_position:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
            ):
                raise ModelEditorError(
                    "world_position must contain exactly three finite numbers"
                )
            values.append(float(value))
        bone = replace(
            bone,
            pmx_rest_position=(values[0], values[1], -values[2]),
        )
        target = self._pure("replace_bone", lambda: replace_bone_spec(current, bone))

        def bind() -> MmdModelSpec:
            self._cmds.xform(
                bone.maya_node,
                translation=values,
                worldSpace=True,
            )
            return target

        return self._execute(model_root, "replace_bone", target, bind)

    def read_bone_for_edit(
        self, model_root: str, index: int, binding: str
    ) -> tuple[MmdBoneSpec, tuple[BoneReference, ...]]:
        """Read one bone in full, with the names other bones are found by."""
        try:
            references = self._backend.read_bone_references(model_root)
            return self._backend.read_bone_strict(model_root, binding, index, references), references
        except Exception as exc:
            raise ModelEditorError(
                f"read_bone_for_edit failed for root {model_root!r}: {exc}"
            ) from exc

    def _update_bone_structure(self, model_root: str, bone: MmdBoneSpec) -> MmdBoneSpec:
        """Write only one joint; its name, which other bones store, is unchanged."""
        previous, references = self.read_bone_for_edit(model_root, bone.index, bone.maya_node)
        try:
            validate_bone_references(bone, {ref.index for ref in references})
        except Exception as exc:
            raise ModelEditorError(f"update_bone preflight failed: {exc}") from exc
        return self._run_transaction(
            model_root,
            "update_bone",
            (model_root, bone.maya_node),
            lambda _: self._backend.begin_bone_structure(model_root, previous, bone, references),
            lambda _: self._update_live_rig(model_root, self._backend.apply_bone_structure(model_root)),
            lambda _result, _targets: self._backend.commit_bone_structure(model_root),
        )

    def update_bone(self, model_root: str, bone: MmdBoneSpec) -> MmdBoneSpec:
        """Update one bone's settings and return it as stored.

        The rest position and tail always keep their current values.
        """
        if not isinstance(bone, MmdBoneSpec):
            raise ModelEditorError("update_bone requires an MmdBoneSpec")
        binding = bone.maya_node
        previous = self.read_bone_value(model_root, bone.index, binding)
        bone = keep_bone_rest_and_tail(previous, bone)
        route = classify_bone_change(previous, bone)
        if route == "noop":
            return previous
        if route == "value":
            return self._execute_bone_value_patch(
                model_root,
                "update_bone",
                previous,
                bone,
                binding,
                self._backend.begin_bone_value_patch,
                lambda: self._bones.apply_bone_value_patch(model_root, previous, bone, self._cmds),
                self._metadata.commit_bone_value_patch,
            )
        if previous.name == bone.name:
            return self._update_bone_structure(model_root, bone)
        current = self._read_current(model_root, "update_bone")
        target = self._pure("update_bone", lambda: replace_bone_semantic_spec(current, bone))

        def write() -> MmdModelSpec:
            self._update_live_rig(model_root, bone)
            return target

        return self._bone(self._execute(model_root, "update_bone", target, write), bone.index)

    @staticmethod
    def _update_live_rig(model_root: str, bone: MmdBoneSpec) -> MmdBoneSpec:
        from mmd_tools.converters.bone_live_rig import update_live_rig

        update_live_rig(model_root, bone)
        return bone

    def bone_matches_live_rig(self, model_root: str, bone: MmdBoneSpec) -> bool:
        """Return whether the IK and grants in the scene follow this bone's settings.

        ``update_bone`` carries over values such as the grant ratio, the IK loop count and the angle limits.
        After a change of the grant parent, the IK target or the IK links it returns ``False``: the rig follows
        them once the model is exported and imported again.
        """
        from mmd_tools.converters.bone_live_rig import live_rig_matches

        return live_rig_matches(model_root, bone)

    # Morph operations ----------------------------------------------------
    def create_morph(self, model_root: str, morph: MmdMorphSpec) -> MmdMorphSpec:
        """Add a morph that has no offsets yet and return it with its ``index`` and ``maya_node``.

        ``index`` of ``morph`` is not used. ``offsets`` and ``maya_node`` must be empty.
        """
        if not isinstance(morph, MmdMorphSpec):
            raise ModelEditorError("create_morph requires an MmdMorphSpec")
        if morph.maya_node is not None or morph.offsets:
            raise ModelEditorError(
                "create_morph accepts only an unbound empty-offset morph"
            )
        begin = getattr(self._backend, "begin_morph_create", None)
        commit = getattr(self._metadata, "commit_morph_create", None)
        if not callable(begin) or not callable(commit):
            raise ModelEditorError(
                "create_morph requires narrow morph transaction APIs; no Maya writes were performed"
            )
        structural_change = getattr(self._morphs, "apply_morph_create", None)
        direct_change = False
        if not callable(structural_change):
            from mmd_tools.adapters.maya_morph_authoring import apply_morph_create

            structural_change = apply_morph_create
            direct_change = True

        new_index_holder: dict[str, Any] = {}

        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            # The index is assigned by the backend's begin hook.  Capture it
            # without validating here so an invalid result is treated as a
            # post-begin mutation failure and is rolled back exactly once.
            new_index_holder["value"] = begin(model_root, morph)

        def mutate(_targets: tuple[Any, ...]) -> MmdMorphSpec:
            new_index = new_index_holder.get("value")
            if isinstance(new_index, bool) or not isinstance(new_index, int) or new_index < 0:
                raise TypeError("morph creation transaction returned an invalid index")
            candidate = replace(morph, index=new_index)
            if direct_change:
                result = structural_change(
                    model_root,
                    candidate,
                    self._cmds,
                )
            else:
                result = structural_change(model_root, candidate, self._cmds)
            if (
                not isinstance(result, MmdMorphSpec)
                or result.index != new_index
                or result.maya_node is None
                or result.offsets
            ):
                raise TypeError("morph creation binding operation returned an invalid morph")
            return result

        return self._run_transaction(
            model_root,
            "create_morph",
            (model_root,),
            begin_transaction,
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def update_morph(self, model_root: str, morph: MmdMorphSpec) -> MmdMorphSpec:
        """Update one morph and return it as stored."""
        if not isinstance(morph, MmdMorphSpec):
            raise ModelEditorError("update_morph requires an MmdMorphSpec")
        binding = morph.maya_node
        previous = self.read_morph_value(model_root, morph.index, binding)
        route = classify_morph_change(previous, morph)
        if route == "noop":
            return previous
        if route == "value":
            write = getattr(self._morphs, "apply_morph_value_patch", None)
            if not callable(write):
                # Production injects a closure for structural morph writes only.
                from mmd_tools.adapters import maya_morph_authoring

                write = maya_morph_authoring.apply_morph_value_patch
            return self._execute_morph_value_patch(
                model_root,
                "update_morph",
                previous,
                morph,
                binding,
                self._backend.begin_morph_value_patch,
                lambda: write(model_root, previous, morph, self._cmds),
                self._metadata.commit_morph_value_patch,
            )
        current = self._read_current(model_root, "update_morph")
        target = self._pure("update_morph", lambda: replace_morph_spec(current, morph))
        result = self._execute_morph_change(model_root, "update_morph", current, target)
        return next(item for item in result.morphs if item.index == morph.index)

    def replace_morph_offsets(
        self,
        model_root: str,
        index: int,
        offsets: Sequence[Mapping[str, Any]],
    ) -> MmdModelSpec:
        """Replace the offsets of a morph.

        Every offset is a dictionary. Its keys depend on the type of the morph:

        - vertex: ``vertex_index``, ``position_offset`` (x, y, z)
        - bone: ``bone_index``, ``translation`` (x, y, z), ``rotation`` (quaternion x, y, z, w)
        - group: ``morph_index``, ``morph_rate``
        - flip: ``morph_index``, ``flip_rate``
        - uv, additional_uv1 to additional_uv4: ``vertex_index``, ``uv_offset`` (four numbers)
        - material: the keys that ``read_spec`` returns, all of them

        Lengths are in scene units on the axes of PMX, whose Z is the opposite of Maya.
        """
        current = self._read_current(model_root, "replace_morph_offsets")
        target = self._pure(
            "replace_morph_offsets",
            lambda: replace_morph_offsets_spec(current, index, offsets),
        )
        narrow = self._try_replace_morph_value(
            model_root,
            "replace_morph_offsets",
            current,
            target,
        )
        if narrow is not None:
            return narrow
        return self._execute_morph_change(model_root, "replace_morph_offsets", current, target)

    def read_vertex_indices(self, mesh: str) -> Tuple[int, ...]:
        """Return the ``vertex_index`` that morph offsets use for each vertex of a mesh, in Maya vertex order.

        The numbers of meshes made in Maya change when a mesh is added before them, removed or edited, and when the
        model gets its second mesh. Renaming keeps them.

        Raises:
            ModelEditorError: ``mesh`` is not one mesh.
        """
        from mmd_tools.adapters.maya_morph_authoring import MayaMorphAuthoringError, mesh_vertex_indices

        try:
            return mesh_vertex_indices(mesh, self._cmds)
        except MayaMorphAuthoringError as exc:
            raise ModelEditorError(str(exc)) from exc

    def delete_morph(self, model_root: str, index: int) -> MmdModelSpec:
        """Delete a morph and renumber the ones after it."""
        current = self._read_current(model_root, "delete_morph")
        target = self._pure("delete_morph", lambda: delete_morph_spec(current, index))
        return self._execute_morph_change(model_root, "delete_morph", current, target)

    def move_morph(self, model_root: str, index: int, new_position: int) -> MorphReindexResult:
        """Swap adjacent morph bindings through the dedicated narrow route.

        This UI operation intentionally does not read or write the complete
        model specification.  Arbitrary permutations remain available via
        :meth:`reindex_morphs`, which is the explicit full transaction.
        """
        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or index < 0
            or isinstance(new_position, bool)
            or not isinstance(new_position, int)
            or new_position < 0
            or abs(index - new_position) != 1
        ):
            raise ModelEditorError(
                "move_morph requires two adjacent non-negative indices; no Maya writes were performed"
            )
        begin = getattr(self._backend, "begin_morph_reindex", None)
        commit = getattr(self._metadata, "commit_morph_reindex", None)
        if not callable(begin) or not callable(commit):
            raise ModelEditorError(
                "move_morph requires narrow morph reindex transaction APIs; no Maya writes were performed"
            )
        structural_change = getattr(self._morphs, "apply_morph_reindex", None)
        if not callable(structural_change):
            from mmd_tools.adapters.maya_morph_authoring import apply_morph_reindex

            structural_change = apply_morph_reindex

        def bind() -> MorphReindexResult:
            result = structural_change(model_root, index, new_position, self._cmds)
            if not isinstance(result, MorphReindexResult):
                raise TypeError("morph reindex binding operation returned an invalid result")
            return result

        return self._execute_morph_reindex(
            model_root,
            "move_morph",
            index,
            new_position,
            begin,
            bind,
            commit,
        )

    def reindex_morphs(
        self,
        model_root: str,
        ordered_indices: Sequence[int],
    ) -> MmdModelSpec:
        """Reorder the morphs. ``ordered_indices`` lists every current index in the new order."""
        current = self._read_current(model_root, "reindex_morphs")
        target = self._pure(
            "reindex_morphs",
            lambda: reindex_morphs_spec(current, ordered_indices),
        )
        return self._execute_morph_change(model_root, "reindex_morphs", current, target)

    def _execute_morph_change(
        self,
        model_root: str,
        operation: str,
        current: MmdModelSpec,
        target: MmdModelSpec,
    ) -> MmdModelSpec:
        if not callable(self._morphs):
            raise ModelEditorError(
                f"{operation} requires a Maya morph structural writer; no Maya writes were performed"
            )
        return self._execute(
            model_root,
            operation,
            target,
            lambda: self._morphs(model_root, current, target),
        )

    def _try_replace_morph_value(
        self,
        model_root: str,
        operation: str,
        current: MmdModelSpec,
        target: MmdModelSpec,
    ) -> MmdModelSpec | None:
        """Use the selected-morph transaction only for patch-safe changes.

        Offset identity, morph type, and controller topology changes remain on
        the established full transaction.  A missing narrow capability also
        keeps compatibility with test doubles and older injected adapters.
        """
        changed = [
            (old, new)
            for old, new in zip(current.morphs, target.morphs)
            if old is not new
            and old.index == new.index
            and old.to_mapping() != new.to_mapping()
        ]
        if len(changed) != 1:
            return None
        previous, replacement = changed[0]
        if classify_morph_change(previous, replacement) != "value":
            return None
        begin = getattr(self._backend, "begin_morph_value_patch", None)
        commit = getattr(self._metadata, "commit_morph_value_patch", None)
        if (
            not isinstance(previous.maya_node, str)
            or not callable(begin)
            or not callable(commit)
        ):
            return None

        patch = getattr(self._morphs, "apply_morph_value_patch", None)

        def bind() -> MmdMorphSpec:
            if callable(patch):
                result = patch(model_root, previous, replacement, self._cmds)
            else:
                from mmd_tools.adapters import maya_morph_authoring

                result = maya_morph_authoring.apply_morph_value_patch(
                    model_root,
                    previous,
                    replacement,
                    self._cmds,
                )
            if not isinstance(result, MmdMorphSpec):
                raise TypeError("morph value patch binding operation returned an invalid morph")
            return result

        bound = self._execute_morph_value_patch(
            model_root,
            operation,
            previous,
            replacement,
            previous.maya_node,
            begin,
            bind,
            commit,
        )
        return replace(
            current,
            morphs=tuple(
                bound if item.index == bound.index else item for item in current.morphs
            ),
        )

    def reindex_bones(
        self,
        model_root: str,
        ordered_indices: Sequence[int],
    ) -> MmdModelSpec:
        """Reorder the bones. ``ordered_indices`` lists every current index in the new order."""
        current = self._read_current(model_root, "reindex_bones")
        target = self._pure(
            "reindex_bones",
            lambda: reindex_bones(current, ordered_indices),
        )

        def bind() -> MmdModelSpec:
            self._bones.apply_bone_reindex(model_root, current, target, self._cmds)
            return target

        return self._execute(model_root, "reindex_bones", target, bind)

    def unregister_bone(self, model_root: str, index: int) -> MmdModelSpec:
        """Remove a bone from the MMD bones and keep its joint. Later bones move up one index.

        Raises:
            ModelEditorError: Another bone or a bone morph uses the bone.
        """
        current = self._read_current(model_root, "unregister_bone")
        removed = self._bone(current, index)
        if removed.maya_node is None:
            raise ModelEditorError(f"bone {index} has no Maya binding identity")
        target = self._pure("unregister_bone", lambda: unregister_bone(current, index))
        intermediate = replace(
            current,
            bones=tuple(item for item in current.bones if item.index != index),
        )

        def bind() -> MmdModelSpec:
            self._bones.unregister_existing_joint(model_root, removed.maya_node, self._cmds)
            if intermediate.bones:
                self._bones.apply_bone_reindex(model_root, intermediate, target, self._cmds)
            return target

        return self._execute(model_root, "unregister_bone", target, bind)

    def plan_bone_reset(
        self,
        model_root: str,
        requested_order: Sequence[str] | None = None,
    ) -> BoneResetPlan:
        """Compare the bones of a model with the joints in the scene, without changing anything.

        Args:
            model_root: Full path of the model root.
            requested_order: Joints in the new bone order, or None to add new bones at the end.
        """
        current = self._read_current(model_root, "plan_bone_reset")
        planner = getattr(self._bones, "plan_bone_reset", None)
        if callable(planner):
            plan = planner(
                model_root,
                current,
                self._cmds,
                requested_order=requested_order,
            )
        else:
            raise ModelEditorError(
                "bone reset requires a Maya preflight planner; no Maya writes were performed"
            )
        if not isinstance(plan, BoneResetPlan):
            raise ModelEditorError("bone preflight returned an invalid plan")
        return plan

    def reset_bones(
        self,
        model_root: str,
        plan: BoneResetPlan | None = None,
        requested_order: Sequence[str] | None = None,
    ) -> MmdModelSpec:
        """Make the bones of a model match the joints in the scene.

        New joints become bones, bones without a joint are removed and rest positions are read again.
        This is the bone sync of the MMD Editor.

        When the plan changes no material or morph, those are not read again,
        and the returned model holds them as they were planned.

        Args:
            model_root: Full path of the model root.
            plan: Result of :meth:`plan_bone_reset`, or None to make one now.
            requested_order: Joints in the new bone order. Ignored when ``plan`` is given.

        Raises:
            ModelEditorError: The plan has blockers, or the bones changed after it was made.
        """
        if plan is None:
            plan = self.plan_bone_reset(model_root, requested_order=requested_order)
        if not isinstance(plan, BoneResetPlan) or not plan.is_valid or plan.target_spec is None:
            blockers = () if not isinstance(plan, BoneResetPlan) else plan.blockers
            raise ModelEditorError(
                f"bone reset preflight blocked: {'; '.join(blockers) or 'invalid plan'}"
            )
        # Reading every morph offset again takes most of the time, and only a
        # changed bone order rewrites them.
        planned, target = plan.current_spec, plan.target_spec
        bones_only = (planned.materials, planned.morphs) == (target.materials, target.morphs)
        if bones_only:
            current = self._read_current(model_root, "reset_bones", bones_only=True)
            stale = current != replace(planned, materials=(), morphs=())
        else:
            current = self._read_current(model_root, "reset_bones")
            stale = current.fingerprint() != plan.expected_fingerprint
        if stale:
            raise ModelEditorError(
                "bone reset plan is stale; scene/spec changed after preflight"
            )
        apply_structure = getattr(self._bones, "apply_bone_reset_structure", None)
        if not callable(apply_structure):
            raise ModelEditorError(
                "bone reset requires an atomic Maya structural writer; no Maya writes were performed"
            )

        def bind() -> MmdModelSpec:
            result = apply_structure(model_root, plan, self._cmds)
            if not isinstance(result, MmdModelSpec):
                raise TypeError("bone reset structural operation returned an invalid spec")
            return result

        return self._execute(model_root, "reset_bones", target, bind, bones_only=bones_only)


    # Transaction core ----------------------------------------------------
    def _run_transaction(
        self,
        model_root: str,
        operation: str,
        target_identities: Sequence[Any],
        begin: Callable[[tuple[Any, ...]], Any],
        mutate: Callable[[tuple[Any, ...]], Any],
        verify_and_commit: Callable[[Any, tuple[Any, ...]], Any],
        validate_result: Callable[[Any, tuple[Any, ...]], Any] | None = None,
    ) -> Any:
        """Adapt callback-owned backend transactions to the common runner."""

        return TransactionRunner(
            operation,
            target_identities,
            begin=begin,
            mutate=mutate,
            validate_result=validate_result,
            verify_and_commit=verify_and_commit,
            rollback=lambda _targets: self._backend.rollback_write(model_root),
            error_factory=lambda failure: self._transaction_error(model_root, failure),
        ).run()

    @staticmethod
    def _transaction_error(model_root: str, failure: TransactionFailure) -> ModelEditorError:
        message = f"{failure.operation} failed for root {model_root!r}: {failure.original_error}"
        if failure.rollback_error is not None:
            message += f"; rollback failed: {failure.rollback_error}"
        return ModelEditorError(message)

    def _narrow_next_material_index(self, model_root: str, operation: str) -> int:
        """Read only registry material indices for a trailing allocation."""
        reader = getattr(self._metadata, "next_material_index", None)
        if not callable(reader):
            raise ModelEditorError(
                f"{operation} requires a narrow material index reader; no Maya writes were performed"
            )
        try:
            index = reader(model_root)
        except Exception as exc:
            raise ModelEditorError(
                f"{operation} material index read failed for root {model_root!r}: {exc}"
            ) from exc
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ModelEditorError("narrow material index reader returned an invalid index")
        return index

    def _execute_material_create(
        self,
        model_root: str,
        operation: str,
        material: MmdMaterialSpec,
        *,
        source_shader: str | None = None,
    ) -> MmdMaterialSpec:
        """Run create/duplicate without full spec reads or metadata hooks."""
        if not isinstance(material, MmdMaterialSpec):
            raise ModelEditorError("material create requires an MmdMaterialSpec")
        begin = getattr(self._backend, "begin_material_create", None)
        commit = getattr(self._metadata, "commit_material_create", None)
        if not callable(begin) or not callable(commit):
            raise ModelEditorError(
                f"{operation} requires narrow material transaction APIs; no Maya writes were performed"
            )
        structural = getattr(self._materials, "create_material", None)
        if not callable(structural):
            raise ModelEditorError(
                f"{operation} requires a material binding creation API; no Maya writes were performed"
            )
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, material.index)

        def mutate(_targets: tuple[Any, ...]) -> MmdMaterialSpec:
            kwargs: dict[str, Any] = {"narrow": True}
            if source_shader is not None:
                kwargs["source_shader"] = source_shader
            result = structural(model_root, material, **kwargs)
            if isinstance(result, tuple):
                bound = result[0]
            else:
                bound = result
            if not isinstance(bound, MmdMaterialSpec):
                raise TypeError("material creation binding operation returned an invalid material")
            return bound

        return self._run_transaction(
            model_root,
            operation,
            (model_root, material.index),
            begin_transaction,
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def _execute_bone_register(
        self,
        model_root: str,
        operation: str,
        bone: MmdBoneSpec,
        begin: Callable[[str, MmdBoneSpec], Any],
        structural_write: Callable[[], MmdBoneSpec],
        commit: Callable[[str, MmdBoneSpec], Any],
    ) -> MmdBoneSpec:
        """Run selected-joint registration without full metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, bone)

        def mutate(_targets: tuple[Any, ...]) -> MmdBoneSpec:
            bound = structural_write()
            if not isinstance(bound, MmdBoneSpec):
                raise TypeError("selected-joint registration returned an invalid bone")
            return bound

        return self._run_transaction(
            model_root,
            operation,
            (model_root, bone.maya_node),
            begin_transaction,
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def _execute(
        self,
        model_root: str,
        operation: str,
        target: MmdModelSpec,
        structural_write: Callable[[], MmdModelSpec],
        *,
        bones_only: bool = False,
    ) -> MmdModelSpec:
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            if bones_only:
                self._backend.begin_write(model_root, bones_only=True)
            else:
                self._backend.begin_write(model_root)

        def mutate(_targets: tuple[Any, ...]) -> MmdModelSpec:
            bound_target = structural_write()
            if not isinstance(bound_target, MmdModelSpec):
                raise TypeError("structural binding operation returned an invalid spec")
            return bound_target

        def verify_and_commit(bound_target: MmdModelSpec, _targets: tuple[Any, ...]) -> None:
            written = replace(bound_target, materials=(), morphs=()) if bones_only else bound_target
            self._backend.rebase_write_bindings(model_root, written)
            payload = written.to_mapping()
            self._backend.apply_model_metadata(model_root, payload["model"])
            self._backend.apply_bone_metadata(model_root, payload["bones"])
            if not bones_only:
                self._backend.apply_material_metadata(model_root, payload["materials"])
                self._backend.apply_morph_metadata(model_root, payload["morphs"])
            self._backend.commit_write(model_root)

        return self._run_transaction(
            model_root,
            operation,
            (model_root,),
            begin_transaction,
            mutate,
            verify_and_commit,
        )

    def _execute_material_reindex_fast(
        self,
        model_root: str,
        operation: str,
        index: int,
        new_position: int,
        begin: Callable[[str, int, int], Any],
        structural_write: Callable[[str, int, int], MaterialReindexResult],
        commit: Callable[[str, MaterialReindexResult], Any],
    ) -> MaterialReindexResult:
        """Run adjacent material swap without full-spec metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, index, new_position)

        def mutate(_targets: tuple[Any, ...]) -> MaterialReindexResult:
            result = structural_write(model_root, index, new_position)
            if not isinstance(result, MaterialReindexResult):
                raise TypeError("material reindex binding operation returned an invalid result")
            return result

        return self._run_transaction(
            model_root,
            operation,
            (model_root, index, new_position),
            begin_transaction,
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def _execute_morph_reindex(
        self,
        model_root: str,
        operation: str,
        index: int,
        new_position: int,
        begin: Callable[[str, int, int], Any],
        structural_write: Callable[[], MorphReindexResult],
        commit: Callable[[str, MorphReindexResult], Any],
    ) -> MorphReindexResult:
        """Run adjacent morph swap without generic metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, index, new_position)

        def mutate(_targets: tuple[Any, ...]) -> MorphReindexResult:
            result = structural_write()
            if not isinstance(result, MorphReindexResult):
                raise TypeError("morph reindex binding operation returned an invalid result")
            return result

        return self._run_transaction(
            model_root,
            operation,
            (model_root, index, new_position),
            begin_transaction,
            mutate,
            lambda result, _targets: commit(model_root, result),
        )

    def _execute_material_patch(
        self,
        model_root: str,
        operation: str,
        old_material: MmdMaterialSpec,
        new_material: MmdMaterialSpec,
        binding: str,
        begin: Callable[[str, str, MmdMaterialSpec, MmdMaterialSpec], Any],
        structural_write: Callable[[], MmdMaterialSpec],
        commit: Callable[[str, str, MmdMaterialSpec], Any],
    ) -> MmdMaterialSpec:
        """Run a selected-shader patch with no full metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, binding, old_material, new_material)

        def mutate(_targets: tuple[Any, ...]) -> MmdMaterialSpec:
            bound_target = structural_write()
            if not isinstance(bound_target, MmdMaterialSpec):
                raise TypeError("material value patch binding operation returned an invalid material")
            return bound_target

        # Commit the caller's intended semantic value, not the structural
        # mutation result, which may contain Maya-normalized values.
        return self._run_transaction(
            model_root,
            operation,
            (model_root, binding),
            begin_transaction,
            mutate,
            lambda _result, _targets: commit(model_root, binding, new_material),
        )

    def _execute_bone_value_patch(
        self,
        model_root: str,
        operation: str,
        old_bone: MmdBoneSpec,
        new_bone: MmdBoneSpec,
        binding: str,
        begin: Callable[[str, str, MmdBoneSpec, MmdBoneSpec], Any],
        structural_write: Callable[[], MmdBoneSpec],
        commit: Callable[[str, str, MmdBoneSpec], Any],
    ) -> MmdBoneSpec:
        """Run a selected-bone value patch without full metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, binding, old_bone, new_bone)

        def mutate(_targets: tuple[Any, ...]) -> MmdBoneSpec:
            bound_target = structural_write()
            if not isinstance(bound_target, MmdBoneSpec):
                raise TypeError("bone value patch binding operation returned an invalid bone")
            return bound_target

        return self._run_transaction(
            model_root,
            operation,
            (model_root, binding),
            begin_transaction,
            mutate,
            lambda _result, _targets: commit(model_root, binding, new_bone),
        )

    def _execute_morph_value_patch(
        self,
        model_root: str,
        operation: str,
        old_morph: MmdMorphSpec,
        new_morph: MmdMorphSpec,
        binding: str,
        begin: Callable[[str, str, MmdMorphSpec, MmdMorphSpec], Any],
        structural_write: Callable[[], MmdMorphSpec],
        commit: Callable[[str, str, MmdMorphSpec], Any],
    ) -> MmdMorphSpec:
        """Run a selected-morph patch without full metadata hooks."""
        def begin_transaction(_targets: tuple[Any, ...]) -> None:
            begin(model_root, binding, old_morph, new_morph)

        def mutate(_targets: tuple[Any, ...]) -> MmdMorphSpec:
            bound_target = structural_write()
            if not isinstance(bound_target, MmdMorphSpec):
                raise TypeError("morph value patch binding operation returned an invalid morph")
            return bound_target

        return self._run_transaction(
            model_root,
            operation,
            (model_root, binding),
            begin_transaction,
            mutate,
            lambda _result, _targets: commit(model_root, binding, new_morph),
        )

    @staticmethod
    def _log_projection_rehydration(
        kind: str,
        observed: Any,
        canonical: Any,
    ) -> None:
        """Log one compact identity diagnostic for a reload-generation read."""

        observed_type = type(observed)
        key = (kind, id(observed_type))
        if key in _REHYDRATED_PROJECTION_TYPE_IDS:
            return
        _REHYDRATED_PROJECTION_TYPE_IDS.add(key)
        nested = (
            observed.items[0]
            if kind == "list" and getattr(observed, "items", ())
            else getattr(observed, "material", None)
        )
        nested_type = type(nested) if nested is not None else None
        logger.warning(
            "Rehydrated material %s projection after module reload: "
            "actual=%s.%s actual_class_id=%s current_class_id=%s "
            "root=%s nested=%s nested_class_id=%s",
            kind,
            observed_type.__module__,
            observed_type.__qualname__,
            id(observed_type),
            id(type(canonical)),
            canonical.root_identity,
            (
                "{}.{}".format(nested_type.__module__, nested_type.__qualname__)
                if nested_type is not None
                else "none"
            ),
            id(nested_type) if nested_type is not None else None,
        )

    @staticmethod
    def _log_morph_snapshot_rehydration(
        observed: Any,
        canonical: MorphAuthoringReadSnapshot,
    ) -> None:
        """Log one compact identity diagnostic for a Morph reload read."""

        observed_type = type(observed)
        key = ("morph", id(observed_type))
        if key in _REHYDRATED_PROJECTION_TYPE_IDS:
            return
        _REHYDRATED_PROJECTION_TYPE_IDS.add(key)
        projection_type = type(getattr(observed, "projection", None))
        topology_type = type(getattr(observed, "topology_inspection", None))
        logger.warning(
            "Rehydrated morph authoring snapshot after module reload: "
            "actual=%s.%s actual_class_id=%s current_class_id=%s "
            "root=%s projection=%s projection_class_id=%s "
            "topology=%s topology_class_id=%s",
            observed_type.__module__,
            observed_type.__qualname__,
            id(observed_type),
            id(type(canonical)),
            canonical.projection.root_identity,
            (
                "{}.{}".format(projection_type.__module__, projection_type.__qualname__)
                if projection_type is not None
                else "none"
            ),
            id(projection_type) if projection_type is not None else None,
            (
                "{}.{}".format(topology_type.__module__, topology_type.__qualname__)
                if topology_type is not None
                else "none"
            ),
            id(topology_type) if topology_type is not None else None,
        )

    def _read_current(self, model_root: str, operation: str, **options: bool) -> MmdModelSpec:
        if not isinstance(model_root, str) or not model_root.strip():
            raise ModelEditorError("model_root must be a non-empty string")
        try:
            current = self._metadata.read_spec(model_root, **options)
        except Exception as exc:
            raise ModelEditorError(
                f"{operation} read failed for root {model_root!r}: {exc}"
            ) from exc
        if type(current) is MmdModelSpec:
            return current
        observed_type = type(current)
        expected_fields = tuple(MmdModelSpec.__dataclass_fields__)
        observed_fields = tuple(getattr(observed_type, "__dataclass_fields__", ()))
        is_reload_generation = (
            observed_type.__module__ == MmdModelSpec.__module__
            and observed_type.__qualname__ == MmdModelSpec.__qualname__
            and is_dataclass(current)
            and observed_fields == expected_fields
        )
        if not is_reload_generation:
            raise ModelEditorError(
                "metadata adapter returned an invalid spec "
                f"({observed_type.__module__}.{observed_type.__qualname__})"
            )
        try:
            canonical = MmdModelSpec.from_mapping(current.to_mapping())
        except Exception as exc:
            raise ModelEditorError(
                f"{operation} reload-spec normalization failed for root {model_root!r}: {exc}"
            ) from exc
        observed_type_id = id(observed_type)
        if observed_type_id not in _REHYDRATED_SPEC_TYPE_IDS:
            _REHYDRATED_SPEC_TYPE_IDS.add(observed_type_id)
            logger.warning(
                "Rehydrated authoring spec after module reload: actual=%s.%s "
                "actual_class_id=%s current_class_id=%s schema=%s fingerprint=%s",
                observed_type.__module__,
                observed_type.__qualname__,
                observed_type_id,
                id(MmdModelSpec),
                canonical.schema_version,
                canonical.fingerprint(),
            )
        return canonical

    @staticmethod
    def _pure(operation: str, mutation: Callable[[], MmdModelSpec]) -> MmdModelSpec:
        try:
            target = mutation()
        except Exception as exc:
            raise ModelEditorError(f"{operation} preflight failed: {exc}") from exc
        if not isinstance(target, MmdModelSpec):
            raise ModelEditorError(f"{operation} returned an invalid target spec")
        return target

    @staticmethod
    def _bone(spec: MmdModelSpec, index: int) -> MmdBoneSpec:
        if isinstance(index, bool) or not isinstance(index, int):
            raise ModelEditorError("bone index must be an integer")
        bone = next((item for item in spec.bones if item.index == index), None)
        if bone is None:
            raise ModelEditorError(f"unknown bone index {index}")
        return bone

    def _canonical_existing_node(self, node: str) -> str:
        if not self._cmds.object_exists(node):
            raise ModelEditorError(f"binding node does not exist: {node!r}")
        paths = self._cmds.ls(node, long=True) or []
        if len(paths) != 1 or not isinstance(paths[0], str) or not paths[0]:
            raise ModelEditorError(
                f"binding node is not one unique canonical identity: {node!r}"
            )
        return paths[0]

    @staticmethod
    def _require_methods(value: Any, methods: Sequence[str], label: str) -> None:
        missing = [method for method in methods if not callable(getattr(value, method, None))]
        if missing:
            raise TypeError(f"{label} is missing required methods: {missing!r}")


__all__ = ["ModelEditorError", "ModelEditor"]

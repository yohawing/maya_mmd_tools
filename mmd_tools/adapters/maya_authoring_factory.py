"""Compose the production Maya model-authoring transaction boundary.

The UI imports this module only while Maya is running.  Keeping construction in
one place guarantees that Material, Bone, and Morph presenters share the same
cmds adapter, metadata backend, undo owner, and runtime morph rebuilders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mmd_tools.actions.create_model_action import CreateModelAction
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_material_authoring import MayaMaterialAuthoring
from mmd_tools.adapters.maya_material_morph_work import MayaMaterialMorphWork
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.adapters.maya_scene_metadata_backend import MayaSceneMetadataBackend
from mmd_tools.adapters.scene_metadata_adapter import SceneMetadataAdapter
from mmd_tools.core import model_registry
from mmd_tools.model_editor import ModelEditor, build_editor_parts


@dataclass(frozen=True)
class MayaAuthoringComposition:
    """Objects that the MMD Editor window shares to edit models."""

    cmds_adapter: MayaCmdsAdapter
    metadata_backend: MayaSceneMetadataBackend
    metadata_adapter: SceneMetadataAdapter
    material_authoring: MayaMaterialAuthoring
    coordinator: ModelEditor
    model_initializer: MayaModelTemplateInitializer
    create_model_action: CreateModelAction
    material_morph_work: MayaMaterialMorphWork


def build_maya_authoring_composition(
    cmds_module: Any | None = None,
    *,
    registry_api: Any = model_registry,
) -> MayaAuthoringComposition:
    """Create the objects that the MMD Editor window shares to edit models."""
    parts = build_editor_parts(cmds_module, registry_api=registry_api)
    cmds_adapter = parts["cmds_adapter"]
    metadata_backend = parts["metadata_backend"]
    material_authoring = parts["material_authoring"]
    coordinator = ModelEditor(**parts)
    model_initializer = MayaModelTemplateInitializer(
        cmds_adapter,
        metadata_backend_factory=lambda _adapter: metadata_backend,
        material_authoring_factory=lambda _adapter: material_authoring,
    )
    material_morph_work = MayaMaterialMorphWork(
        cmds_adapter,
        coordinator,
        registry_api=registry_api,
    )

    return MayaAuthoringComposition(
        cmds_adapter=cmds_adapter,
        metadata_backend=metadata_backend,
        metadata_adapter=parts["metadata_adapter"],
        material_authoring=material_authoring,
        coordinator=coordinator,
        model_initializer=model_initializer,
        create_model_action=CreateModelAction(model_initializer),
        material_morph_work=material_morph_work,
    )


__all__ = ["MayaAuthoringComposition", "build_maya_authoring_composition"]

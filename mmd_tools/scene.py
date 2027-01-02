"""Mayaシーン内のMMDモデル状態を取得するサービス。

ApplicationStateやPresenterがMayaコマンドへ直接依存しすぎないように、
モデル列挙・選択解決・概要情報収集を集約します。
"""

from typing import Dict, List, Optional

from .adapters import MayaCmdsAdapter
from .adapters.maya_metadata_read_support import MayaMetadataReadSupport
from .adapters.maya_morph_metadata_repository import MayaMorphMetadataRepository
from .core.constants import (
    ATTR_MMD_IMPORT_SCALE,
    ATTR_MMD_MODEL_NAME,
    ATTR_MMD_MODEL_NAME_EN,
    ATTR_MMD_MODEL_REGISTRY,
    DEFAULT_IMPORT_SCALE,
    SCENE_ROOT_SUFFIX,
)
from .core.logger import get_logger
from .core.maya_identity import canonical_node_identity
from .core.name_display import preferred_pmx_display_name

logger = get_logger(__name__)


class SceneModels:
    """Read MMD models from the scene. Never changes nodes, selection, time or connections."""

    def __init__(self, cmds_module=None, cmds_adapter=None):
        if cmds_adapter is not None:
            self._cmds_adapter = cmds_adapter
        else:
            self._cmds_adapter = MayaCmdsAdapter(cmds_module=cmds_module)

    def object_exists(self, node):
        """ノードが存在するかを返す。"""
        if not node:
            return False
        return bool(self._cmds_adapter.object_exists(node))

    def canonical_node(self, node):
        """Resolve a model-root alias to one unique long Maya identity."""
        return canonical_node_identity(self._cmds_adapter, node)

    def attribute_exists(self, node, attr):
        """ノードに属性が存在するかを返す。"""
        if not node or not attr:
            return False
        return bool(self._cmds_adapter.attribute_exists(attr, node=node))

    def list_model_roots(self) -> List[str]:
        """Return the full paths of all model roots, sorted by name."""
        candidates = []
        for attribute in (
            ATTR_MMD_MODEL_NAME,
            ATTR_MMD_MODEL_NAME_EN,
        ):
            candidates.extend(
                self._cmds_adapter.ls(
                    "*.{}".format(attribute),
                    type="transform",
                    objectsOnly=True,
                    long=True,
                    recursive=True,
                )
                or []
            )

        mmd_models = set()
        for transform in set(candidates):
            identity = self.canonical_node(transform)
            if not identity:
                continue
            if self._has_model_identity(identity):
                mmd_models.add(identity)

        return sorted(mmd_models)

    def find_model(self, name: Optional[str] = None) -> str:
        """Return the full path of one model root.

        ``name`` is a Maya node (the model root or anything inside the model; a short name
        works), or the model's exact Japanese or English MMD name. Without it, the selected
        model is used, or the only model in the scene.

        Raises:
            ValueError: No model matches, or more than one does. The message lists the candidates.
        """
        roots = self.list_model_roots()
        if name is None:
            selected = self.get_selected_model_root(roots)
            if selected:
                return selected
            matches = roots
            problem = "select one model or pass its name"
        else:
            owners = {self.get_parent_mmd_root(node) for node in self._find_nodes(name)}
            matches = [
                root
                for root in roots
                if root in owners
                or name in (
                    self.get_attr_safe(root, ATTR_MMD_MODEL_NAME),
                    self.get_attr_safe(root, ATTR_MMD_MODEL_NAME_EN),
                )
            ]
            problem = f"{name!r} matches {len(matches) or 'no'} models"
        if len(matches) == 1:
            return matches[0]
        candidates = ", ".join(matches or roots)
        raise ValueError(
            f"{problem}; candidates: {candidates}" if candidates else "no MMD model root was found in the scene"
        )

    def _find_nodes(self, name):
        """Return the full paths of the nodes with this name, without wildcard matching."""
        if "*" in name or "?" in name or not self.object_exists(name):
            return []
        return self._cmds_adapter.ls(name, long=True) or []

    def get_joints(self, model_root: str) -> Dict[str, str]:
        """Return PMX bone name to joint full path, in PMX index order.

        When bones share a name, the first one is kept.

        Raises:
            ValueError: The root is missing, ambiguous or not an MMD model.
            MayaSceneMetadataError: The stored bone data is invalid or ambiguous.
        """
        joints: Dict[str, str] = {}
        for bone in self._read_bone_metadata(model_root)[1]:
            joints.setdefault(bone["name"], bone["maya_node"])
        return joints

    def get_motion_scale(self, model_root: Optional[str] = None) -> float:
        """Return the scale that motion and poses of a model use: the scale it was imported at.

        A model without a stored scale uses 1.0. Without ``model_root`` (camera and light motion)
        this is the scale all models in the scene share, 1.0 if they differ, or 0.1 if there are none.
        """
        models = [model_root] if model_root else self.list_model_roots()
        scales = {self.get_attr_safe(model, ATTR_MMD_IMPORT_SCALE) or 1.0 for model in models}
        if not scales:
            return DEFAULT_IMPORT_SCALE
        return float(scales.pop()) if len(scales) == 1 else 1.0

    def _read_bone_metadata(self, model_root):
        """Return the canonical root and its bone metadata in PMX index order."""
        from .adapters.maya_bone_metadata_repository import MayaBoneMetadataRepository
        from .adapters.maya_scene_metadata_backend import MayaSceneMetadataError

        if not isinstance(model_root, str) or not model_root.strip():
            raise ValueError("model_root must be a non-empty Maya node path")
        adapter = self._cmds_adapter
        roots = adapter.ls(model_root, long=True) or []
        if len(roots) != 1:
            raise ValueError("model_root must resolve to exactly one existing node")
        root = roots[0]
        if not self.object_exists(root) or root not in self.list_model_roots():
            raise ValueError("model_root must identify an existing MMD model root")

        support = MayaMetadataReadSupport(adapter, error_factory=MayaSceneMetadataError)
        repository = MayaBoneMetadataRepository(support, error_factory=MayaSceneMetadataError)
        return root, sorted(repository.iter_bone_metadata(root), key=lambda bone: bone["index"])

    def get_model_skeleton(self, model_root: str) -> dict:
        """Return the model's bones in PMX index order, with their joints and bind poses.

        The dictionary holds ``model_root`` and ``bones``. Each bone has ``index``,
        ``name``, ``name_english``, ``parent_index`` (-1 for none), ``joint`` (full
        path), ``pmx_rest_position`` (absolute, PMX axes, multiplied by the import
        scale) and ``bind_world_matrix`` (row-major, cm). ``parent_index`` is an ``index`` value, not a list position.

        Raises:
            ValueError: The root is missing, ambiguous or not an MMD model.
            MayaSceneMetadataError: The stored bone data is invalid or ambiguous.
            BindBasisResolutionError: The bind basis cannot be resolved.
        """
        root, metadata = self._read_bone_metadata(model_root)

        from .physics.bind_basis import resolve_imported_bind_world_matrix

        bones = []
        for bone in metadata:
            joint = bone["maya_node"]
            matrix = resolve_imported_bind_world_matrix(joint)
            bones.append({
                "index": bone["index"],
                "name": bone["name"],
                "name_english": bone["name_english"],
                "parent_index": bone["parent_index"],
                "joint": joint,
                "pmx_rest_position": list(bone["pmx_rest_position"]),
                "bind_world_matrix": [float(value) for value in matrix],
            })
        return {"model_root": root, "bones": bones}

    def get_parent_mmd_root(self, node):
        """指定ノードの親階層からMMDモデル root を探す。"""
        try:
            current = node
            while current:
                if self._has_model_identity(current):
                    return current

                parents = self._cmds_adapter.list_relatives(current, parent=True, fullPath=True) or []
                if not parents:
                    break
                current = parents[0]
        except Exception as e:
            logger.warning(f"Failed to find parent MMD root for {node}: {e}")

        return None

    def _has_model_identity(self, node):
        """Return whether a transform carries persisted MMD model identity."""
        return any(
            self._cmds_adapter.attribute_exists(attribute, node=node)
            for attribute in (
                ATTR_MMD_MODEL_NAME,
                ATTR_MMD_MODEL_NAME_EN,
            )
        )

    def get_model_display_name(self, model_root, language="ja"):
        """MMDモデルの表示名を返す。"""
        name_jp = ""
        name_en = ""
        try:
            if self._cmds_adapter.attribute_exists(ATTR_MMD_MODEL_NAME, node=model_root):
                name_jp = self._cmds_adapter.get_attr(f"{model_root}.{ATTR_MMD_MODEL_NAME}")

            if self._cmds_adapter.attribute_exists(ATTR_MMD_MODEL_NAME_EN, node=model_root):
                name_en = self._cmds_adapter.get_attr(f"{model_root}.{ATTR_MMD_MODEL_NAME_EN}")
        except Exception:
            pass

        fallback = str(model_root).rsplit("|", 1)[-1].replace(SCENE_ROOT_SUFFIX, "")
        return preferred_pmx_display_name(
            name_jp,
            name_en,
            fallback=fallback,
            language=language,
        )

    def get_selected_nodes(self, node_type=None):
        """Mayaの現在選択を返す。"""
        kwargs = {"selection": True, "long": True}
        if node_type:
            kwargs["type"] = node_type
        return self._cmds_adapter.ls(**kwargs) or []

    def get_selected_model_root(self, available_models: Optional[List[str]] = None) -> Optional[str]:
        """Return the one model the selection belongs to, or None when it is empty or spans several."""
        selected = self.get_selected_nodes()
        if not selected:
            return None

        if available_models is None:
            available_models = self.list_model_roots()

        available_identities = set()
        for model_root in available_models or []:
            identity = self.canonical_node(model_root)
            if identity:
                available_identities.add(identity)

        if not available_identities:
            return None

        selected_identities = set()
        for obj in selected:
            parent_root = self.get_parent_mmd_root(obj)
            if not parent_root:
                continue

            identity = self.canonical_node(parent_root)
            if identity and identity in available_identities:
                selected_identities.add(identity)

        # A multi-root selection is ambiguous; never guess a current model.
        if len(selected_identities) != 1:
            return None

        return selected_identities.pop()

    def get_model_info(self, model_root):
        """モデル概要情報を収集する。"""
        if not model_root or not self.object_exists(model_root):
            return None

        try:
            namespace = None
            if ":" in model_root:
                namespace = model_root.rsplit(":", 1)[0]
                if "|" in namespace:
                    namespace = namespace.split("|")[-1]

            info = {
                "root": model_root,
                "namespace": namespace,
                "display_name": self.get_model_display_name(model_root),
                "name_jp": self.get_attr_safe(model_root, ATTR_MMD_MODEL_NAME, ""),
                "name_en": self.get_attr_safe(model_root, ATTR_MMD_MODEL_NAME_EN, ""),
                "vertex_count": 0,
                "material_count": 0,
                "bone_count": 0,
                "morph_count": 0,
            }

            shapes = self._cmds_adapter.list_relatives(
                model_root,
                allDescendents=True,
                type="mesh",
                fullPath=True,
            ) or []
            shapes = [
                shape
                for shape in shapes
                if not self.get_attr_safe(shape, "intermediateObject", False)
            ]
            for shape in shapes:
                vertex_count = self._cmds_adapter.poly_evaluate(shape, vertex=True)
                if vertex_count:
                    info["vertex_count"] += vertex_count

            if shapes:
                shading_groups = self._cmds_adapter.list_connections(shapes, type="shadingEngine") or []
                materials = []
                for sg in set(shading_groups):
                    mats = self._cmds_adapter.ls(
                        self._cmds_adapter.list_connections(sg), materials=True
                    ) or []
                    materials.extend(mats)
                info["material_count"] = len(set(materials))

            joints = self._cmds_adapter.list_relatives(
                model_root,
                allDescendents=True,
                type="joint",
                fullPath=True,
            ) or []
            info["bone_count"] = len(joints)

            registry_members = None
            invalid_registry = False
            if self._cmds_adapter.attribute_exists(ATTR_MMD_MODEL_REGISTRY, node=model_root):
                support = MayaMetadataReadSupport(self._cmds_adapter, error_factory=ValueError)
                repository = MayaMorphMetadataRepository(
                    support, cmds_adapter=self._cmds_adapter, error_factory=ValueError
                )
                try:
                    registry_members = repository.registry_morph_members(model_root)
                except ValueError:
                    invalid_registry = True
                    logger.warning("Invalid model morph registry for %s", model_root, exc_info=True)
            if registry_members:
                info["morph_count"] = len(set(registry_members))
            elif shapes and not invalid_registry:
                blend_shapes = self._cmds_adapter.ls(
                    self._cmds_adapter.list_history(shapes), type="blendShape"
                ) or []
                for blend_shape in blend_shapes:
                    targets = self._cmds_adapter.blend_shape(blend_shape, query=True, target=True) or []
                    info["morph_count"] += len(targets)

            return info
        except Exception as e:
            logger.error(f"Failed to get model info for {model_root}: {e}", exc_info=True)
            return None

    def get_attr_safe(self, node, attr, default=None):
        """属性値を安全に取得する。"""
        try:
            if self._cmds_adapter.attribute_exists(attr, node=node):
                value = self._cmds_adapter.get_attr(f"{node}.{attr}")
                return value if value is not None else default
        except Exception:
            pass
        return default

    def select_nodes(self, nodes, replace=True):
        """ノードを選択する。"""
        self._cmds_adapter.select(nodes, replace=replace)

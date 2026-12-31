"""Mayaシーン内のMMDモデル状態を取得するサービス。

ApplicationStateやPresenterがMayaコマンドへ直接依存しすぎないように、
モデル列挙・選択解決・概要情報収集を集約します。
"""

from ..adapters import MayaCmdsAdapter
from ..adapters.maya_metadata_read_support import MayaMetadataReadSupport
from ..adapters.maya_morph_metadata_repository import MayaMorphMetadataRepository
from ..core.constants import (
    ATTR_MMD_MODEL_NAME,
    ATTR_MMD_MODEL_NAME_EN,
    ATTR_MMD_MODEL_REGISTRY,
    SCENE_ROOT_SUFFIX,
)
from ..core.logger import get_logger
from ..core.maya_identity import canonical_node_identity
from ..core.name_display import preferred_pmx_display_name

logger = get_logger(__name__)


class SceneModelService:
    """MayaのシーンからMMDモデルの情報を読み取ります。ノード、選択、時刻、接続は変更しません。"""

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

    def list_mmd_models(self):
        """モデルルートのフルパスを重複なく名前順に並べた文字列リスト。該当なしは空リスト。

        Returns:
            モデルルートの文字列リスト。
        """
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

    def get_model_skeleton(self, model_root: str) -> dict:
        """ルートのパスを受け、`model_root`と`bones`を持つ辞書を返す。

        `bones`は`index`順で、各辞書に次の情報が入ります。

        - `index`、`name`、`name_english`
        - `parent_index`（親なしは−1）、`joint`（フルパス）
        - `pmx_rest_position`（PMX座標の絶対位置）
        - `bind_world_matrix`（Mayaのバインド時ワールド行列、行優先16要素、移動はcm）

        骨の識別にはモデル内で一意の`index`を、Mayaでの参照には`joint`を使います。`parent_index`はリストの位置ではなく親の`index`を示します。基準姿勢は保存したバインド情報や読み込み時の情報から取得します。現在のアニメーション姿勢は使いません。名前は名前空間に依存しないPMXの日本語名と英語名です。ジョイントへの書き込みや外部リグの接続はサポート対象外です。

        Args:
            model_root: 一意に解決できるMMDモデルルートの名前またはフルパス。

        Returns:
            JSONに変換できる辞書。名前や階層を変えたら取得し直してください。

        Raises:
            ValueError: ルートが存在しない、曖昧、またはMMDモデルではありません。
            MayaSceneMetadataError: 保存した骨情報が不正または曖昧です。
            BindBasisResolutionError: バインド基底を解決できません。
        """
        from ..adapters.maya_bone_metadata_repository import MayaBoneMetadataRepository
        from ..adapters.maya_scene_metadata_backend import MayaSceneMetadataError

        if not isinstance(model_root, str) or not model_root.strip():
            raise ValueError("model_root must be a non-empty Maya node path")
        adapter = self._cmds_adapter
        roots = adapter.ls(model_root, long=True) or []
        if len(roots) != 1:
            raise ValueError("model_root must resolve to exactly one existing node")
        root = roots[0]
        if not self.object_exists(root) or root not in self.list_mmd_models():
            raise ValueError("model_root must identify an existing MMD model root")

        support = MayaMetadataReadSupport(adapter, error_factory=MayaSceneMetadataError)
        repository = MayaBoneMetadataRepository(support, error_factory=MayaSceneMetadataError)
        metadata = sorted(repository.iter_bone_metadata(root), key=lambda bone: bone["index"])

        from ..core.physics_bind_basis import resolve_imported_bind_world_matrix

        bones = []
        for bone in metadata:
            joint = bone["binding_identity"]
            matrix = resolve_imported_bind_world_matrix(joint)
            bones.append({
                "index": bone["index"],
                "name": bone["name"],
                "name_english": bone["name_english"],
                "parent_index": bone["parent_index"],
                "joint": joint,
                "pmx_rest_position": list(bone["rest_position"]),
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

    def resolve_model_from_selection(self, available_models=None):
        """選択に含まれる候補が1体ならそのパス、それ以外は`None`。候補を省略すると全モデル、空リストなら候補なし。

        Args:
            available_models: 候補のリスト。Noneならシーン内の全モデル。

        Returns:
            選択したルートまたは子ノードが属するモデルのフルパス。選択なしや複数モデルの選択ならNone。
        """
        selected = self.get_selected_nodes()
        if not selected:
            return None

        if available_models is None:
            available_models = self.list_mmd_models()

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

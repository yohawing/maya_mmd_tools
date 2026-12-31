"""Action boundary for PMX/PMD model import execution."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from ..adapters import MayaCmdsAdapter
from ..io.mmd_importer import import_mmd_file
from ..validation.option_keys import unknown_option_error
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
    "ImportModelAction",
    "ImportModelRequest",
    "ImportModelResult",
]


PUBLIC_OPTIONS = frozenset({
    "scale", "use_namespace", "custom_namespace", "setup_rig", "setup_bone_orientation",
    "import_physics", "import_morphs", "create_mmd_control_rig", "separate_meshes_by_material",
    "auto_resolve_textures", "disable_backface_culling",
})
INTERNAL_OPTIONS = frozenset({
    "profile", "_cpp_fast_load_geometry", "cpp_fast_load_mesh_only", "use_cpp_vp2_ownership",
    "use_native_pmx_parse", "require_native_pmx_parse", "use_cpp_rig_nodes", "use_cpp_fast_load",
    "import_models", "create_mmd_shaders", "add_semi_standard_bones", "translate_names",
    # Performance probes reuse the same dictionary for model and motion imports.
    "bake_mode", "import_camera_animation", "import_light_animation",
})


@dataclass
class ImportModelRequest:
    """PMXまたはPMDの読み込み要求。読み込み中に診断情報などを`options`に書き込みます。PMXのジオメトリにはC++プラグインが必要です。2体目には`use_namespace=True`を勧めます。

    Args:
        file_path: ファイル名を含むパス。
        options: 操作ごとに用意する辞書。既定値を使う場合も`{}`を渡します。
        create_new_scene: Trueならキー検査後、ファイルを読む前に新規シーンを強制作成し、未保存の変更を破棄します。
        progress_callback: 進捗を整数で受け取る関数。

    Options:
        scale (float, 保存設定（初期値1.0）): モデルの倍率
        use_namespace (bool, False): モデルごとに一意の名前空間を作る
        custom_namespace (str, None): 名前空間の候補名。省略時はモデル名から生成。PMXでは読み込み時の基底名にも使う
        setup_rig (bool, True): リグを構築する
        setup_bone_orientation (bool, True): ボーンの向きを設定する
        import_physics (bool, True): 物理演算を取り込む
        import_morphs (bool, 保存設定（True）): PMX読み込みでモーフを含める
        create_mmd_control_rig (bool, False): 読み込み後にMMD Control Rigを作る
        separate_meshes_by_material (bool, 保存設定（False）): 材質ごとにメッシュを分ける
        auto_resolve_textures (bool, 保存設定（True）): 未解決のテクスチャを自動で探索する
        disable_backface_culling (bool, 保存設定（True）): 背面のカリングを無効にする
    """

    file_path: str
    options: Dict[str, Any]
    create_new_scene: bool = False
    progress_callback: Optional[Callable[[int], None]] = None


@dataclass
class ImportModelResult:
    """読み込み結果。

    Attributes:
        root_node: `cmds.group`が返す名前。短い名前の場合もあるので、他のAPIに渡す前に`cmds.ls(result.root_node, long=True)`でフルパスにします。
        succeeded: 読み込みが完了したかどうか。
        outcome: 成功なら`success`、警告付きの成功なら`partial`、例外または処理結果が偽なら`fatal`。
        warnings: 警告のリスト。要素の形式は処理によって異なります。
        error: 発生した例外。処理結果が偽でも例外がなければNone。
    """

    root_node: Any = None
    succeeded: bool = False
    error: Optional[Exception] = None
    warnings: List[Any] = field(default_factory=list)
    # success | partial | fatal. None means callers should derive from succeeded/error/warnings.
    outcome: Optional[str] = None


class ImportModelAction:
    """PMX・PMDモデルをシーンに読み込みます。"""

    def __init__(
        self,
        importer: Optional[Callable[..., Any]] = None,
        new_scene: Optional[Callable[[], None]] = None,
        maya_adapter: Optional[MayaCmdsAdapter] = None,
    ):
        self._importer = importer
        self._maya_adapter = maya_adapter
        self._new_scene = new_scene or self._create_new_scene

    def execute(self, request: ImportModelRequest) -> ImportModelResult:
        """モデルを作成し、`ImportModelResult`を返す。`root_node`はモデルルート。PMXの読み込みではモデルルートを選択します。

        Args:
            request: 読み込み要求。

        Returns:
            例外を含む処理結果。失敗時は`error`を確認してください。
        """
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
            return ImportModelResult(error=exc, outcome=OUTCOME_FATAL)
        warnings = warnings_from_options(request.options)
        return ImportModelResult(
            root_node=root_node,
            succeeded=bool(root_node),
            warnings=warnings,
            outcome=classify_import_outcome(root_node, warnings),
        )

    def _create_new_scene(self) -> None:
        adapter = self._maya_adapter or MayaCmdsAdapter()
        adapter.new_scene(force=True)

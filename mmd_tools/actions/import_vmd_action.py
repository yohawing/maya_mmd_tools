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
    """VMDの読み込み要求。読み込み中に診断情報などを`options`に書き込みます。ImportModelRequestだけのオプションは無視します。両方にある`create_mmd_control_rig`は有効です。

    Args:
        file_path: ファイル名を含むパス。
        options: 操作ごとに用意する辞書。既定値を使う場合も`{}`を渡します。
        create_new_scene: Trueならキー検査後、ファイルを読む前に新規シーンを強制作成し、未保存の変更を破棄します。
        progress_callback: 進捗を整数で受け取る関数。

    Options:
        target_model (str, None): モデルルート。骨、モーフ、IK表示を含む場合は必須。カメラ・照明のみなら辞書から削除される
        pmx_bytes (bytes, None): ベイク元のPMXデータ
        pmx_path (str, None): ベイク元のPMXパス。両方省略するとモデルに保存したファイルを探す
        vmd_fps (int, 30): シーンのfps。24、30、60から選ぶ。フレーム番号は維持する
        motion_scale (float, 1.0): モーションの移動倍率
        use_animation_layers (bool, True): 通常読み込みでアニメーションレイヤーを使う
        import_camera_animation (bool, True): カメラを取り込む
        import_light_animation (bool, True): 照明を取り込む
        clear_existing_motion (bool, False): 既存モーションを消してから適用する
        create_mmd_control_rig (bool, False): MMD Control Rigに直接取り込む。ベイクと併用不可
        use_quaternion_interpolation (bool, create_mmd_control_rigと同じ): 疎な回転キーを球面線形補間する
        bake_mode (bool, False): ランタイムでモーションをベイクする
        use_native_physics_bake (bool, False): ベイク時にネイティブ物理演算を試す
        reduce_bake_keys (bool, False): ベイク時にキーを削減する
        reduce_translate_tolerance (float, 0.0005): キー削減時の移動許容誤差（0以上）
        reduce_rotate_tolerance (float, 0.0001): キー削減時の回転許容誤差（0以上）
        reduce_morph_tolerance (float, 0.001): キー削減時のモーフ許容誤差（0以上）
    """

    file_path: str
    options: Dict[str, Any]
    create_new_scene: bool = False
    progress_callback: Optional[Callable[[int], None]] = None


@dataclass
class ImportVmdResult:
    """読み込み結果。

    Attributes:
        root_node: 成功時は真偽値のTrueです。成功判定には`succeeded`を使います。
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


class ImportVmdAction:
    """VMDをシーンに適用します。"""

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
        """アニメーションや時間単位を変更し、`ImportVmdResult`を返す。`root_node`は成功時に真偽値の`True`。再生範囲が変わることがあります。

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

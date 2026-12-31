---
title: Python API
description: MayaのPythonからMMDモデルを読み込み、骨を取得し、VMDを適用・書き出しする方法とHumanIKのベイク手順です。
---

## 使う前に

[Maya 2024〜2027](/reference/compatibility)にMaya MMD Toolsを[インストール](/getting-started/installation)します。プラグインマネージャーで`mmd_tools_plugin.py`の`ロード`にチェックを入れます。シーンを操作するクラスの生成とメソッドの呼び出しは、Mayaのメインスレッドで行ってください。別スレッドからの切り替えは呼び出し側で行います。

`mayapy`ではMaya MMD Toolsを検索パスに含めます。最初に`import maya.standalone`、`maya.standalone.initialize(name="python")`の順に実行します。続いて`from maya import cmds`でコマンドを読み込みます。`cmds.loadPlugin("mmd_tools_plugin.py")`でプラグインをロードします。

公開APIはこのページの一覧に載せた入口だけです。0.xでは呼び出し方や戻り値が変わることがあります。

## モデル一覧を表示する

MayaのスクリプトエディタのPythonタブで実行します。空のシーンでは`[]`と表示されます。

```python
from mmd_tools.services.scene_model_service import SceneModelService

print(SceneModelService().list_mmd_models())
```

## 目的別の例

各例は個別に実行できます。ファイルを使う例では、先頭のパスを変更してください。

### モデルを読み込む

現在のシーンにPMXモデルを追加し、モデルルートの名前を表示します。

```python
from mmd_tools.actions.import_model_action import ImportModelAction, ImportModelRequest

pmx_path = "C:/work/model.pmx"

result = ImportModelAction().execute(ImportModelRequest(pmx_path, {}))
if not result.succeeded:
    raise RuntimeError(result.outcome, result.error, result.warnings)
print(result.root_node, result.outcome, result.warnings)
```

### 選択したモデルの骨を取得する

ここからの例では、MMDモデルのルートかその子ノードを選択します。骨の例では、PMXの骨番号と日本語名、対応するMayaジョイントのパスを表示します。

```python
from mmd_tools.services.scene_model_service import SceneModelService

scene = SceneModelService()
root = scene.resolve_model_from_selection()
if root is None:
    raise ValueError("MMDモデルを1つ選択してください")
for bone in scene.get_model_skeleton(root)["bones"]:
    print(bone["index"], bone["name"], bone["joint"])
```

### VMDを適用する

選択したモデルにキャラクター用のモーションを適用します。警告があっても読み込みが完了することがあります。

```python
from mmd_tools.actions.import_vmd_action import ImportVmdAction, ImportVmdRequest
from mmd_tools.services.scene_model_service import SceneModelService

vmd_path = "C:/work/motion.vmd"

root = SceneModelService().resolve_model_from_selection()
if root is None:
    raise ValueError("VMDを適用するMMDモデルを1つ選択してください")
result = ImportVmdAction().execute(ImportVmdRequest(vmd_path, {"target_model": root}))
if not result.succeeded:
    raise RuntimeError(result.outcome, result.error, result.warnings)
print(result.outcome, result.warnings)
```

### VMDを書き出す

選択したモデルの0〜120フレームをベイクします。保存先には既存のフォルダを指定してください。承認が必要な警告で停止した場合は、`report.issues`で内容を確認します。

```python
from mmd_tools.services.export_workflow_service import ExportWorkflowRequest, ExportWorkflowService
from mmd_tools.services.scene_model_service import SceneModelService

output_path = "C:/work/export.vmd"

root = SceneModelService().resolve_model_from_selection()
if root is None:
    raise ValueError("書き出すMMDモデルを1つ選択してください")
request = ExportWorkflowRequest(output_path, {
    "current_model_root": root,
    "export_target": "character",
    "frame_range": (0, 120),
})
result = ExportWorkflowService().execute(request)
if not result.succeeded:
    print(result.report.issues)
    raise RuntimeError(result.state, result.error)
print(result.state, output_path)
```

### HumanIKで再生範囲をベイクする

HumanIKのキャラクターとして登録できるMMDモデルを2体だけ読み込み、モーションを渡す側を選択します。もう一方のMMDリグに再生範囲のキーを書き込みます。

```python
from mmd_tools.core.humanik_frontend import HumanIkFrontendSession
from mmd_tools.services.scene_model_service import SceneModelService

scene = SceneModelService()
models = scene.list_mmd_models()
source = scene.resolve_model_from_selection(models)
if len(models) != 2 or source is None:
    raise ValueError("MMDモデルを2体読み込み、ソースだけを選択してください")
target = next(root for root in models if root != source)

session = HumanIkFrontendSession()
session.setup_and_characterize(source)
session.enter_source_mode(source)
session.setup_and_characterize(target)
session.enter_target_mode(target)
bake = session.bake_to_mmd_rig()
print(bake.start, bake.end, bake.key_count, bake.warnings)
```

## API一覧と共通の引数

表ではメソッド名の前にクラス名を記載しています。サービス、アクション、セッションは引数なしで生成し、インスタンスから呼び出します。Requestの作成とResultの参照だけならシーンに触れません。

`file_path`はファイル名を含む文字列です。`options`には操作ごとに新しい辞書を渡します。既定値を使う場合も`{}`が必要です。

各表に載せたキーだけを使ってください。未知のキーがあるとシーン操作前に失敗し、`result.error`の`ValueError`に未知のキーと公開キー一覧が入ります。キー検査では値の型や組み合わせを検査しません。

## モデルの検索と骨の取得

`mmd_tools.services.scene_model_service`

| 呼び出し | 戻り値 |
|---|---|
| `SceneModelService.list_mmd_models()` | モデルルートのフルパスを重複なく名前順に並べた文字列リスト。該当なしは空リスト |
| `SceneModelService.resolve_model_from_selection(available_models=None)` | 選択に含まれる候補が1体ならそのパス、それ以外は`None`。候補を省略すると全モデル、空リストなら候補なし |
| `SceneModelService.get_model_skeleton(model_root)` | ルートのパスを受け、`model_root`と`bones`を持つ辞書を返す |

この3つの操作はシーンを変更しません。`get_model_skeleton()`の戻り値はJSONに変換できます。名前や階層を変えたら取得し直してください。

`bones`は`index`順で、各辞書に次の情報が入ります。

- `index`、`name`、`name_english`
- `parent_index`（親なしは−1）、`joint`（フルパス）
- `pmx_rest_position`（PMX座標の絶対位置）
- `bind_world_matrix`（Mayaのバインド時ワールド行列、行優先16要素、移動はcm）

骨の識別にはモデル内で一意の`index`を、Mayaでの参照には`joint`を使います。`parent_index`はPMXの親を示します。基準姿勢は保存したバインド情報や読み込み時の情報から取得します。

ルートが不正または曖昧なら`ValueError`が発生します。骨情報が不正なら`MayaSceneMetadataError`、バインド基底を解決できなければ`BindBasisResolutionError`が発生します。

## モデルとモーションの読み込み

モデル用のクラスは`mmd_tools.actions.import_model_action`から、VMD用は`mmd_tools.actions.import_vmd_action`から読み込みます。

| 呼び出し | 戻り値とシーンへの影響 |
|---|---|
| `ImportModelRequest(file_path, options, create_new_scene=False, progress_callback=None)` | PMXまたはPMDの読み込み要求 |
| `ImportModelAction.execute(request)` | モデルを作成し、`ImportModelResult`を返す。`root_node`はモデルルート |
| `ImportVmdRequest(file_path, options, create_new_scene=False, progress_callback=None)` | VMDの読み込み要求 |
| `ImportVmdAction.execute(request)` | アニメーションや時間単位を変更し、`ImportVmdResult`を返す。`root_node`は成功時に真偽値の`True` |

**`create_new_scene=True`は未保存の変更を破棄します。** キー検査後、ファイルを読む前に新規シーンを強制作成します。

`progress_callback`は整数の進捗値を受け取ります。読み込み中に診断情報などが`options`に書き込まれます。

両結果とも`succeeded`が真なら`outcome`は警告なしで`success`、警告ありで`partial`です。`warnings`は警告のリストです。例外時は`succeeded=False`、`outcome="fatal"`で`error`に例外が入ります。処理結果が偽の場合も`fatal`になり、`error`は`None`のことがあります。

`ImportModelResult.root_node`にはMayaの`cmds.group`が返した名前がそのまま入ります。シーン内で一意なら`MMT_TestModel_root`のような短い名前になることがあります。`list_mmd_models()`の結果と比較するときは、`cmds.ls(result.root_node, long=True)`で`|MMT_TestModel_root`のようなフルパスにそろえてください。

### ImportModelRequest.options
| キー | 型 | 既定値 | 意味 |
|---|---|---|---|
| `scale` | float | 保存設定（初期値1.0） | モデルの倍率 |
| `use_namespace` | bool | False | モデルごとに一意の名前空間を作る |
| `custom_namespace` | str | None | 名前空間の候補名。省略時はモデル名から生成。PMXでは読み込み時の基底名にも使う |
| `setup_rig` | bool | True | リグを構築する |
| `setup_bone_orientation` | bool | True | ボーンの向きを設定する |
| `import_physics` | bool | True | 物理演算を取り込む |
| `import_morphs` | bool | 保存設定（True） | PMX読み込みでモーフを含める |
| `create_mmd_control_rig` | bool | False | 読み込み後にMMD Control Rigを作る |
| `separate_meshes_by_material` | bool | 保存設定（False） | 材質ごとにメッシュを分ける |
| `auto_resolve_textures` | bool | 保存設定（True） | 未解決のテクスチャを自動で探索する |
| `disable_backface_culling` | bool | 保存設定（True） | 背面のカリングを無効にする |

PMXのジオメトリ読み込みにはC++プラグインが必要です。

### ImportVmdRequest.options
| キー | 型 | 既定値 | 意味 |
|---|---|---|---|
| `target_model` | str | None | モデルルート。骨、モーフ、IK表示を含む場合は必須。カメラ・照明のみなら辞書から削除される |
| `pmx_bytes` | bytes | None | ベイク元のPMXデータ |
| `pmx_path` | str | None | ベイク元のPMXパス。両方省略するとモデルに保存したファイルを探す |
| `vmd_fps` | int | 30 | シーンのfps。24、30、60から選ぶ。フレーム番号は維持する |
| `motion_scale` | float | 1.0 | モーションの移動倍率 |
| `use_animation_layers` | bool | True | 通常読み込みでアニメーションレイヤーを使う |
| `import_camera_animation` | bool | True | カメラを取り込む |
| `import_light_animation` | bool | True | 照明を取り込む |
| `clear_existing_motion` | bool | False | 既存モーションを消してから適用する |
| `create_mmd_control_rig` | bool | False | MMD Control Rigに直接取り込む。ベイクと併用不可 |
| `use_quaternion_interpolation` | bool | create_mmd_control_rigと同じ | 疎な回転キーを球面線形補間する |
| `bake_mode` | bool | False | ランタイムでモーションをベイクする |
| `use_native_physics_bake` | bool | False | ベイク時にネイティブ物理演算を試す |
| `reduce_bake_keys` | bool | False | ベイク時にキーを削減する |
| `reduce_translate_tolerance` | float | 0.0005 | キー削減時の移動許容誤差（0以上） |
| `reduce_rotate_tolerance` | float | 0.0001 | キー削減時の回転許容誤差（0以上） |
| `reduce_morph_tolerance` | float | 0.001 | キー削減時のモーフ許容誤差（0以上） |

VMD読み込みではモデル専用のキーを無視します。モーションの移動倍率には`motion_scale`を使います。`create_mmd_control_rig`は両方の読み込みで有効です。

## PMX・VMD・VPDの書き出し

`mmd_tools.services.export_workflow_service`から読み込みます。PMDの書き出しには対応していません。

| 呼び出し | 戻り値とシーンへの影響 |
|---|---|
| `ExportWorkflowRequest(file_path, options, model_data=None, animation_data=None)` | 書き出し要求。末尾2引数は内部データ用なので省略する |
| `ExportWorkflowService.validate(request, *, progress_callback=None)` | 読み取り専用。シーンを検査し、PMXではモデルデータも収集・検査する。状態はReadyまたはBlocked |
| `ExportWorkflowService.execute(request, *, acknowledge_warnings=False, warning_callback=None, progress_callback=None)` | PMXモデル、VMDモーションまたは現在のVPDポーズをファイルに書く。VMDのサンプリングではシーンの時刻が一時的に変わり得る |

両メソッドとも`ExportWorkflowResult`を返します。`state`は実行成功時に`Succeeded`、検査で停止すると`Blocked`、処理失敗時に`Failed`、キャンセル時に`Cancelled`です。`succeeded`は`Succeeded`のときだけ真です。失敗時は`report.issues`と`error`（例外がなければ`None`）を確認します。`warnings`は阻止理由も含む指摘一覧、`metadata`は検査情報の辞書です。事前検査自体が投げた例外は呼び出し側に伝わることがあります。

`progress_callback`は工程名の文字列を受け取ります。PMX・VMDで警告の確認が必要な場合、`warning_callback(report)`から真を返すか、`acknowledge_warnings=True`で事前承認します。VMDの警告を拒否すると`Blocked`になります。

### ExportWorkflowRequest.options
| キー | 型 | 既定値 | 意味 |
|---|---|---|---|
| `export_format` | str | 拡張子 | pmx、vmd、vpd。出力先と一致させる |
| `current_model_root` | str | 未指定 | モデルルートのフルパス。キャラクターVMDには必須。PMX・VPDでも対象を明示できる |
| `require_target` | bool | True | 事前検査で対象を必須にする。モデルなしのカメラ出力ではFalseにする |
| `export_target` | str | character | VMDの対象。character、camera、camera+light。省略時はタグ付きトラックも探索するため、モデルだけならcharacterを明示する |
| `export_strategy` | str | 形式に依存 | VMDはbake_timeline。カメラ系ではpreserve_keysも選べる。VPDはcurrent_pose固定。PMXでは指定不要 |
| `frame_range` | tuple[int, int] | 自動 | VMDのベイク範囲（両端を含み、0≦開始≦終了）。preserve_keysでは指定不可 |
| `start_frame` | int | 未指定 | frame_rangeを省略した場合の開始。end_frameと対で指定する |
| `end_frame` | int | 未指定 | 同じ範囲の終了 |
| `motion_scale` | float | 1.0 | VMDの移動量の換算倍率。0は1.0として扱う |
| `model_name` | str | 自動取得 | VMDヘッダーのモデル名 |
| `cameras` | list[str] | 自動検出 | VMDのカメラ。カメラ出力ではタグ付き1台、なければ選択中の1台を使う |
| `lights` | list[str] | タグから検出 | VMDの照明ノード |
| `bake_timeline_exact_run_reduction` | bool | True | VMDベイクで同じ値が連続するキーを削減する |
| `authoring_semantics` | str | auto | PMXで編集用の属性を反映するauto、従来の収集結果を使うlegacy |
| `model_file` | str | 空文字列 | VPDのモデルファイル名 |
| `validation_report_dir` | str | None | PMX・VMDの検査レポート保存先 |
| `source_path` | str | 未指定 | 出力先との一致を検査する入力パス |

## HumanIKのベイク

`mmd_tools.core.humanik_frontend`

同じセッションで次の順に操作します。`model_root`にはモデルルートのパスを渡します。ソースの選択はセッションの状態を変えます。キャラクターの登録、リグ作成、プレビュー、ベイク、復元はシーンを変更します。

| 呼び出し | 戻り値と操作 |
|---|---|
| `HumanIkFrontendSession.setup_and_characterize(model_root, *, profile=None, include_fingers=None)` | MMDモデルをキャラクターとして登録し、HumanIkFrontendBindingを返す。両方省略でbody-only。指を含める場合はfullまたはinclude_fingers=True |
| `HumanIkFrontendSession.enter_source_mode(model_root)` | 登録済みのMMDソースを選び、HumanIkFrontendBindingを返す |
| `HumanIkFrontendSession.enter_external_source_mode(character)` | 外部のHumanIKキャラクター名を指定する場合はこちらを使う。結果は辞書 |
| `HumanIkFrontendSession.create_control_rig(model_root)` | Control Rigを経由する場合だけ、プレビュー前に登録済みのターゲットに作成する。成功時はTrue |
| `HumanIkFrontendSession.enter_target_mode(model_root)` | ソースと別の登録済みモデルでプレビューを開始し、HumanIkTargetPreviewを返す。MMD同士ではプロファイルをそろえる |
| `HumanIkFrontendSession.bake_to_mmd_rig(start=None, end=None)` | プレビューを直接MMDリグへ焼き込み、HumanIkBakeResultを返す |
| `HumanIkFrontendSession.bake_to_control_rig(start=None, end=None)` | Control Rigへ焼き込み、編集可能なままHumanIkControlRigBakeResult（character、start、end、command）を返す |
| `HumanIkFrontendSession.bake_from_control_rig(start=None, end=None)` | 編集結果をMMDリグへ焼き込み、Control Rigの処理を終了してHumanIkBakeResultを返す |
| `HumanIkFrontendSession.restore_mmd_rig(delete_baked_control_rig=False)` | 復元処理の結果をboolで返す。ベイク済みのControl Rigは既定で保持し、Trueで削除を要求する |

ベイクの開始と終了は整数で個別に指定できます。省略時は再生開始を切り上げ、終了を切り下げます。`HumanIkBakeResult`には`start`、`end`、`key_count`、`routes`、`max_error`、`warnings`などが入ります。空の範囲やプロファイルの矛盾は`ValueError`、プレビューや必要なリグがない場合は`RuntimeError`になります。Maya側の例外も呼び出し側で処理してください。

`bake_to_mmd_rig()`が成功するとプレビューは終了し、追加の`restore_mmd_rig()`は不要です。ほかに復元対象がなければ、`restore_mmd_rig()`は何も復元せずに`False`を返します。

---
title: Python API
description: MayaのPythonからMMDモデルを読み込み、骨を取得し、VMDを適用・書き出しする方法とHumanIKのベイク手順です。
---

## 使う前に

[Maya 2024〜2027](/reference/compatibility)にMaya MMD Toolsを[インストール](/getting-started/installation)します。プラグインマネージャーで`mmd_tools_plugin.py`の`ロード`にチェックを入れます。シーンを操作するクラスの生成とメソッドの呼び出しは、Mayaのメインスレッドで行ってください。別スレッドからの切り替えは呼び出し側で行います。

### mayapyで準備する

`root`には`mmd_tools`と`plug-ins`があるフォルダを指定します。既定ではPythonプラグインの初期化時に対応するC++プラグインを探してロードを試みます。PMXのジオメトリを読み込むにはC++プラグインが必要です。

```python
import sys
from pathlib import Path

import maya.standalone

root = Path("C:/work/maya_mmd_tools")
sys.path.insert(0, str(root))
maya.standalone.initialize(name="python")
from maya import cmds

cmds.loadPlugin(str(root / "plug-ins" / "mmd_tools_plugin.py"))
```

## モデル一覧を表示する

MayaのスクリプトエディタのPythonタブで実行します。空のシーンでは`[]`と表示されます。

```python
from mmd_tools.services.scene_model_service import SceneModelService

print(SceneModelService().list_mmd_models())
```

## 目的から選ぶ

公開APIは[クラス一覧](/api/reference)に記載したクラスとメンバーです。0.xでは呼び出し方や戻り値が変わることがあります。[使用例](/api/examples)にはPMXの読み込みからVMDの書き出しまでを続けて実行する例もあります。

| 目的 | 使うクラス（リファレンス） |
| --- | --- |
| モデルを探す、骨を取得する | [SceneModelService](/api/reference/SceneModelService) |
| PMX・PMDを読み込む | [ImportModelRequest](/api/reference/ImportModelRequest) → [ImportModelAction](/api/reference/ImportModelAction) → [ImportModelResult](/api/reference/ImportModelResult) |
| VMDを適用する | [ImportVmdRequest](/api/reference/ImportVmdRequest) → [ImportVmdAction](/api/reference/ImportVmdAction) → [ImportVmdResult](/api/reference/ImportVmdResult) |
| PMX・VMD・VPDを書き出す（試験的） | [ExportWorkflowRequest](/api/reference/ExportWorkflowRequest) → [ExportWorkflowService](/api/reference/ExportWorkflowService) → [ExportWorkflowResult](/api/reference/ExportWorkflowResult) |
| HumanIKでベイクする（試験的） | [HumanIkFrontendSession](/api/reference/HumanIkFrontendSession) → [HumanIkBakeResult](/api/reference/HumanIkBakeResult) |

## 共通の使い方

サービス、アクション、セッションは引数なしで生成し、インスタンスから呼び出します。Requestの作成とResultの参照だけならシーンに触れません。`file_path`はファイル名を含む文字列です。

`options`には操作ごとに新しい辞書を渡します。`{}`でも「保存設定」の項目はMMD Editorの設定を使うため、PCによって結果が変わります。結果をそろえるには値を明示します。

各Requestに載せたキーを使います。未知のキーがあるとシーン操作前に失敗し、`result.error`の`ValueError`に未知のキーと公開キー一覧が入ります。値の型や組み合わせはこの段階では検査しません。VMD読み込みでは`ImportModelRequest`専用のオプションを既知のキーとして受け付け、無視します。`create_mmd_control_rig`は両方で有効です。

**`create_new_scene=True`は未保存の変更を破棄します。** モデルの追加時は既定のFalseを使い、2体目には`use_namespace=True`を勧めます。PMX読み込みではモデルルートが選択され、VMD適用では時間単位や再生範囲が変わることがあります。

### モデルの指定と倍率

モデル読み込みの`result.root_node`は`MMT_TestModel_root`のような短い名前の場合があります。他のAPIに渡す前や一覧との比較前に、`root, = cmds.ls(result.root_node, long=True)`で`|MMT_TestModel_root`のようなフルパスにします。`get_model_skeleton`の`model_root`は一意な短い名前も受け付けます。VMDの`target_model`とHumanIKの`model_root`もMayaが一意に解決できる短い名前を受け付けますが、HumanIKでは登録時と異なる表記で同じモデルを指定できません。どちらもフルパスで統一してください。VMDの成功判定には`succeeded`を使います。

通常の骨モーションでは、PMXの`scale`でモデルの大きさを決め、VMD読み込みで移動量に`motion_scale`を掛け、書き出しでバインド姿勢からの移動量を`motion_scale`で割ります。`scale=0.1`なら読み込みと書き出しの`motion_scale`もそれぞれ`0.1`にします。

骨の取得で発生する例外は次のモジュールから読み込みます。

```python
from mmd_tools.adapters.maya_scene_metadata_backend import MayaSceneMetadataError
from mmd_tools.core.physics_bind_basis import BindBasisResolutionError
```

### 警告と検査結果を表示する

読み込みの`result.warnings`は`List[Any]`です。`code`や`message`を持つ辞書などが混在し、共通の重大度や本文の属性はありません。

```python
for warning in result.warnings:
    print(warning)
```

書き出しでは`validate()`と`execute()`が結果を返すとき、`report`は常にあります。事前検査の例外が直接伝わる場合は結果を受け取れません。`report.issues`の各要素は`ExportValidationIssue`です。重大度は`fatal`、`warning`、`info`のいずれかです。`blocking`は処理を止めるかどうかを示します。

```python
for issue in result.report.issues:
    print(issue.severity, issue.code, issue.path, issue.reason, issue.action, issue.blocking)
print(result.error)
```

## 書き出し（試験的）

[書き出しの制限事項](/guides/export#制限事項)を確認してください。PMDの書き出しには対応していません。成功すると同名のファイルは置き換えられます。

| 検査結果 | `validate()` | `execute()`で未承認 | 承認して再実行 |
| --- | --- | --- | --- |
| 承認が必要な警告のみ（VMD） | Ready | Blocked | Succeeded |
| 承認が必要な警告のみ（PMX） | Ready | Failed | Succeeded |
| シーンの事前検査で処理を止めるエラー | Blocked | Blocked | Blocked |

承認後の状態は、後続の処理が成功した場合です。`warning_callback(report)`で真を返すか、内容を確認してから`acknowledge_warnings=True`を渡します。`validate()`では書き込み時の検査までは行いません。`Ready`の段階では`succeeded`は偽です。

## HumanIK（試験的）

[HumanIKの制限事項](/guides/humanik#制限事項)を確認し、作業前にシーンを保存します。登録、リグ作成、プレビュー、ベイク、復元はシーンを変更します。ソースの選択はセッションの状態を変えます。

割り当てた骨の動きを移します。指を含める場合は`profile="full"`にします。モーフやVMDのIKオン／オフのキーは転送しません。自動Tポーズには左右の上腕と前腕（`LeftArm`、`LeftForeArm`、`RightArm`、`RightForeArm`）が必要です。Maya側で定義をロックできない場合も登録に失敗します。

Maya側の例外も呼び出し側で処理します。途中で失敗したら同じセッションで`restore_mmd_rig()`を呼べます。復元対象がなければFalseを返します。

- 登録時は姿勢を戻し、失敗した定義の削除を試みます。未処理の姿勢や定義は復元時に再試行します。登録済みのキャラクターは残ります。
- プレビュー開始時は接続の復元を試みます。開始前に復元も失敗した場合、セッションにはプレビューが保存されないため、保存したシーンからやり直してください。
- MMDリグへの書き込みに失敗すると、キーや接続を戻す処理を試みます。プレビューが残っていれば復元します。直接ベイクが成功したら追加の復元は不要です。ベイク済みのControl Rigは既定で残ります。復元は書き込んだキー全体の取り消しには使えません。

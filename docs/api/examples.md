---
title: Python APIの使用例
description: PMXの読み込み、骨の取得、VMDの適用と書き出し、HumanIKのベイクをPythonで実行します。
---

[使う前に](/api)の準備を済ませてください。各例は個別に実行できます。ファイルのパスは環境に合わせて変更してください。

## PMXを読み込み、VMDを適用して書き出す

既存のフォルダに入力とは別の出力先を指定します。同名のファイルは置き換えられます。警告の承認が必要な場合は[検査結果](/api#警告と検査結果を表示する)を確認してください。

```python
from maya import cmds
from mmd_tools.actions.import_model_action import ImportModelAction, ImportModelRequest
from mmd_tools.actions.import_vmd_action import ImportVmdAction, ImportVmdRequest
from mmd_tools.services.export_workflow_service import ExportWorkflowRequest, ExportWorkflowService

pmx_path = "C:/work/model.pmx"
vmd_path = "C:/work/motion.vmd"
output_path = "C:/work/export.vmd"

model = ImportModelAction().execute(ImportModelRequest(pmx_path, {"scale": 0.1}))
if not model.succeeded:
    raise RuntimeError(model.outcome, model.warnings) from model.error
root, = cmds.ls(model.root_node, long=True)
motion = ImportVmdAction().execute(ImportVmdRequest(vmd_path, {
    "target_model": root, "motion_scale": 0.1,
}))
if not motion.succeeded:
    raise RuntimeError(motion.outcome, motion.warnings) from motion.error
result = ExportWorkflowService().execute(ExportWorkflowRequest(output_path, {
    "current_model_root": root, "export_target": "character", "motion_scale": 0.1,
}))
if not result.succeeded:
    for issue in result.report.issues:
        print(issue.severity, issue.code, issue.reason)
    raise RuntimeError(result.state) from result.error
print(output_path)
```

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
    raise RuntimeError(result.outcome, result.error, result.warnings) from result.error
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
    raise RuntimeError(result.outcome, result.error, result.warnings) from result.error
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
    raise RuntimeError(result.state, result.error) from result.error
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

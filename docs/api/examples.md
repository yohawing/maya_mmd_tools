---
title: Python APIの使用例
description: モデルとVMDの読み込み、骨の取得、材質・骨・モーフ・物理の編集、Control Rig、書き出し、HumanIKのベイクをPythonで実行します。
---

[使う前に](/api)の準備を済ませ、ファイルのパスを変えて実行してください。各例は個別に実行できます。

## PMXを読み込み、VMDを適用して書き出す

`output_path`と同じ名前のファイルは置き換えられます。

```python
from mmd_tools.io import import_model, import_vmd
from mmd_tools.services.export_workflow_service import ExportWorkflowRequest, ExportWorkflowService

pmx_path = "C:/work/model.pmx"
vmd_path = "C:/work/motion.vmd"
output_path = "C:/work/export.vmd"

model = import_model(pmx_path, scale=0.1)
import_vmd(vmd_path, model.root, motion_scale=0.1)
result = ExportWorkflowService().execute(ExportWorkflowRequest(output_path, {
    "current_model_root": model.root, "export_target": "character", "motion_scale": 0.1,
}))
for issue in result.report.issues:
    print(issue.severity, issue.code, issue.reason)
print(result.state)
```

`Blocked`で止まり、表示された警告を承知のうえで続けるときは、`execute`に`acknowledge_warnings=True`を渡します。

## 選択したモデルの骨を取得する

MMDモデルのルートか、その子ノードを選択してから実行します。

```python
from mmd_tools.services.scene_model_service import SceneModelService

scene = SceneModelService()
root = scene.resolve_model_from_selection()
if root is None:
    raise ValueError("MMDモデルを1つ選択してください")
for bone in scene.get_model_skeleton(root)["bones"]:
    print(bone["index"], bone["name"], bone["joint"])
```

## 材質・骨・モーフの値を変える

シーンの最初のモデルを書き換えます。値は`dataclasses.replace`で写しを作って変え、`update_*`に渡します。MMD Editorの変更と同じように、取り消し（Undo）もできます。

```python
from dataclasses import replace

from mmd_tools.adapters.maya_authoring_factory import build_maya_authoring_composition
from mmd_tools.services.scene_model_service import SceneModelService

root = SceneModelService().list_mmd_models()[0]
editor = build_maya_authoring_composition().coordinator
model = editor.read_spec(root)

material = editor.update_material(root, replace(model.materials[0], diffuse=(1.0, 0.8, 0.8, 1.0)))
bone = next(bone for bone in model.bones if bone.name == "センター")
bone = editor.update_bone(root, replace(bone, name_english="center"))
morph = editor.update_morph(root, replace(model.morphs[0], name_english="first"))
print(material.diffuse, bone.name_english, morph.name_english)
```

`read_spec`はモデル全体を読むので、大きなモデルでは1秒以上かかります。続けて変えるときは、返ってきた値を使い回します。同じ名前の骨やモーフがあるモデルでは、`index`で選びます。

## 剛体の値を変えて物理を動かす

シーンの最初のモデルで、揺れる剛体だけを軽くして減衰を強めます。骨に追従するだけの剛体（`physics_mode`が0）は変えません。

```python
from dataclasses import replace

from mmd_tools.core.physics_authoring import read_rigid_bodies, set_physics_enabled, update_rigid_body
from mmd_tools.services.scene_model_service import SceneModelService

root = SceneModelService().list_mmd_models()[0]
for body in read_rigid_bodies(root):
    if body.physics_mode != 0:
        body = update_rigid_body(root, replace(body, mass=body.mass * 0.5, linear_damping=0.9))
        print(body.index, body.name, body.mass)
set_physics_enabled(root, True)
```

位置と回転はPMXの座標系（Z軸の向きがMayaと逆）で、回転は度です。`related_bone`には骨のジョイントを、`rigid_body_a`と`rigid_body_b`には剛体の`binding_identity`を渡します。

## MMD Control Rigで編集してベイクする

シーンの最初のモデルにControl Rigを作り、動きを元のモデルへ戻してからリグを消します。

```python
from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig
from mmd_tools.core.mmd_control_rig_motion import (
    bake_mmd_control_rig, enter_mmd_control_rig_edit, restore_and_remove_mmd_control_rig,
)
from mmd_tools.services.scene_model_service import SceneModelService

root = SceneModelService().list_mmd_models()[0]
rig = build_mmd_control_rig(root)
enter_mmd_control_rig_edit(root)
print(rig.control_group, len(rig.controls))

# ここでコントローラーを動かします。

bake_mmd_control_rig(root)
restore_and_remove_mmd_control_rig(root)
```

## HumanIKで動きを移す

MMDモデルを2体だけ読み込み、動きを渡す側を選択します。もう一方に再生範囲のキーを書き込みます。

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

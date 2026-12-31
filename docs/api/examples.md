---
title: Python APIの使用例
description: モデルとVMDの読み込みと書き出し、モデルの作成と編集、物理、ライト、コントロールリグ、Time Editor、HumanIKをPythonで実行します。
---

先に[使う前に](/api#使う前に)の準備を済ませてください。各例は個別に実行できます。ファイルのパスは書き換えてください。`SceneModels`を使う例は、シーンにMMDモデルを読み込んでから実行します。

## PMXを読み込み、VMDを適用して書き出す

書き出し先（`output_path`）にファイルがあるときは上書きします。

```python
from mmd_tools.io import Exporter, ExportRequest, import_model, import_vmd

pmx_path = "C:/work/model.pmx"
vmd_path = "C:/work/motion.vmd"
output_path = "C:/work/export.vmd"

model = import_model(pmx_path, scale=0.1)
import_vmd(vmd_path, model.model_root, motion_scale=0.1)
result = Exporter().export(ExportRequest(
    output_path, model_root=model.model_root, export_target="character", motion_scale=0.1,
))
for issue in result.report.issues:
    print(issue.severity, issue.code, issue.reason)
print(result.state)
```

警告があると書き出さずに止まり、`result.state`が`Blocked`になります。内容を確認して続けるときは、`export`に`acknowledge_warnings=True`を渡します。エラーがあるときは続けられません。

## 読み込まずにファイルの中身を調べる

シーンを変えずに、モデルとモーションのボーン名を比べます。PMX・PMD・VMD・VPDを読めます。

```python
from mmd_tools.core.mmd_parser import parse_mmd_file

pmx_path = "C:/work/model.pmx"
vmd_path = "C:/work/motion.vmd"

model = parse_mmd_file(pmx_path)
motion = parse_mmd_file(vmd_path)
print(model.header.model_name, len(model.vertices), len(model.materials))
missing = {key.bone_name for key in motion.bone_frames} - {bone.name for bone in model.bones}
print("モデルにないボーン:", sorted(missing))
```

座標と回転はファイルに書かれた値のままで、Mayaの座標系には変換しません。

## テンプレートからモデルを作る

テンプレートの一覧を表示し、準標準ボーンのモデルを作ります。

```python
from mmd_tools.core.model_template import list_model_templates
from mmd_tools.model_editor import ModelEditor

for template in list_model_templates():
    print(template.template_id, template.label)
root = ModelEditor().create_model("pmx20-semistandard-v1", "新しいモデル", "new model")
print(root)
```

## メッシュを追加してPMXに書き出す

モデルのルートの子にしたメッシュが書き出しの対象です。テンプレートに入っている仮の立方体を消し、スキンとマテリアルを付けて、頂点モーフを1つ作ります。

```python
from dataclasses import replace

from maya import cmds
from mmd_tools.core.model_spec import MmdMorphSpec
from mmd_tools.io import Exporter, ExportRequest
from mmd_tools.model_editor import ModelEditor

pmx_output_path = "C:/work/new_model.pmx"

editor = ModelEditor()
root = editor.create_model("pmx20-semistandard-v1", "新しいモデル")
bones = {bone.name: bone.maya_node for bone in editor.read_spec(root).bones}
cmds.delete(f"{root}|mmdTemplateCube")

mesh = cmds.polyCube(height=2, constructionHistory=False)[0]
mesh = cmds.ls(cmds.parent(mesh, root)[0], long=True)[0]
cmds.skinCluster(bones["センター"], mesh, toSelectedBones=True)

material = editor.create_material(root)
material = editor.update_material(root, replace(material, name="本体"))
engine = cmds.listConnections(material.maya_node, type="shadingEngine")[0]
cmds.sets(mesh, edit=True, forceElement=engine)
editor.delete_material(root, 0)

morph = editor.create_morph(root, MmdMorphSpec("伸びる", morph_type="vertex", panel=4))
top = editor.read_vertex_indices(mesh)[2:6]
offsets = [{"vertex_index": index, "position_offset": (0, 1, 0)} for index in top]
editor.replace_morph_offsets(root, morph.index, offsets)

result = Exporter().export(ExportRequest(pmx_output_path, model_root=root), acknowledge_warnings=True)
print(result.state, [issue.reason for issue in result.issues])
```

`panel`は表情パネルの番号で、1が眉、2が目、3が口、4がその他です。

## 選択したモデルのボーンを取得する

MMDモデルのルートか、その子ノードを選択してから実行します。

```python
from mmd_tools.scene import SceneModels

scene = SceneModels()
root = scene.get_selected_model_root()
if root is None:
    raise ValueError("MMDモデルを1つ選択してください")
for bone in scene.get_model_skeleton(root)["bones"]:
    print(bone["index"], bone["name"], bone["joint"])
```

## マテリアル・ボーン・モーフの値を変える

シーンの最初のモデルを書き換えます。`dataclasses.replace`で値を変えたコピーを作り、`update_*`に渡します。MMD Editorの変更と同じように、取り消し（Undo）もできます。

```python
from dataclasses import replace

from mmd_tools.model_editor import ModelEditor
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
editor = ModelEditor()
model = editor.read_spec(root)

material = editor.update_material(root, replace(model.materials[0], diffuse=(1.0, 0.8, 0.8, 1.0)))
bone = next(bone for bone in model.bones if bone.name == "センター")
bone = editor.update_bone(root, replace(bone, name_english="center"))
morph = editor.update_morph(root, replace(model.morphs[0], name_english="first"))
print(material.diffuse, bone.name_english, morph.name_english)
```

`read_spec`はモデル全体を読むので、大きなモデルでは1秒以上かかります。続けてほかの項目を変えるときは`read_spec`の戻り値を使い回し、同じ項目をもう一度変えるときは`update_*`の戻り値を使います。同じ名前のボーンやモーフがあるモデルでは、`index`で選びます。

## ジョイントをボーンに登録し、表示枠に入れる

シーンの最初のモデルに髪飾り用のジョイントを足し、MMDのボーンとして登録して、新しい表示枠に入れます。

```python
from maya import cmds

from mmd_tools.core.pmx_data import PmxDisplayFrame
from mmd_tools.model_editor import ModelEditor
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
editor = ModelEditor()
head = next(bone for bone in editor.read_spec(root).bones if bone.name == "頭")
cmds.select(head.maya_node)
joint = cmds.joint(name="ribbon", relative=True, position=(0, 1, 0))
bone = editor.register_joint(root, cmds.ls(joint, long=True)[0])

frame = PmxDisplayFrame()
frame.name = "髪飾り"
frame.elements = [{"type": 0, "index": bone.index}]
editor.replace_display_frames(root, [*editor.read_display_frames(root), frame])
print(bone.index, bone.name)
```

## 英語名を辞書でまとめて付ける

シーンの最初のモデルで、空いている英語名を同梱の辞書で埋めます。`dry_run=True`で変更の内容を確かめてから実行します。

```python
from mmd_tools.core.name_translation import translate_names
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
for change in translate_names(root, dry_run=True):
    print(change.entry.kind, change.entry.source_name, "→", change.english_name)
translate_names(root)
```

自分の辞書を使うときは、2つ目の引数にCSVのパスを渡します。

## ライトの向きと色を変える

MMDのライトがなければ作ります。向きは、光が進む方向をMayaの座標で指定します。

```python
from mmd_tools.converters.light_converter import set_mmd_light_direction

light = set_mmd_light_direction((0.5, -1.0, -0.5), color=(0.6, 0.6, 0.6))
print(light)
```

## カメラの動きを直して書き出す

カメラのVMDを読み込み、画角を変えてから、カメラだけのVMDに書き出します。

```python
from maya import cmds
from mmd_tools.converters.vmd_camera_animation import (
    find_mmd_camera, find_mmd_camera_target, viewing_angle_to_focal_length,
)
from mmd_tools.io import Exporter, ExportRequest, import_vmd

camera_vmd_path = "C:/work/camera.vmd"
output_path = "C:/work/camera_edited.vmd"

import_vmd(camera_vmd_path)
camera = find_mmd_camera()
target = find_mmd_camera_target(camera)
shape = cmds.listRelatives(camera, shapes=True, fullPath=True)[0]
cmds.setKeyframe(target, attribute="translateY", time=0, value=12)
cmds.setKeyframe(shape, attribute="focalLength", time=0, value=viewing_angle_to_focal_length(shape, 20))

result = Exporter().export(ExportRequest(
    output_path, require_model=False, export_target="camera", export_strategy="preserve_keys",
))
print(result.state)
```

カメラは注視点（`target`）の子です。注視点の移動とX・Y回転、カメラのZ移動とZ回転を変えます。

## 剛体の値を変えて物理を動かす

シーンの最初のモデルで、揺れる剛体だけを軽くして減衰を強めます。ボーンに追従するだけの剛体（`physics_mode`が0）は変えません。

```python
from dataclasses import replace

from mmd_tools.core.physics import read_rigid_bodies, set_physics_enabled, update_rigid_body
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
for body in read_rigid_bodies(root):
    if body.physics_mode != 0:
        body = update_rigid_body(root, replace(body, mass=body.mass * 0.5, linear_damping=0.9))
        print(body.index, body.name, body.mass)
set_physics_enabled(root, True)
```

位置と回転はPMXの座標系（Z軸の向きがMayaと逆）で、回転は度です。剛体が追従するボーンは`related_bone_node`で、Mayaのジョイントを指定します。

剛体どうしをつなぐ物理ジョイントは、`read_physics_joints`と`update_physics_joint`で同じように変えられます。つなぐ剛体は、`rigid_body_a_node`と`rigid_body_b_node`に剛体の`maya_node`を渡して指定します。

## 表情の値を変えてキーを打つ

シーンの最初のモデルで、最初の頂点モーフに値を入れてキーを打ちます。1つのモーフが複数のアトリビュートに分かれていることがあるので、すべてに同じ値を入れます。

```python
from maya import cmds

from mmd_tools.core.morph_weights import get_morph_weight_plugs
from mmd_tools.model_editor import ModelEditor
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
morph = next(morph for morph in ModelEditor().read_spec(root).morphs if morph.morph_type == "vertex")
plugs = get_morph_weight_plugs(root, morph.name)
for plug in plugs:
    cmds.setAttr(plug, 0.5)
    cmds.setKeyframe(plug)
print(morph.name, cmds.getAttr(plugs[0]))
```

## ポーズをコピーして反対側に写す

シーンの最初のモデルで、右腕を回して左腕に写し、上半身のポーズを10フレーム先に貼り付けます。最後にモデル全体を初期ポーズに戻します。コントロールリグで編集しているときは、ジョイントの代わりにコントローラーを渡します。

```python
from maya import cmds

from mmd_tools.core.pose import copy_pose, mirror_pose, paste_pose, reset_pose
from mmd_tools.scene import SceneModels

scene = SceneModels()
root = scene.list_model_roots()[0]
joints = {bone["name"]: bone["joint"] for bone in scene.get_model_skeleton(root)["bones"]}

cmds.rotate(0, 0, 30, joints["右腕"], relative=True, objectSpace=True)
mirror_pose(root, [joints["右腕"]])

pose = copy_pose(root, [joints[name] for name in ("上半身", "右腕", "左腕")])
cmds.currentTime(cmds.currentTime(query=True) + 10)
print(paste_pose(root, pose))
print(reset_pose(root))
```

## コントロールリグで編集してベイクする

シーンの最初のモデルにコントロールリグを作り、付けた動きを元のボーンへベイクしてから、コントロールリグを削除します。

```python
from mmd_tools.core.mmd_control_rig_motion import (
    bake_mmd_control_rig, restore_and_remove_mmd_control_rig, setup_mmd_control_rig,
)
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
rig = setup_mmd_control_rig(root)
print(rig.control_group, len(rig.controls))

# ここでコントローラーを動かします。

bake_mmd_control_rig(root)
restore_and_remove_mmd_control_rig(root)
```

コントロールリグを残したまま元の操作に戻すには`restore_mmd_control_rig`を使い、`setup_mmd_control_rig`でもう一度つなぎます。Time Editorのクリップで動いているモデルでは、先にクリップを削除してください。

## 両腕をIKに切り替える

シーンの最初のモデルで、再生範囲の両腕を、ポーズを保ったままFKからIKへ切り替えます。

```python
from maya import cmds

from mmd_tools.core.mmd_control_rig_arm_ik import inspect_arm_ik
from mmd_tools.core.mmd_control_rig_motion import setup_mmd_control_rig
from mmd_tools.core.mmd_control_rig_range import bake_limbs
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
setup_mmd_control_rig(root)
frame_range = (
    int(cmds.playbackOptions(query=True, minTime=True)),
    int(cmds.playbackOptions(query=True, maxTime=True)),
)
bake_limbs(root, ["left_arm", "right_arm"], to_ik=True, frame_range=frame_range)
print(inspect_arm_ik(root, "left")["target"])
```

`to_ik=False`でFKへ戻します。脚は`left_leg`と`right_leg`で指定します。

## 髪やスカートの物理をコントローラーにベイクする

シーンの最初のモデルに、物理で動くボーンのコントローラーを作り、1〜30フレームの揺れをキーにします。ベイクが終わると物理は止まります。

```python
from mmd_tools.core.mmd_control_rig_motion import setup_mmd_control_rig
from mmd_tools.core.physics import set_physics_enabled
from mmd_tools.core.physics_controls import bake_physics_controls, build_physics_controls
from mmd_tools.scene import SceneModels

root = SceneModels().list_model_roots()[0]
setup_mmd_control_rig(root)
state = build_physics_controls(root)
print(len(state["controls"]))
set_physics_enabled(root, True)
bake_physics_controls(root, frame_range=(1, 30))
```

## VMDをTime Editorのクリップにする

シーンの最初のモデルに、ボーンの動きを含むVMDをクリップとして2回続けて追加します。`start`を省くと、前のクリップの後ろに並びます。

```python
from mmd_tools.core.mmd_time_editor import import_vmd_clip
from mmd_tools.scene import SceneModels

vmd_path = "C:/work/motion.vmd"

root = SceneModels().list_model_roots()[0]
for name in ("first", "second"):
    clip = import_vmd_clip(vmd_path, root, name=name, motion_scale=0.1)
    print(clip.clip_id, clip.name, clip.track)
```

シーンに付いている動きは、`convert_scene_animation_to_clip`でクリップに変えられます。

## HumanIKで動きを移す

MMDモデルを2体だけ読み込み、動きを渡す側を選択します。もう一方に再生範囲のキーを書き込みます。

```python
from mmd_tools.core.humanik_session import HumanIkSession
from mmd_tools.scene import SceneModels

scene = SceneModels()
models = scene.list_model_roots()
source = scene.get_selected_model_root(models)
if len(models) != 2 or source is None:
    raise ValueError("MMDモデルを2体読み込み、ソースだけを選択してください")
target = next(root for root in models if root != source)

session = HumanIkSession()
session.setup_and_characterize(source)
session.set_source(source)
session.setup_and_characterize(target)
session.start_preview(target)
bake = session.bake_to_mmd_rig()
print(bake.start_frame, bake.end_frame, bake.key_count, bake.warnings)
```

MMDモデルではないHumanIKキャラクターから移すときは、キャラクタライズをロックし、ソース側の2行の代わりに`session.set_external_source("キャラクター名")`を呼びます。足とつま先のIKは、IKのボーンにキーを書き込んで有効のまま残します。

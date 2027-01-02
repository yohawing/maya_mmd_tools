---
title: Python API
description: MayaのPythonからMMDモデルとVMDを読み込み、編集し、書き出す方法です。
---

画面のボタンと同じ処理を、Pythonからも実行できます。関数の引数と戻り値は[リファレンス](/api/reference)（英語）に、動かせるコードは[使用例](/api/examples)にあります。0.xの間は、呼び出し方が変わることがあります。

## 使う前に

[Maya 2024〜2027](/reference/compatibility)にMaya MMD Toolsを[インストール](/getting-started/installation)しておきます。ロードしていない場合は、プラグインマネージャーで`mmd_tools_plugin.py`をロードしてください。

## 最初のコード

PMXモデルを読み込み、VMDモーションを適用します。2つのファイルのパスを書き換え、スクリプトエディタのPythonタブで実行してください。

```python
from mmd_tools.io import import_model, import_vmd

model = import_model("C:/work/model.pmx")
import_vmd("C:/work/motion.vmd", model.model_root)
```

シーンにあるモデルを使うときは、`find_model`で取得します。

```python
from mmd_tools.scene import SceneModels

root = SceneModels().find_model()
```

選択中のモデルを返します。何も選択していなければ、シーンに1体だけあるモデルを返します。複数あるときは、`find_model("初音ミク")`のように、MMDのモデル名かMayaのノード名で選べます。

## 知っておくこと

- **失敗**：読み込み、書き出し、編集に失敗すると例外が発生します。
- **警告**：読み込みが終わっても、見つからないテクスチャなどが戻り値の`warnings`に入ることがあります。
- **倍率**：`import_model`は元の大きさで読み込みます。変えるときは`scale=0.1`のように渡します。倍率はモデルに記録され、VMDやVPDの移動量にも同じ倍率が使われます。書き出したファイルは元の大きさに戻ります。
- **FPS**：`import_vmd`はシーンを30 FPSに変えます。24か60にするときは`scene_fps`を渡します。
- **既定値**：リファレンスに書かれた値です。MMD Editorの設定は影響しません。
- **2体目のモデル**：`import_model`に`use_namespace=True`を渡すと、1体目とノード名が重なりません。
- **スレッド**：関数はMayaのメインスレッドから呼んでください。

書き出し、コントロールリグ、HumanIKは試験的な機能です。先に[書き出し](/guides/export#制限事項)、[コントロールリグ](/guides/control-rig#制限事項)、[HumanIK](/guides/humanik#制限事項)の制限事項を確認し、シーンを保存してください。

## mayapyで使う

Mayaの画面を開かずに`mayapy`で実行するときは、先にMayaの初期化とロードを行います。`root`は、`mmd_tools`と`plug-ins`が入っているフォルダのパスに書き換えてください。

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

---
title: Python API
description: MayaのPythonからMMDモデルとVMDを読み込み、編集し、書き出す方法です。
---

画面のボタンと同じ処理を、Pythonからも実行できます。関数の引数と戻り値は[リファレンス](/api/reference)（英語）に、動かせるコードは[使用例](/api/examples)にあります。0.xの間は、呼び出し方が変わることがあります。

## 使う前に

[Maya 2024〜2027](/reference/compatibility)にMaya MMD Toolsを[インストール](/getting-started/installation)し、プラグインマネージャーで`mmd_tools_plugin.py`をロードします。関数はMayaのメインスレッドから呼んでください。

`mayapy`では、先に次のコードを実行します。`root`は、`mmd_tools`と`plug-ins`が入っているフォルダのパスに書き換えてください。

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

## 最初のコード

PMXモデルを読み込み、VMDモーションを適用します。2つのファイルのパスを書き換え、スクリプトエディタのPythonタブで実行してください。

```python
from mmd_tools.io import import_model, import_vmd

model = import_model("C:/work/model.pmx", scale=0.1)
import_vmd("C:/work/motion.vmd", model.model_root, motion_scale=0.1)
```

## 知っておくこと

- **モデルの指定**：モデルを扱う関数には、モデルルートのフルパス（`|MMT_TestModel_root`など）を渡します。`import_model`の戻り値の`model_root`や、[`SceneModels`](/api/examples#選択したモデルのボーンを取得する)で取得できます。
- **失敗**：読み込み・編集・リグの関数は例外を発生させます。書き出しは、成否を戻り値の`succeeded`で、見つかった問題を`report`で伝えます。ただし、シーンを読めないときは例外を発生させます。
- **警告**：読み込みが終わっても、見つからないテクスチャなどが戻り値の`warnings`に入ることがあります。
- **既定値**：リファレンスに書かれた値です。MMD Editorの設定は影響しません。
- **倍率**：`scale=0.1`で読み込んだモデルには、VMDの読み込みと書き出しでも`motion_scale=0.1`を指定します。
- **2体目のモデル**：`import_model`に`use_namespace=True`を渡すと、1体目とノード名が重なりません。

書き出し、コントロールリグ、HumanIKは試験的な機能です。先に[書き出し](/guides/export#制限事項)、[コントロールリグ](/guides/control-rig#制限事項)、[HumanIK](/guides/humanik#制限事項)の制限事項を確認し、シーンを保存してください。

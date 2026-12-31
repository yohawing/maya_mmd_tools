---
title: Python API
description: MayaのPythonからMMDモデルとVMDを読み込み、編集し、書き出す方法です。
---

画面のボタンと同じ関数を、Pythonからも呼べます。関数の引数と戻り値は[リファレンス](/api/reference)（英語）に、動かせるコードは[使用例](/api/examples)にあります。0.xの間は、呼び出し方が変わることがあります。

## 使う前に

[Maya 2024〜2027](/reference/compatibility)にMaya MMD Toolsを[インストール](/getting-started/installation)し、プラグインマネージャーで`mmd_tools_plugin.py`をロードします。関数はMayaのメインスレッドから呼んでください。

`mayapy`では、先に次のコードを実行します。`root`は`mmd_tools`と`plug-ins`があるフォルダです。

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

スクリプトエディタのPythonタブで実行します。

```python
from mmd_tools.io import import_model, import_vmd

model = import_model("C:/work/model.pmx", scale=0.1)
import_vmd("C:/work/motion.vmd", model.model_root, motion_scale=0.1)
```

## 知っておくこと

- **モデルの指定**：どの関数も、モデルルートのフルパス（`|MMT_TestModel_root`など）を受け取ります。
- **失敗**：読み込み・編集・リグの関数は例外を発生させます。書き出しは、見つかった問題を結果の`succeeded`と`report`で伝えます。シーンを読めないときは例外になります。
- **警告**：読み込みが終わっても、見つからないテクスチャなどが`warnings`に入ることがあります。
- **既定値**：リファレンスに書かれた値です。MMD Editorの設定は影響しません。
- **倍率**：`scale=0.1`で読み込んだモデルには、VMDの読み込みと書き出しでも`motion_scale=0.1`を指定します。
- **2体目のモデル**：`use_namespace=True`を付けると名前が重なりません。

書き出しとHumanIKは試験的な機能です。先に[書き出しの制限事項](/guides/export#制限事項)と[HumanIKの制限事項](/guides/humanik#制限事項)を確認し、シーンを保存してください。

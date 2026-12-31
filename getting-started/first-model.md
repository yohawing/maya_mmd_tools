---
title: 最初のモデルを読み込む
description: MMD EditorからPMXまたはPMDモデルをMayaに読み込み、ビューポートで表示を確かめます。
---

事前に[インストール](/maya_mmd_tools/getting-started/installation)を済ませてください。MMDシェーダーで表示する場合は、ビューポートをDirectX 11にしてから読み込みます。

## モデルをインポートする

![インポートタブのモデルページにあるファイル選択とインポートボタン。図の1がBrowse...、図の2がImport Modelです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-import.png)

1. `MMD > MMD Editor`を開きます。
2. `Import`（インポート）タブの`Model`（モデル）ページを開きます。
3. `Model Import (PMX/PMD)`（モデルインポート (PMX/PMD)）の`File Path`（ファイルパス）横の`Browse...`（参照...）（図の1）をクリックし、PMXまたはPMDファイルを選びます。
4. `Import Model`（モデルをインポート）（図の2）をクリックします。

読み込んだモデルは、MMD Editor上部の`Current Model`（現在のモデル）に選ばれます。以降の編集やモーションの読み込みは、`Current Model`が対象です。モデルにコメント（利用規約など）があると、インポート後にダイアログで表示されます。

PMX・PMDファイルをMayaのウィンドウへドラッグ＆ドロップしても、同じ設定でインポートできます。`Scale`（スケール）や`Use Namespace`（ネームスペースを使用）、`Import Physics`（物理をインポート）などの読み込み設定は、`Model`ページ左側で調整できます。詳しくは[モデルのインポート](/maya_mmd_tools/guides/import-model)を参照してください。

## 表示を確かめる

- MMDに近い見た目で表示するには、ビューポートのパネルメニューで`レンダラ > MMD Render`を選びます。詳しくは[レンダリング](/maya_mmd_tools/guides/rendering)を参照してください。
- 物理演算は読み込み直後はオフです。髪や衣装を動かす場合は、`Physics`（物理演算）タブの`Enable Physics`（物理を有効化）にチェックを入れます。詳しくは[物理](/maya_mmd_tools/guides/physics)を参照してください。

![物理演算タブの物理を有効化チェックボックス](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-physics.png)

Mayaで表示できないテクスチャがあると、インポート後に`Some textures can't be displayed`（表示できないテクスチャがあります）ダイアログが開きます。`Fix all`（すべて修復）をクリックすると、現在のMayaプロジェクトの`sourceimages`フォルダへ英数字名でコピーして貼り直します。元のファイルは変更されません。後から修復する手順は[モデルのインポート](/maya_mmd_tools/guides/import-model)を参照してください。

次は[最初のアニメーションを読み込む](/maya_mmd_tools/getting-started/first-animation)へ進みます。

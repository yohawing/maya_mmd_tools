---
title: モデルのインポート
description: PMX・PMDモデルの読み込み設定、テンプレートからの新規作成、名前変換とテクスチャ修復の手順です。
---

基本的な読み込み手順は[最初のモデルを読み込む](/maya_mmd_tools/getting-started/first-model)を参照してください。

MMD Renderで表示する場合は、読み込み前にViewport 2.0のレンダリングエンジンをDirectX 11へ切り替えます。設定方法は[インストール](/maya_mmd_tools/getting-started/installation)と[レンダリング](/maya_mmd_tools/guides/rendering)にあります。

## インポート設定を選ぶ

`MMD > MMD Editor`の`Import`（インポート）タブにある、`Model`（モデル）ページの左側で設定します。変更した値は保存され、次回以降のインポートやドラッグ＆ドロップにも使われます。

![インポートタブのモデルページ左側の設定。番号は下の表と対応しています](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-settings.png)

| 番号 | 設定 | 内容 |
| --- | --- | --- |
| 1 | `Scale`（スケール） | モデルに掛ける倍率です。 |
| 2 | `Use Namespace`（ネームスペースを使用） | モデルごとにネームスペースを作り、名前の衝突を防ぎます。`Custom namespace`（カスタムnamespace）にチェックを入れると名前を指定でき、空欄なら自動生成されます。 |
| 3 | `New File`（新規ファイル） | 読み込み前に新しいシーンを作ります。 |
| 4 | `Create MMD Control Rig`（MMDコントロールリグを作成） | 読み込み後にコントロールリグを作ります（試験的）。[コントロールリグ](/maya_mmd_tools/guides/control-rig)を参照してください。 |
| 5 | `Separate Meshes by Material`（マテリアルごとにメッシュを分割） | マテリアルごとにメッシュを分けて読み込みます。 |
| 6 | `Auto-resolve textures`（テクスチャを自動修復） | 非ASCII文字を含むテクスチャパスを自動修復します。既定で有効です。 |
| 7 | `Import Physics`（物理をインポート） | PMXの物理データから剛体とジョイントを作ります。既定で有効です。 |

同じモデルを複数読み込むときや、同名ノードがシーンにあるときは、`Use Namespace`を有効にします。モデルにコメント（利用規約など）があれば、読み込み後にダイアログで表示されます。

## テンプレートから新しいモデルを作る

![インポートタブのモデルページにあるNew MMD Modelボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-new-model.png)

1. `Import`タブの`Model`ページで`New MMD Model`（MMDモデルを新規作成）をクリックします。
2. `Template`（テンプレート）で`1ボーン1Cube`または`準標準ボーン`を選びます。
3. `Model Name (JP)`（モデル名 (JP)）と`Model Name (EN)`（モデル名 (EN)）を入力し、`OK`をクリックします。

![New MMD Modelダイアログ。テンプレートと日英のモデル名を指定します](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-create-dialog.png)

作成したモデルは`Current Model`（現在のモデル）に選ばれます。続けて[モデルの編集](/maya_mmd_tools/guides/editing)で編集できます。

## 名前の変換

Mayaのノード名には日本語などを使えないため、ボーン・マテリアル・モーフなどの名前は、読み込み時に辞書で英語名へ変換されます。辞書にない名前は、ハッシュを使った名前になります。元のPMX名は別に保持され、MMD Editorの各タブで`Japanese Name`（日本語名）と`English Name`（英語名）を確認・編集できます。

読み込み後に英語名をまとめて付け直す手順は次のとおりです。

![Translate MMD Namesダイアログで標準名辞書による変換プレビューを表示した画面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-translate-names.png)

1. シーンにMMDモデルが複数ある場合は、Mayaで対象のモデルを選択します（1体だけなら自動で選ばれます）。
2. `MMD > Tools > Translate MMD Names`を選びます。
3. `Dictionary CSV`に辞書CSVを指定します。初期値は同梱の標準名辞書です。
4. `Preview`をクリックして変更内容を確認します。
5. 変更があると`Apply`が有効になります。クリックして反映します。

`Also rename Maya nodes`を有効にすると、アウトライナーのノード名も安全な一意の名前に変わります。適用は1回のアンドゥで元に戻せます。

## 非ASCIIのテクスチャパスを修復する

日本語などを含むパスのテクスチャは、Mayaで表示されないことがあります。`Auto-resolve textures`が有効なら、読み込み時に英数字名でコピーしてマテリアルに貼り直します。元のファイルは変更されません。

自動修復できなかったテクスチャがあると、読み込み後に`Some textures can't be displayed`（表示できないテクスチャがあります）ダイアログが開きます。

![表示できないテクスチャを一覧表示するダイアログ。赤枠がFix allボタンです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-repair-textures.png)

1. 一覧で問題のあるテクスチャと理由を確認します。行を選ぶと完全なパスが表示されます。
2. `Fix all`（すべて修復）をクリックします。各ファイルが現在のMayaプロジェクトの`sourceimages`フォルダへ英数字名でコピーされ、貼り直されます。
3. コピー先を確かめたいときは`Open folder`（フォルダを開く）をクリックします。

読み込み後に改めて修復するときは、MMD Editorで対象モデルを`Current Model`にして`MMD > Repair Texture Paths`を選びます。

> **注意**：モデルフォルダ外のパス、存在しないファイル、対応していない形式のファイルは修復できません。理由は`Problem`（問題）列に表示されます。

## SDEF・QDEFの扱い

PMXのSDEF・QDEFウェイトはBDEF4相当の線形スキンウェイトとして読み込まれ、書き出し時もBDEF4として出力されます。固有の変形は再現されないため、モデルとモーションによっては関節まわりのメッシュが痩せて見えることがあります。

## 制限事項

- PMDはインポートのみに対応しています。書き出しはPMX 2.0のみです。
- 追加UVはメタデータとして保持されますが、MayaのUVセットには反映されません。
- PMX 2.1のフリップモーフ、インパルスモーフ、ソフトボディには対応していません。
- 複雑なリグを持つモデルでは、IKや付与の動作に既知の問題があります。

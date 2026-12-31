---
title: モデルの編集
description: MMD Editorの各タブで、モデル情報、マテリアル、ボーン、モーフ、表示枠を編集する手順です。
---

読み込んだモデルやテンプレートから作ったモデルは、`MMD > MMD Editor`の各タブで編集できます。

## 編集の基本

各タブは、上部の`Current Model`（現在のモデル）で選んだモデルを対象にします。モデルを切り替えたりシーンを変更したりしたら、横の更新ボタンで一覧を更新します。

![MMD Editor上部の現在のモデル選択欄とタブバー](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-current-model.png)

`Material`（材質）、`Bone`（ボーン）、`Morph`（モーフ）、`Display Pane`（表示枠）、`Physics`（物理演算）の各タブは、次の流れで操作します。

1. 左側の一覧で項目を選びます。`Material`、`Bone`、`Morph`、`Physics`では下の検索欄で名前を絞り込めます。
2. 右側で値を変更します。
3. `Apply`（適用）でシーンへ反映します。取り消すときは`Reset`（リセット）をクリックします。

一覧の上のアイコンツールバーで、項目の作成や削除、`Up`（上へ）・`Down`（下へ）での並べ替えができます（ボタン名はツールチップに表示されます）。使える操作はタブによって異なります。

## モデル情報を編集する

`Info`（情報）タブで、`Model Name (JP)`（モデル名 (JP)）（図の1）、`Model Name (EN)`（モデル名 (EN)）（図の2）、`Comment (JP)`（コメント (JP)）（図の3）、`Comment (EN)`（コメント (EN)）（図の4）を編集できます。入力欄からフォーカスを外すと変更が反映されます。

![情報タブのモデル情報入力欄。図の1〜4がモデル名とコメントの日英入力欄です](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-info.png)

## マテリアルを編集する

`Material`タブでは、色、テクスチャ、描画フラグ、エッジを編集できます。一覧で複数を同時に選べます。

![材質タブの一覧と編集欄。図の1がTexture Path、図の2がBrowse...、図の3がApplyです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-material.png)

- `Material List`（マテリアルリスト）上のツールバーで、`Create`（作成）、`Duplicate`（複製）、`Delete`（削除）を使えます。
- `Up`・`Down`で順番を変えられます。順番は描画順や、マテリアルを参照するモーフのインデックスに影響します。
- テクスチャは`Texture Path`（テクスチャパス）（図の1）などの横の`Browse...`（参照...）（図の2）で選び直せます。`Original Texture Path`（元テクスチャパス：右ペインのスクロール下）には、PMXの元のパスが表示されます。
- 反映するときは`Apply`（図の3）をクリックします。

描画に関わる項目の意味は[レンダリング](/maya_mmd_tools/guides/rendering)を参照してください。

## ボーンを編集する

`Bone`タブでは、名前、`Deform Layer`（変形階層）（図の1）、`Transform Control`（変形制御）（図の2）の各種フラグ、IK（図の3の`Enable IK`（IKを有効にする））、付与（図の4の`Rotation Grant`（回転付与）など）、軸固定、ローカル軸を編集できます。IK、付与、軸固定、ローカル軸の詳細設定は、対応するチェックボックスが有効なときに表示されます。変更後は`Apply`（図の5）をクリックします。

![ボーンタブの編集画面。図の1がDeform Layer、図の2がTransform Control、図の3がEnable IK、図の4がRotation Grant、図の5がApplyです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-bone.png)

ボーンの追加・削除や位置（Rest位置）の変更は、Mayaのジョイントを操作してから同期します。

1. モデルのスケルトンでジョイントを追加、削除、または移動します。
2. `Bone`タブのツールバーの更新ボタンをクリックします。
3. `Synchronize MMD Bones`（MMDボーンを同期）ダイアログでシーンとの差分を確認して承認します。

順番を変えるときは、`Up`・`Down`で並べ替えた後に更新ボタンで確定します。選択中のボーンに未適用の変更があると同期できないため、先に`Apply`または`Reset`をクリックします。

## モーフを編集する

`Morph`タブでは、`Japanese Name`（日本語名）（図の1）、`English Name`（英語名）、`Panel`（パネル）（図の2）、`Type`（タイプ）（図の3）を編集できます。`Morph List`（モーフ一覧）上のツールバーの`Create`、`Delete`、`Up`、`Down`で、モーフを追加・削除したり並べ替えたりできます。

![モーフタブの編集画面。図の1がJapanese Name、図の2がPanel、図の3がType、図の4がPreviewです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-morph.png)

`Preview`（プレビュー）（図の4）の`Apply Rate`（適用率）スライダーで、効き方をビューポートで確認できます。`Reset`で選択中のモーフを、`Reset All`（全てリセット）ですべてのモーフを0に戻します。

材質モーフは、一時的な作業用マテリアルで見た目を確認しながら編集します。

1. 材質モーフを選び、ドロップダウンで編集対象を選びます。
2. `Create Work Material`（作業マテリアル作成）をクリックします。
3. 作業用マテリアルの値を調整します。
4. `Apply Work Material`（作業マテリアル適用）でモーフに反映します。
5. 不要になったら`Clear Work Material`（作業マテリアル解除）をクリックします。解除しても、反映済みの値は変わりません。

> **注意**：頂点モーフを作成するには、モデルにメッシュが1つ以上必要です。PMX 2.1のフリップモーフとインパルスモーフは作成できません。

## 表示枠を編集する

`Display Pane`タブでは、表示枠と所属要素を編集できます。

![表示枠タブの編集画面。図の1がFrame Properties、図の2がContained Bones / Morphs、図の3がApplyです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/editing-display-pane.png)

1. 左側の`Display Frames`（表示枠）一覧で表示枠を選びます。ツールバーの`Add Frame`（枠を追加）・`Delete Frame`（枠を削除）で増減でき、`Up`・`Down`で並べ替えられます。
2. `Frame Properties`（表示枠の設定）（図の1）で`Japanese Name`、`English Name`、`Special frame (Root / Facial)`（特殊枠（Root／表情））を設定します。
3. `Contained Bones / Morphs`（所属ボーン／モーフ）（図の2）の`Add Element`（要素を追加）でボーンまたはモーフを追加します。不要な項目は`Delete Item`（項目を削除）で外します。
4. `Apply`（図の3）をクリックします。

表情枠にはモーフのみ追加できます。

## 剛体とジョイントを編集する

`Physics`タブで値を編集します。手順は[物理](/maya_mmd_tools/guides/physics)を参照してください。

## 制限事項

- `Bone`タブからボーンを直接作成できません。追加・削除や位置の変更はMayaのジョイントを操作して同期します。
- 剛体とジョイントの作成、複製、削除には対応していません。
- UVモーフと追加UVモーフはメタデータとして保持されますが、MayaのUVセットには反映されません。

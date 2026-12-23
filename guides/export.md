---
title: エクスポート
description: MayaのシーンからPMXモデル、VMDモーション、VPDポーズ、カメラ・ライトのVMDを書き出す手順です。
---

MayaのシーンからPMXモデル、VMDモーション、VPDポーズ、カメラ・ライトのVMDを書き出します。書き出しはすべて`MMD > MMD Editor`の`Export`（エクスポート）タブから操作します。

> **注意**：エクスポートは試験的な機能です。書き出したファイルは、MMDやPMX Editorで内容を確認してから使用してください。

書き出されるのは、書き出した時点のMayaのシーンの状態です。読み込んだ元のVMDのキーがそのまま保持されるわけではありません。

## PMXモデルを書き出す

![エクスポートタブのモデルページにある保存先指定と書き出しボタン。図の1がBrowse...、図の2がExport Modelです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-model.png)

1. `MMD > MMD Editor`を開き、上部の`Current Model`（現在のモデル）で書き出すモデルを選びます。
2. `Export`（エクスポート）タブを開き、`Model`（モデル）ページを表示します。
3. `File Path`（ファイルパス）の横の`Browse...`（参照...）（図の1）で保存先を指定します。
4. `Export Model`（モデルを書き出す）（図の2）をクリックします。

## VMDモーションを書き出す

![エクスポートタブのアニメーションページ。図の1がFormat、図の2がUse frame range、図の3がBrowse...、図の4がExport Animationです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-animation.png)

1. `Current Model`（現在のモデル）で書き出すモデルを選びます。
2. `Export`（エクスポート）タブの`Animation`（アニメーション）ページを開き、`Format`（フォーマット）（図の1）で`VMD`を選びます。
3. 一部の範囲だけを書き出す場合は、`Use frame range`（フレーム範囲を使用）（図の2）にチェックを入れて`Start`（開始）と`End`（終了）を指定します。
4. `File Path`（ファイルパス）の横の`Browse...`（参照...）（図の3）で保存先を指定し、`Export Animation`（アニメーションを書き出し）（図の4）をクリックします。

VMDは、現在のタイムラインをベイクして書き出します。フレーム範囲を指定した場合は、その範囲だけが書き出されます。

## VPDポーズを書き出す

1. `Current Model`（現在のモデル）で書き出すモデルを選び、タイムラインを書き出したいフレームに合わせます。
2. `Animation`（アニメーション）ページの`Format`（フォーマット）で`VPD`を選びます。
3. `File Path`（ファイルパス）で保存先を指定し、`Export Pose`（ポーズを書き出し）をクリックします。

現在のフレームで評価されたモデルのポーズが書き出されます。

## カメラとライトを書き出す

カメラのVMDは、モデルを選んでいなくても書き出せます。シーンにMMDカメラがある場合はそのカメラを、ない場合はMayaで選択しているカメラ1つを書き出します。

![エクスポートタブのカメラページ。図の1がExport Strategy、図の2がLight、図の3がBrowse...、図の4がExport Cameraです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-camera.png)

1. `Export`（エクスポート）タブの`Camera`（カメラ）ページを開きます。
2. `Export Strategy`（書き出し方法）（図の1）を選びます。

    | 書き出し方法 | 内容 |
    | --- | --- |
    | `Bake Timeline` | タイムラインをベイクして書き出します。`Use frame range`（フレーム範囲を使用）で範囲を指定できます。 |
    | `Preserve Keys` | カメラのキーを保ったまま書き出します。フレーム範囲は指定できません。 |

3. ライトのモーションも書き出す場合は、`Light`（ライト）（図の2）にチェックを入れます。
4. `File Path`（ファイルパス）の横の`Browse...`（参照...）（図の3）で保存先を指定し、`Export Camera`（カメラを書き出し）（図の4）をクリックします。

## 書き出し前の検証を確認する

書き出しの前にデータの検証が走り、状態表示と検証結果が`Export`（エクスポート）タブの右側に表示されます（初期状態は`Editing`（編集中））。検証結果の下にある`Copy`ボタンで内容をコピーできます。

![エクスポートタブの状態表示と検証結果欄](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-validation.png)

- エラーがある場合は書き出されず、状態が`Blocked`（ブロック済み）になります。検証結果を確認し、原因を修正してから再実行します。
- 警告だけの場合は確認ダイアログが表示されます。内容を確認して書き出すときは`Export Anyway`を、中止するときは`Cancel`をクリックします。

## 制限事項

- PMDの書き出しには対応していません。PMX 2.0として書き出します。
- SDEF・QDEFのウェイトは、BDEF4として書き出されます。
- VMDのセルフシャドウのモーション書き出しには対応していません。
- PMX 2.1のフリップモーフ、インパルスモーフ、ソフトボディを含むデータは書き出せません。

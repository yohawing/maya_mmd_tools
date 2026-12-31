---
title: エクスポート
description: MayaのシーンからPMXモデル、VMDモーション、VPDポーズ、カメラ・ライトのVMDを書き出す手順です。
---

PMXモデル、VMDモーション、VPDポーズ、カメラ・ライトのVMDは、すべて`MMD > MMD Editor`の`Export`（エクスポート）タブから書き出します。

> **注意**：エクスポートは試験的な機能です。書き出したファイルは、MMDやPMX Editorで確認してから使ってください。

Mayaのシーンの現在の状態を書き出します。読み込んだ元のVMDのキーはそのまま保持されません。

## PMXモデルを書き出す

![エクスポートタブのモデルページにある保存先指定と書き出しボタン。図の1がBrowse...、図の2がExport Modelです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-model.png)

1. `MMD > MMD Editor`を開き、上部の`Current Model`（現在のモデル）で書き出すモデルを選びます。
2. `Export`タブの`Model`（モデル）ページを開きます。
3. `File Path`（ファイルパス）の横の`Browse...`（参照...）（図の1）で保存先を指定します。
4. `Export Model`（モデルを書き出す）（図の2）をクリックします。

## VMDモーションを書き出す

![エクスポートタブのアニメーションページ。図の1がFormat、図の2がUse frame range、図の3がBrowse...、図の4がExport Animationです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-animation.png)

1. `Current Model`で書き出すモデルを選びます。
2. `Export`タブの`Animation`（アニメーション）ページを開き、`Format`（フォーマット）（図の1）で`VMD`を選びます。
3. 一部の範囲だけ書き出す場合は、`Use frame range`（フレーム範囲を使用）（図の2）にチェックを入れ、`Start`（開始）と`End`（終了）を指定します。
4. `File Path`の横の`Browse...`（図の3）で保存先を指定し、`Export Animation`（アニメーションを書き出し）（図の4）をクリックします。

現在のタイムライン（または指定した範囲）をベイクして書き出します。

## VPDポーズを書き出す

1. `Current Model`で書き出すモデルを選び、タイムラインを書き出したいフレームに合わせます。
2. `Animation`ページの`Format`で`VPD`を選びます。
3. `File Path`で保存先を指定し、`Export Pose`（ポーズを書き出し）をクリックします。

現在のフレームで評価されたモデルのポーズを書き出します。

## カメラとライトを書き出す

カメラのVMDは、モデルを選んでいなくても書き出せます。シーンにMMDカメラがあればそのカメラを、なければMayaで選択中のカメラ1つを書き出します。

![エクスポートタブのカメラページ。図の1がExport Strategy、図の2がLight、図の3がBrowse...、図の4がExport Cameraです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-camera.png)

1. `Export`タブの`Camera`（カメラ）ページを開きます。
2. `Export Strategy`（書き出し方法）（図の1）を選びます。

    | 書き出し方法 | 内容 |
    | --- | --- |
    | `Bake Timeline` | タイムラインをベイクします。`Use frame range`で範囲を指定できます。 |
    | `Preserve Keys` | カメラのキーを保ったまま書き出します。範囲は指定できません。 |

3. ライトのモーションも書き出す場合は、`Light`（ライト）（図の2）にチェックを入れます。
4. `File Path`の横の`Browse...`（図の3）で保存先を指定し、`Export Camera`（カメラを書き出し）（図の4）をクリックします。

## 書き出し前の検証を確認する

書き出し前にデータを検証し、状態と検証結果を`Export`タブの右側に表示します（初期状態は`Editing`（編集中））。検証結果は下の`Copy`ボタンでコピーできます。

![エクスポートタブの状態表示と検証結果欄](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-validation.png)

- エラーがあると書き出されず、状態が`Blocked`（ブロック済み）になります。原因を修正してから再実行します。
- 警告だけの場合は確認ダイアログが表示されます。内容を確認し、書き出すときは`Export Anyway`、中止するときは`Cancel`をクリックします。

## 制限事項

- PMDの書き出しには対応していません。PMX 2.0として書き出します。
- SDEF・QDEFのウェイトは、BDEF4として書き出されます。
- VMDのセルフシャドウのモーションは書き出せません。
- VMDは骨とモーフの名前をCP932（Shift_JIS系の文字コード）で保存します。簡体字などCP932にない文字を含む名前の動きは書き出されず、その名前が警告に表示されます。CP932で表せる名前に変えると書き出せます。
- 書き出したVMDを読み直したときや、シーンを保存して開き直したときに、足や髪などIKで動く骨の角度が数度変わるフレームがあります。IKの計算は、姿勢によってはごくわずかな入力の違いで結果が変わるためです。キーは失われません。IKを使わない骨の動きは、VMDの曲線の精度（位置0.001、角度0.1度）で一致します。
- PMX 2.1のフリップモーフ、インパルスモーフ、ソフトボディを含むデータは書き出せません。

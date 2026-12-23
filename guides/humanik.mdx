---
title: HumanIK
description: MayaのHumanIKを使って、MMDモデルへモーションをリターゲットする手順です。
---

MayaのHumanIKを使い、あるMMDモデルのモーションを体格の違う別のMMDモデルへリターゲットします。操作は、`MMD > HumanIK (Experimental)`で開く`HumanIK (Experimental)`ウィンドウで行います。

> **注意**：HumanIKによるリターゲットは試験的な機能です。主に読み込んだMMDモデル同士のリターゲットを前提にしています。作業前にシーンを保存してください。

以下では、モーションを持つモデルを「ソース」、モーションを移す先のモデルを「ターゲット」と呼びます。

## モデルをセットアップする

ソースとターゲットのモデルを、HumanIK用にセットアップします。

![HumanIK (Experimental)ウィンドウのSet Up Selected Modelボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-setup.png)

1. ソースのモデルとVMDモーションを読み込み、続けてターゲットのモデルを読み込みます。
2. `MMD > HumanIK (Experimental)`を選びます。
3. Mayaでソースのモデルを選択し、`Set Up Selected Model`（選択モデルをセットアップ）をクリックします。
4. ターゲットのモデルも同じ手順でセットアップします。

セットアップしたモデルは、`Character`（キャラクタ）と`SOURCE`の一覧に表示されます。

## モーションをプレビューする

![HumanIK (Experimental)ウィンドウのSOURCE選択欄](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-preview.png)

1. `Character`（キャラクタ）でターゲットのモデルを選びます。
2. `SOURCE`でソースのモデルを選びます。

ソースとターゲットが接続され、タイムラインを再生するとターゲットがソースのモーションで動きます。`SOURCE`で`(none)`（(なし)）を選ぶと接続を外します。

`SOURCE`には、シーン内で既にキャラクター定義されたHumanIKキャラクターも指定できます。

## モーションをベイクする

プレビューで確認したモーションを、ターゲットのキーとして残します。

![HumanIK (Experimental)ウィンドウのベイク設定。図の1がStart、図の2がBake to Control Rig、図の3がBake to MMD Rig、図の4がExecute Bakeです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-bake.png)

1. `Bake`（ベイク）セクションで、`Start`（開始）（図の1）と`End`（終了）にベイクするフレーム範囲を指定します（閉じている場合は`Bake`をクリックして開きます）。
2. ベイク先を選びます。

    | 番号 | ベイク先 | 内容 |
    | --- | --- | --- |
    | 2 | `Bake to Control Rig`（コントロールリグへベイク） | HumanIKのコントロールリグへキーを打ちます。事前に`Create Control Rig`（コントロールリグ作成）で作成しておきます。ベイク後も`Restore MMD Rig`（MMDリグを復元）まで編集できます。 |
    | 3 | `Bake to MMD Rig`（MMDリグへベイク） | ターゲットのMMDボーンへキーを打ちます（既定）。足IKも含めてベイクされ、完了後にプレビューが終了します。 |

3. `Execute Bake`（ベイクを実行）（図の4）をクリックします。

MMDリグへベイクしたモーションは、[エクスポート](/maya_mmd_tools/guides/export)の手順でVMDとして書き出せます。

## MMDリグを復元する

![HumanIK (Experimental)ウィンドウのRestore MMD Rigボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-restore.png)

HumanIKでの作業が終わったら、`Restore MMD Rig`（MMDリグを復元）をクリックします。HumanIKのコントロールリグやターゲットのプレビューが終了し、一時的に外していたMMDの足IK、付与、制約の接続が元に戻ります。HumanIKのキャラクター定義は残ります。

> **注意**：HumanIKが使用しているノードを、アウトライナーなどから直接削除しないでください。状態の解除は必ず`Restore MMD Rig`を使います。

## 制限事項

- ターゲット（`Character`（キャラクタ））としてセットアップできるのは、読み込んだMMDモデルです。
- セットアップ時のTポーズ調整で、モデルによっては腕の角度などにわずかなずれが残る場合があります（警告が出ても処理は続行されます）。
- ターゲットのプレビューやHumanIKのコントロールリグが有効なモデルには、VMDを読み込めません。読み込む場合は、先に`Restore MMD Rig`（MMDリグを復元）を実行します。
- HumanIKとMMDコントロールリグは、同じモデルを同時に編集できません。

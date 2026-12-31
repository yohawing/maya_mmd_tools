---
title: HumanIK
description: MayaのHumanIKを使って、MMDモデルへモーションをリターゲットする手順です。
---

MayaのHumanIKで、MMDモデルのモーションを体格の違う別のMMDモデルへリターゲットします。`MMD > HumanIK (Experimental)`で開く`HumanIK (Experimental)`ウィンドウで操作します。

> **注意**：試験的な機能です。主に読み込んだMMDモデル同士のリターゲットを前提にしています。作業前にシーンを保存してください。

モーションを持つモデルを「ソース」、移す先のモデルを「ターゲット」と呼びます。

## モデルをセットアップする

![HumanIK (Experimental)ウィンドウのSet Up Selected Modelボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-setup.png)

1. ソースとVMDモーションを読み込み、続けてターゲットを読み込みます。
2. `MMD > HumanIK (Experimental)`を選びます。
3. Mayaでソースを選択し、`Set Up Selected Model`（選択モデルをセットアップ）をクリックします。
4. ターゲットも同じ手順でセットアップします。

セットアップしたモデルは、`Character`（キャラクタ）と`SOURCE`の一覧に表示されます。

## モーションをプレビューする

![HumanIK (Experimental)ウィンドウのSOURCE選択欄](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-preview.png)

1. `Character`でターゲットを選びます。
2. `SOURCE`でソースを選びます。

タイムラインを再生すると、ターゲットがソースのモーションで動きます。`SOURCE`で`(none)`（(なし)）を選ぶと接続が外れます。

`SOURCE`には、シーン内でキャラクター定義されたHumanIKキャラクターも指定できます。

## モーションをベイクする

![HumanIK (Experimental)ウィンドウのベイク設定。図の1がStart、図の2がBake to Control Rig、図の3がBake to MMD Rig、図の4がExecute Bakeです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-bake.png)

1. `Bake`（ベイク）セクションで、`Start`（開始）（図の1）と`End`（終了）にフレーム範囲を指定します（閉じていれば`Bake`をクリックして開きます）。
2. ベイク先を選びます。

    | 番号 | ベイク先 | 内容 |
    | --- | --- | --- |
    | 2 | `Bake to Control Rig`（コントロールリグへベイク） | HumanIKのコントロールリグへキーを打ちます。事前に`Create Control Rig`（コントロールリグ作成）で作成します。ベイク後も`Restore MMD Rig`（MMDリグを復元）まで編集できます。 |
    | 3 | `Bake to MMD Rig`（MMDリグへベイク） | ターゲットのMMDボーンへキーを打ちます（既定）。足IKも含み、完了後にプレビューが終了します。 |

3. `Execute Bake`（ベイクを実行）（図の4）をクリックします。

MMDリグへベイクしたモーションは、[エクスポート](/maya_mmd_tools/guides/export)の手順でVMDとして書き出せます。

## MMDリグを復元する

![HumanIK (Experimental)ウィンドウのRestore MMD Rigボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-restore.png)

作業が終わったら、`Restore MMD Rig`をクリックします。HumanIKのコントロールリグやプレビューが終了し、外れていたMMDの足IK、付与、制約が元に戻ります。HumanIKのキャラクター定義は残ります。

> **注意**：HumanIKが使うノードを、アウトライナーなどから直接削除しないでください。解除には必ず`Restore MMD Rig`を使います。

## 制限事項

- ターゲット（`Character`）としてセットアップできるのは、読み込んだMMDモデルです。
- セットアップ時のTポーズ調整で、モデルによっては腕の角度などにわずかなずれが残ることがあります（警告が出ても処理は続きます）。
- ターゲットのプレビューやHumanIKのコントロールリグが有効なモデルには、VMDを読み込めません。読み込むには、先に`Restore MMD Rig`を実行します。
- HumanIKとMMDコントロールリグは、同じモデルを同時に編集できません。

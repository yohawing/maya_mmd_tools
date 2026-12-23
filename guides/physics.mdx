---
title: 物理
description: PMXの剛体・ジョイントをBulletで動かし、リアルタイム再生・コライダー確認・値編集・ベイクを行います。
---

PMXモデルの剛体とジョイントをBulletで計算し、髪や衣装を動かします。タイムラインに合わせて計算するリアルタイム再生と、結果をキーとして残すベイクの2通りで使えます。

> **注意**：物理演算はパフォーマンスや品質に既知の問題があり、精度はまだ限定的です。モデルやモーションによっては、MMDと同じ揺れにならない場合があります。

## 剛体とジョイントを読み込む

`Import`（インポート）タブの`Import Physics`（物理をインポート）が有効な状態でPMXを読み込むと、剛体とジョイントが作成されます。この設定は既定で有効です。物理が不要なモデルでは、読み込む前にチェックを外します。

![インポートタブのモデルページにあるImport Physicsチェックボックス](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-import-option.png)

読み込んだ直後の物理演算はオフです。

## リアルタイムで再生する

![物理演算タブのEnable Physicsチェックボックス](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-enable.png)

1. `MMD > MMD Editor`を開き、`Current Model`（現在のモデル）で対象モデルを選びます。
2. `Physics`（物理演算）タブを開きます。
3. `Enable Physics`（物理を有効化）にチェックを入れます。
4. タイムラインを再生します。

チェックを外すと物理演算が止まります。`Enable Physics`は、物理データを持つモデルを選んでいるときだけ使えます。

> **注意**：物理のオン／オフは、同じ物理ワールドを共有している他のモデルにも影響します。

物理演算は直前の状態から計算を進めるため、タイムラインを逆方向に動かしたり、大きく離れたフレームへ移動したりすると、シミュレーションがリセットされます。結果を確認するときは、開始フレームから通して再生します。

## コライダーを確認する

`Physics`（物理演算）タブの`Show Colliders`（コライダーを表示）にチェックを入れると、剛体の形状がビューポートに表示されます。髪や衣装が体にめり込む場合は、コライダーの大きさや位置を確認します。

![物理演算タブのShow Collidersチェックボックス](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-show-colliders.png)

## 剛体とジョイントの値を編集する

`Physics`（物理演算）タブでは、PMX Editorに倣った項目で剛体とジョイントの値を編集できます。

![物理演算タブの剛体一覧と剛体の値。図の1がShape、図の2がPhysics Mode、図の3がRelated Bone、図の4がCollision Group、図の5がNon-collision Groups、図の6がMassです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-rigid-body-values.png)

1. 左側の`Rigid Bodies`（剛体）または`Joints`（ジョイント）タブで項目を選びます。下の`Search rigid bodies...`（剛体を検索...）や`Search joints...`（ジョイントを検索...）で名前を絞り込めます。
2. 右側のフォームで値を変更します。
3. 右ペイン下部の`Apply`（適用）をクリックしてシーンへ反映します。変更を取り消す場合は`Reset`（リセット）をクリックします。

剛体では`Shape`（形状）（図の1）、`Physics Mode`（物理モード）（図の2：`Bone`（ボーン追従）・`Physics`（物理演算）・`Physics + Bone`（物理演算 + ボーン））、`Related Bone`（関連ボーン）（図の3）、`Collision Group`（衝突グループ）（図の4）、`Non-collision Groups`（非衝突グループ）（図の5）、`Mass`（質量）（図の6）、`Linear Damping`（移動減衰）、`Angular Damping`（回転減衰）、`Restitution`（反発力）、`Friction`（摩擦力）などを編集できます。ジョイントでは`Joint Type`（ジョイント種別）、接続する`Rigid Body A`（剛体 A）・`Rigid Body B`（剛体 B）、移動・回転の上下限、ばねの値を編集できます。

![物理演算タブのジョイント一覧とジョイントの値。図の1がJoint Type、図の2がRigid Body A、図の3がRigid Body Bです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-joint-values.png)

適用した変更はMayaのアンドゥで元に戻せます。

## 物理をベイクする

物理演算の結果をキーとして残したい場合は、VMDの読み込み時にベイクします。

![アニメーションページのベイク設定とインポートボタン。図の1がBake Motion、図の2がBake Physics、図の3がImport Animationです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-bake.png)

1. `Import`（インポート）タブの`Animation`（アニメーション）ページを開きます。
2. `Bake Motion`（モーションをベイク）（図の1）と`Bake Physics`（物理をベイク）（図の2）にチェックを入れます。
3. VMDを選び、`Import Animation`（アニメーションをインポート）（図の3）をクリックします。

ベイクしたキーは通常のアニメーションとして再生できるため、再生のたびに物理演算を計算する必要がありません。

コントロールリグを使っている場合は、[物理で動くボーンを手付けする](/maya_mmd_tools/guides/control-rig#物理で動くボーンを手付けする)の手順で、髪やスカートの動きをコントローラーのキーに変換できます。

## 制限事項

- リアルタイム再生で対応しているジョイント種別は、バネ付き6DOF（Spring 6DOF）のみです。
- 剛体とジョイントの作成、複製、削除には対応していません。
- 物理演算の結果のキャッシュには対応していません。
- PMX 2.1のソフトボディには対応していません。
- 衣装と体の衝突は、すべてのモデルとモーションでめり込みがないことを保証するものではありません。

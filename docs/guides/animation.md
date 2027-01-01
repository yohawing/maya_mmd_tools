---
title: アニメーション
description: VMDモーション・VPDポーズ・カメラ・ライトの読み込みと、Animator Toolsetでのポーズ調整の手順です。
---

VMDモーションやVPDポーズを読み込む手順と、Animator Toolsetでポーズを調整する手順です。最小手順は[最初のアニメーションを読み込む](/getting-started/first-animation)を参照してください。

## 通常のVMD読み込み先

| VMDの内容 | 読み込み先 |
| --- | --- |
| ボーン・モーフ・IKオン／オフ | MMD Editor上部の`Current Model`（現在のモデル）で選んだモデル |
| カメラ | シーンの`mmd_camera`（なければ作成） |
| ライト | `mmd_light`コントローラー |

カメラやライトだけのVMDは、モデルを選んでいなくても読み込めます。

## VMDを読み込む

![インポートタブのアニメーションページ右側。図の1がBrowse...、図の2がImport Animation、図の3がFile Historyです](../assets/screenshots/ui/animation-vmd-import.png)

1. `MMD > MMD Editor`を開き、上部の`Current Model`で対象モデルを選びます。
2. `Import`（インポート）タブの`Animation`（アニメーション）ページを開きます。
3. `VMD File`（VMDファイル）横の`Browse...`（参照...）（図の1）でVMDファイルを選びます。
4. 左側の設定を確認し、`Import Animation`（アニメーションをインポート）（図の2）をクリックします。

VMDファイルをMayaのウィンドウへドラッグ＆ドロップしても読み込めます。適用先は、同時にドロップしたPMX・PMDモデル、Mayaで選択中のMMDモデル、シーンに1体だけのMMDモデルの順で決まります。モデルが複数あってどれも選択していないときは警告が出て読み込まれません。ただし、Time Editorのクリップで動いているモデルがシーンにあるときは、確認ダイアログで対象を選べます。

`File History`（ファイル履歴）（図の3）の項目をダブルクリックすると、そのパスが入力欄に入ります。

## 読み込み設定を選ぶ

![インポートタブのアニメーションページ左側の設定。番号は下の表と対応しています](../assets/screenshots/ui/animation-import-settings.png)

| 番号 | 設定 | 内容 |
| --- | --- | --- |
| 1 | `Frame Rate`（フレームレート） | 24・30・60fpsから選びます（MMDの標準は30fps）。 |
| — | `Use Animation Layers`（アニメーションレイヤーを使う） | モーションをアニメーションレイヤーに読み込みます。既定で有効です。 |
| 2 | `Bake Motion`（モーションをベイク） | 全フレームをキーフレームにベイクします。IKや付与のリグは作りません。 |
| 3 | `Bake Physics`（物理をベイク） | 物理演算の結果もキーにベイクします。`Bake Motion`が有効なときに使えます。詳しくは[物理](/guides/physics)を参照してください。 |
| 4 | `Reduce Bake Keys`（ベイクキーを削減） | ベイクしたキーを許容誤差の範囲で間引きます。`Bake Motion`が有効なときに使えます。 |
| — | `Reduce Quality`（削減品質） | 削減の強さです（1.0が最高精度、0.0が最大削減）。`Bake Motion`と`Reduce Bake Keys`が有効なときに表示されます。 |
| 5 | `Clear Existing Motion`（既存モーションをクリア） | 読み込み前に、対象モデルの既存のVMDキーと、`VMD_Motion`・`VMD_Motion1`などのVMD用レイヤーをすべて削除します。 |

![Bake Motionを有効にするとBake PhysicsとReduce Bake Keysが選べるようになり、Reduce Bake Keysを有効にするとReduce Qualityが表示される操作の様子](../assets/screenshots/ui/animation-bake-options.gif)

`Bake Motion`を無効にすると、IKや付与をMayaのリグとして再現し、その入力へキーを打ちます。複雑なモーションでは、`Bake Motion`を有効にした方が元のMMDの動きに近くなります。

同じモデルに別のVMDを読み込み直すときは、`Clear Existing Motion`を有効にすると前のモーションと混ざりません。

## VMDをTime Editorのクリップとして読み込む

v0.9.0以降の機能です。複数のモーションをつなげたり、体の動きに表情を重ねたりできます。

モデルを動かす場合は、先に[モデルを読み込みます](/guides/import-model)。

1. `MMD > Tools > Time Editor > Import VMD as Clip...`でVMDファイルを選びます。
2. モデル用のモーションなら、`Target`で対象モデルを選び、`Import`をクリックします。カメラのみのVMDは自動でMMDカメラへ読み込まれます。
3. 表情を追加するときは、モーフのみのVMDを同じ手順で読み込みます。体のクリップと並行して再生されます。

![Time Editor Clipダイアログ。対象モデルを選んでImportをクリックします](../assets/screenshots/ui/animation-time-editor-clip.png)

同じボーンを動かすVMDを続けて読み込むと、前のクリップの末尾に次のクリップが付きます。ライトの動きはクリップに含まれません。

### 既存のキーをクリップへ変換する

アニメーションレイヤーにある動きは変換できません。変換したいVMDは、既定で有効な`Use Animation Layers`を無効にして読み込んでおきます。

1. `MMD > Tools > Time Editor > Convert Animation to Clip`を選びます。
2. `Target`で対象モデルまたは`MMD Camera`を選びます。
3. `Convert`をクリックします。

変換すると、対象のキーはクリップに移ってTime Editorに表示されます。

### クリップで動いているモデルへVMDを追加する

クリップで動いているモデルやMMDカメラがシーンにあるとき、`Import Animation`やドラッグ＆ドロップでVMDを読み込むと、確認ダイアログ（`Time Editor is active`／`Time Editorを使用中です`）が開きます。

![Time Editorで動いているモデルへVMDを読み込むときの確認ダイアログ](../assets/screenshots/ui/animation-time-editor-prompt.png)

- クリップで動いているモデルや`MMD Camera`を対象（`Target`）で選び、`Add as Clip`（クリップとして追加）をクリックすると、新しいクリップとして追加されます。
- モデルが複数あるときは、対象を通常のモデルへ切り替えて`Import Normally`（通常読み込み）を選ぶこともできます。
- 対象が1つだけのときは、`Automatically add clips when there is only one target`（次回から対象が1つのときは自動でクリップとして追加）にチェックを入れると、次回からダイアログなしでクリップとして追加されます。

### クリップを追加できないとき

アニメーションレイヤーで動いているモデルには、クリップを追加できません。元のシーンを残したまま別のシーンにモデルを読み込み、`Import VMD as Clip...`からVMDを追加します。

スクリプトなどからの通常読み込みは、クリップで動いているモデルやMMDカメラには使えません。メニューの`Import VMD as Clip...`またはUIから読み込みます。

## IKのオン／オフ

VMDのIKオン／オフ切り替えも読み込まれます。`Bake Motion`が有効なときは切り替えを反映した姿勢がキーになり、無効なときは`mmdCcdIk.enabled`にキーが打たれます。

## カメラとライト

カメラのVMDを読み込んだら、ビューポートの表示カメラを`mmd_camera`へ切り替えると動きを確認できます。カメラの動きを手付けで作るときは、`Animation`ページの`Create MMD Camera`（MMDカメラを作成）をクリックします。MMDカメラがなければ作成され、既にあればそのコントローラーが選択されます。

![アニメーションページにあるCreate MMD Cameraボタン](../assets/screenshots/ui/animation-create-camera.png)

ライトのVMDは`mmd_light`コントローラーを動かします。MMD Renderのセルフシャドウ設定も`mmd_light`に保存されます。詳しくは[レンダリング](/guides/rendering)を参照してください。

## VPDポーズを適用する

1. 対象のMMDモデルをMayaで選択します（シーンに1体だけなら未選択でも適用されます）。
2. キーを打ちたいフレームにタイムラインを合わせます。
3. VPDファイルをMayaのウィンドウへドラッグ＆ドロップします。

現在のフレームにポーズが適用され、キーが打たれます。動きのあるモデルでは、ほかのフレームの動きは変わりません。モデルが複数あってどれも選択していないときは、警告が出て適用されません。

## ポーズを手で調整する

`MMD > Animator Toolset`では、`Body`・`Finger`・`Morph`・`Display`タブのピッカーからボーンやモーフを選び、ポーズや表情を調整できます。表示の切り替え、複数選択、モーフの同時編集やキー打ち、ポーズのリセットやミラーなどの手順は[アニメーターツールセット](/guides/animator-toolset)を参照してください。

## 制限事項

- 基本的なMMDリグに対応していますが、複雑なギミックを持つモデルには未対応です。
- UVモーフのアニメーションは未検証です。
- 材質モーフは、通常のビューポート表示では色と不透明度を近似して表示します。
- HumanIKのターゲットプレビューやHumanIKのコントロールリグが有効なモデルには、VMDを読み込めません。先に[HumanIK](/guides/humanik)で`Restore MMD Rig`（MMDリグを復元）してください。
- MMDコントロールリグで動いているモデルには、VPDポーズを適用できません。先にMMDリグへベイクするか、MMDリグを復元してください。
- UIからの読み込みで`Create MMD Control Rig`（MMDコントロールリグを作成）と`Bake Motion`を両方有効にすると、`Bake Motion`が優先され、コントロールリグには読み込まれません。

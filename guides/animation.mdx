---
title: アニメーション
description: VMDモーション・VPDポーズ・カメラ・ライトの読み込みと、Animator Toolsetでのポーズ調整の手順です。
---

VMDモーションとVPDポーズを読み込み、モデルやカメラ、ライトへ適用します。Animator Toolsetを使ったポーズの調整方法もまとめています。最小手順は[最初のアニメーションを読み込む](/maya_mmd_tools/getting-started/first-animation)を参照してください。

## 通常のVMD読み込み先

VMDに含まれるデータの種類によって、読み込み先が変わります。

| VMDの内容 | 読み込み先 |
| --- | --- |
| ボーン・モーフ・IKオン／オフ | MMD Editor上部の`Current Model`（現在のモデル）で選んでいるモデル |
| カメラ | シーンの`mmd_camera`（ない場合は作成） |
| ライト | `mmd_light`コントローラー |

カメラやライトだけのVMDは、モデルを選んでいなくても読み込めます。ボーンやモーフを含むVMDを読み込むときは、事前に`Current Model`で対象モデルを選びます。

## VMDを読み込む

![インポートタブのアニメーションページ右側。図の1がBrowse...、図の2がImport Animation、図の3がFile Historyです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-vmd-import.png)

1. `MMD > MMD Editor`を開き、上部の`Current Model`（現在のモデル）で対象モデルを選びます。
2. `Import`（インポート）タブを開き、`Animation`（アニメーション）ページを表示します。
3. `VMD File`（VMDファイル）の横の`Browse...`（参照...）（図の1）でVMDファイルを選びます。
4. 左側の設定を確認し、`Import Animation`（アニメーションをインポート）（図の2）をクリックします。

VMDファイルをMayaのウィンドウへドラッグ＆ドロップしても読み込めます。適用先は、同時にドロップしたPMX・PMDモデル、Mayaで選択中のMMDモデル、シーンに1体だけあるMMDモデルの順で決まります。モデルが複数あってどれも選択していない場合は警告が表示されて読み込まれませんが、シーン内にTime Editorのクリップで動いているモデルがある場合は確認ダイアログで対象を選べます。

インポート履歴は`File History`（ファイル履歴）（図の3）に表示されます。項目をダブルクリックすると、そのパスが入力欄に入ります。

## 読み込み設定を選ぶ

`Animation`（アニメーション）ページ左側の設定は次のとおりです。

![インポートタブのアニメーションページ左側の設定。番号は下の表と対応しています](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-import-settings.png)

| 番号 | 設定 | 内容 |
| --- | --- | --- |
| 1 | `Frame Rate`（フレームレート） | VMDを読み込むときのフレームレートです。24・30・60から選びます。MMDは30fpsが標準です。 |
| 2 | `Bake Motion`（モーションをベイク） | 全フレームをベイクしてキーフレームに変換します。IKや付与のリグは作成されません。 |
| 3 | `Bake Physics`（物理をベイク） | 物理演算の結果もキーとしてベイクします。`Bake Motion`が有効なときに使えます。詳しくは[物理](/maya_mmd_tools/guides/physics)を参照してください。 |
| 4 | `Reduce Bake Keys`（ベイクキーを削減） | ベイクしたキーを許容誤差の範囲で間引きます。`Bake Motion`が有効なときに使えます。 |
| — | `Reduce Quality`（削減品質） | `Reduce Bake Keys`の強さです。1.0が最高精度、0.0が最大削減です。`Bake Motion`と`Reduce Bake Keys`が有効なときに表示されます。 |
| 5 | `Clear Existing Motion`（既存モーションをクリア） | 読み込む前に、対象モデルの既存のVMDキーと`VMD_Motion`レイヤーを削除します。 |

`Bake Motion`を有効にすると`Bake Physics`と`Reduce Bake Keys`が選べるようになり、`Reduce Bake Keys`も有効にすると`Reduce Quality`のスライダーが表示されます。

![Bake Motionを有効にするとBake PhysicsとReduce Bake Keysが選べるようになり、Reduce Bake Keysを有効にするとReduce Qualityが表示される操作の様子](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-bake-options.gif)

`Bake Motion`を無効にすると、IKや付与をMayaのリグとして再現し、その入力へキーを打ちます。複雑なモーションでは、`Bake Motion`を有効にした方が元のMMDの動きに近くなります。

同じモデルに別のVMDを読み込み直すときは、`Clear Existing Motion`を有効にすると前のモーションと混ざりません。

## VMDをTime Editorのクリップとして読み込む

v0.9.0以降の機能です。VMDモーションをTime Editorのクリップとして管理し、複数のモーションをつなげたり、体の動きに表情を重ねたりできます。

モデルを動かす場合は、先に[モデルを読み込みます](/maya_mmd_tools/guides/import-model)。

1. `MMD > Tools > Time Editor > Import VMD as Clip...`を選び、VMDファイルを選択します。
2. モデル用のモーションなら、`Target`で対象モデルを選び、`Import`をクリックします。カメラのみのVMDは自動でMMDカメラへ読み込まれます。
3. 表情を追加したいときは、モーフのみのVMDを同じ手順で読み込みます。体のクリップと並行して再生されます。

![Time Editor Clipダイアログ。対象モデルを選んでImportをクリックします](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-clip.png)

同じボーンを動かすVMDを続けて読み込むと、前のクリップの末尾に次のクリップが付きます。ライトの動きはクリップに含まれません。

### 既存のキーをクリップへ変換する

1. `MMD > Tools > Time Editor > Convert Animation to Clip`を選びます。
2. `Target`で対象モデルまたは`MMD Camera`を選びます。
3. `Convert`をクリックします。

変換すると、対象のキーはクリップに移ります。Time Editorにクリップが表示されたら、タイムラインを再生して動きを確認します。

### クリップで動いているモデルへVMDを追加する

Time Editorのクリップで動いているモデルやMMDカメラがシーンにある場合、MMD Editorの`Import Animation`やドラッグ＆ドロップからVMDを読み込むと、確認ダイアログ（`Time Editor is active`／`Time Editorを使用中です`）が開きます。

![Time Editorで動いているモデルへVMDを読み込むときの確認ダイアログ](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-prompt.png)

- 対象（`Target`）でTime Editorで動いているモデルや`MMD Camera`を選び、`Add as Clip`（クリップとして追加）をクリックすると新しいクリップとして追加されます。
- シーンに複数のモデルがある場合は、対象を通常のモデルに切り替えて`Import Normally`（通常読み込み）を選ぶこともできます。
- 対象が1つだけのときは、`Automatically add clips when there is only one target`（次回から対象が1つのときは自動でクリップとして追加）にチェックを入れておくと、次回からダイアログを省略して直接クリップとして追加されます。

### クリップを追加できないとき

アニメーションレイヤーにある動きは直接クリップに変換できません。元のシーンを残したまま別のシーンにモデルを読み込み、VMDを`Import VMD as Clip...`から追加します。

スクリプトなどから直接通常のVMD読み込みを呼ぶ場合は、クリップで動いているモデルやMMDカメラには読み込めません。メニューの`Import VMD as Clip...`またはUIからの読み込みを使います。

## IKのオン／オフ

VMDに含まれるIKのオン／オフ切り替えも読み込まれます。`Bake Motion`（モーションをベイク）が有効な場合は、切り替えを反映した最終的な姿勢がキーになります。無効な場合は、`mmdCcdIk.enabled`にキーが打たれます。

## カメラとライト

カメラのVMDを読み込むと、`mmd_camera`にキーが打たれます。カメラのモーションをビューポートで確認するには、表示カメラを`mmd_camera`へ切り替えます。カメラのモーションを手付けで作る場合は、`Animation`（アニメーション）ページの`Create MMD Camera`（MMDカメラを作成）をクリックします。シーンにMMDカメラがなければ作成され、既にあればそのカメラのコントローラーが選択されます。

![アニメーションページにあるCreate MMD Cameraボタン](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-create-camera.png)

ライトのVMDは`mmd_light`コントローラーを動かします。MMD Renderのセルフシャドウ設定も`mmd_light`に保存されます。詳しくは[レンダリング](/maya_mmd_tools/guides/rendering)を参照してください。

## VPDポーズを適用する

VPDファイルは、Mayaのウィンドウへのドラッグ＆ドロップで適用します。

1. ポーズを適用するMMDモデルをMayaで選択します（シーンに1体だけなら未選択でも適用されます）。
2. タイムラインを、キーを打ちたいフレームに合わせます。
3. VPDファイルをMayaのウィンドウへドラッグ＆ドロップします。

ポーズが適用され、現在のフレームにキーが打たれます。シーンにMMDモデルが複数あり、どれも選択していない場合は警告が表示されて適用されません。

## ポーズを手で調整する

`MMD > Animator Toolset`を開くと、`Body`・`Finger`・`Morph`・`Display`の各タブを使ってボーンやモーフをピッカーから選び、ポーズや表情を調整できます。表示状態の切り替え、複数選択、モーフの同時編集やキー打ち、ポーズのリセット・ミラーなどの詳しい手順は[アニメーターツールセット](/maya_mmd_tools/guides/animator-toolset)を参照してください。

## 制限事項

- 基本的なMMDリグに対応していますが、複雑なギミックを持つモデルには未対応です。
- UVモーフのアニメーションは未検証です。
- 材質モーフは、通常のビューポート表示では色と不透明度を近似して表示します。
- HumanIKのターゲットプレビューやHumanIKのコントロールリグが有効なモデルには、VMDを読み込めません。先に[HumanIK](/maya_mmd_tools/guides/humanik)で`Restore MMD Rig`（MMDリグを復元）してください。
- UIからインポートするとき、`Create MMD Control Rig`（MMDコントロールリグを作成）と`Bake Motion`（モーションをベイク）を両方有効にすると、`Bake Motion`が優先されコントロールリグには読み込まれません。

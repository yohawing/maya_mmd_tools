---
title: 最初のアニメーションを読み込む
description: 読み込んだモデルにVMDモーションを適用し、タイムラインで再生します。
---

読み込んだモデルにVMDモーションを適用し、Mayaのタイムラインで再生します。先に[最初のモデルを読み込む](/maya_mmd_tools/getting-started/first-model)を済ませておいてください。

## VMDモーションを読み込む

![インポートタブのアニメーションページにあるVMDファイル選択とインポートボタン。図の1がBrowse...、図の2がImport Animationです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-import.png)

1. MMD Editor上部の`Current Model`（現在のモデル）で、モーションを適用するモデルを選びます。
2. `Import`（インポート）タブを開き、`Animation`（アニメーション）ページを表示します。
3. `Animation Import (VMD)`（アニメーションインポート (VMD)）の`VMD File`（VMDファイル）の横にある`Browse...`（参照...）（図の1）をクリックし、VMDファイルを選びます。
4. `Import Animation`（アニメーションをインポート）（図の2）をクリックします。
5. Mayaのタイムラインで再生します。

インポート時にシーンのフレームレートが`Frame Rate`（フレームレート）の設定値（初期値は30）へ変わり、タイムラインの範囲がモーションの長さに合わせて設定されます。MMDのモーションは30fpsが標準です。

ボーンやモーフのキーを含むVMDは、`Current Model`が選ばれていないと読み込めません。

## よく使う設定とその他の読み込み方

`Animation`（アニメーション）ページ左側では、読み込み時のオプションを切り替えられます。

![アニメーションページ左側の読み込みオプション。図の1がBake Motion、図の2がBake Physics、図の3がClear Existing Motionです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-options.png)

- 複雑なモーションで元のMMDに近い動きを得たい場合は、`Bake Motion`（モーションをベイク）（図の1）を有効にします。物理演算も一緒にベイクしたい場合は、`Bake Physics`（物理をベイク）（図の2）も有効にします。
- 同じモデルに別のVMDを読み込み直すときは、`Clear Existing Motion`（既存モーションをクリア）（図の3）を有効にすると前のモーションと混ざりません。

VMDやVPDファイルはMayaのウィンドウへのドラッグ＆ドロップでも読み込めます。カメラやライトのキーだけを含むVMDは、モデルを選ばずに読み込めます。設定の詳細、ドラッグ＆ドロップのルール、VPDポーズ、カメラ・ライトの扱いについては[アニメーション](/maya_mmd_tools/guides/animation)を参照してください。

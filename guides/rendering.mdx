---
title: レンダリング
description: DirectX 11環境でMMD Renderへ切り替え、セルフシャドウとマテリアルの描画設定を調整します。
---

MMD Renderは、ビューポートでMMDに近いシェーディングを表示するレンダラーです。`MMD Render`に切り替えると、PMXのマテリアル設定をもとに、トゥーン、スフィア、輪郭線、セルフシャドウなどを描画します。

> **注意**：MMD Renderは試験的な機能で、DirectX 11のビューポートでのみ動作します。

## 事前に準備する

モデルを読み込む前に、MayaのプリファレンスでViewport 2.0のレンダリングエンジンを`DirectX 11`に切り替え、Mayaを再起動します。手順は[インストール](/maya_mmd_tools/getting-started/installation)を参照してください。

DirectX 11以外で読み込んだモデルは、`MMD Render`に切り替えても標準のビューポート表示になり、スクリプトエディタに警告が出ます。その場合はDirectX 11を有効にし、新しいシーンでモデルを読み込み直します。

## MMD Renderに切り替える

1. 表示したいビューポートパネルを選びます。
2. パネルメニューの`レンダラ`から`MMD Render`を選びます。

切り替えはパネルごとです。1つをMMD Renderでプレビューしながら、別のパネルは標準のビューポートで編集できます。

描画できない状態になると、自動で標準のビューポート表示に戻り、警告が出ます。原因はスクリプトエディタで確認します。

標準のビューポートではStandard Surfaceで近似表示されます。表示を切り替えても、MMDのマテリアル設定は変わりません。

## セルフシャドウを設定する

セルフシャドウの設定はシーン共通で、`mmd_light`コントローラーに保存されます。

1. パネルメニューの`レンダラ`で、`MMD Render`横のオプションボックスを開きます。
2. `MMD Render`ウィンドウの`セルフ影`でモードを選びます。

![MMD Renderウィンドウ。セルフ影のモードと影距離（保存値）、再読込ボタンが表示されます](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-self-shadow.png)

シーンにMMDライトがない場合は、`MMDライトを作成`ボタンが表示されます。クリックして作成すると設定できます。MMDライトが複数あると設定を変更できないため、1つに減らしてから`再読込`をクリックします。

VMDのセルフシャドウのモードと距離も、ライトのモーションと一緒に読み込まれます。

## マテリアルの描画設定を変える

`MMD > MMD Editor`の`Material`（材質）タブで設定します。

![材質タブ右側の描画設定。図の1がBasic Properties、図の2〜4がTextures内の主な項目、図の5がApplyです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-properties.png)

1. 左側の`Material List`（マテリアルリスト）でマテリアルを選びます。
2. 右側で値を変更し、`Apply`（適用）（図の5）をクリックします。

| 番号 | グループ | 主な項目 |
| --- | --- | --- |
| 1 | `Basic Properties`（基本プロパティ） | `Diffuse Color`（Diffuse色）、`Transparency`（透明度）、`Specular Color`（Specular色）、`Specular Coefficient`（スペキュラ係数）、`Ambient Color`（Ambient色） |
| 2〜4 | `Textures`（テクスチャ） | `Texture Path`（テクスチャパス）（図の2）、`Sphere Texture Path`（スフィアテクスチャパス）、`Sphere Mode`（スフィアモード）（図の3）、`Toon Sharing`（トゥーン共有）（図の4）、`Toon Texture`（トゥーンテクスチャ） |
| — | `Rendering Flags`（描画フラグ） | `Double Sided`（両面描画）、`Ground Shadow`（地面影）、`Cast Self Shadow`（セルフシャドウマップへの描画）、`Receive Self Shadow`（セルフシャドウ）、`Edge Drawing`（エッジ描画）、`Vertex Color`（頂点色）、`Point Drawing`（ポイント描画）、`Line Drawing`（ライン描画）（スクロール下） |
| — | `Edge Properties`（エッジ設定） | `Edge Color`（エッジ色）、`Edge Size`（エッジサイズ）（スクロール下） |

`Sphere Mode`（図の3）は`Disabled`（無効）、`Multiply (SPH)`（乗算(SPH)）、`Additive (SPA)`（加算(SPA)）、`Subtexture`（サブテクスチャ）から選べます。`Toon Sharing`（図の4）にチェックを入れると、`toon01.bmp`から`toon10.bmp`の共有トゥーンを使います。

輪郭線を表示するには、`Edge Drawing`にチェックを入れ、`Edge Color`と`Edge Size`を設定します。`Edge Properties`の`Shader Outline`（シェーダーアウトライン）は旧DX11シェーダー専用です。裏面も表示するには、`Double Sided`にチェックを入れます。

![材質タブ下部のRendering FlagsとEdge Properties。図の1がDouble Sided、図の2がEdge Drawing、図の3がEdge Color、図の4がEdge Sizeです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-flags.png)

## 半透明の重なりを調整する

MMD RenderはPMXのマテリアル順に描画します。髪や服の半透明部分の重なりがおかしい場合は、`Material`タブのツールバーの`Up`（上へ）・`Down`（下へ）で順番を入れ替えます。

## 制限事項

- DirectX 11専用のため、OpenGLのビューポートでは使えません。
- `MMD Render`ウィンドウの`影距離（保存値）`は保存とモーション用で、描画には反映されません。
- 標準のビューポートでの材質モーフは、色と不透明度を近似して表示します。
- MMDとの見た目の完全な一致は保証していません。

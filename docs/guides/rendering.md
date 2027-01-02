---
title: レンダリング
description: DirectX 11環境でMMD Renderへ切り替え、セルフシャドウとマテリアルの描画設定を調整し、シェーダーを差し替えます。
---

MMD Renderは、ビューポートでMMDに近いシェーディングを表示するレンダラーです。`MMD Render`に切り替えると、PMXのマテリアル設定をもとに、トゥーン、スフィア、輪郭線、セルフシャドウなどを描画します。

> **注意**：MMD Renderは試験的な機能で、DirectX 11のビューポートでのみ動作します。

## 事前に準備する

モデルを読み込む前に、MayaのプリファレンスでViewport 2.0のレンダリングエンジンを`DirectX 11`に切り替え、Mayaを再起動します。手順は[インストール](/getting-started/installation)を参照してください。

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

![MMD Renderウィンドウ。セルフ影のモードと影距離（保存値）、再読込ボタンが表示されます](../assets/screenshots/ui/rendering-self-shadow.png)

シーンにMMDライトがない場合は、`MMDライトを作成`ボタンが表示されます。クリックして作成すると設定できます。MMDライトが複数あると設定を変更できないため、1つに減らしてから`再読込`をクリックします。

VMDのセルフシャドウのモードと距離も、ライトのモーションと一緒に読み込まれます。

## マテリアルの描画設定を変える

`MMD > MMD Editor`の`Material`（材質）タブで設定します。

![材質タブ右側の描画設定。図の1がBasic Properties、図の2〜4がTextures内の主な項目、図の5がApplyです](../assets/screenshots/ui/rendering-material-properties.png)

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

![材質タブ下部のRendering FlagsとEdge Properties。図の1がDouble Sided、図の2がEdge Drawing、図の3がEdge Color、図の4がEdge Sizeです](../assets/screenshots/ui/rendering-material-flags.png)

## 半透明の重なりを調整する

MMD RenderはPMXのマテリアル順に描画します。髪や服の半透明部分の重なりがおかしい場合は、`Material`タブのツールバーの`Up`（上へ）・`Down`（下へ）で順番を入れ替えます。

## シェーダーを差し替えてルックを作る

MMD Renderのシェーダー（HLSLの`.fx`ファイル）は、自分で書いたものに差し替えられます。MMD Toolsのファイルを書き換える必要はありません。

![左は標準のMMD Render、右は下の例に差し替えた表示です](../assets/screenshots/custom-look.png)

次の内容を`look.fx`として好きな場所に保存します。影の境目をはっきりさせて青紫にし、輪郭のきわを光らせる例です。

```hlsl
#define MMD_CUSTOM_LOOK
#include "MMDNativeShader.fx"

float3 CustomLook(VS_OUTPUT input, float3 mmdColor)
{
    float3 normal = normalize(input.worldNormal);
    float light = smoothstep(0.2, 0.25, dot(normal, -normalize(MMDLightDirection)));
    float rim = pow(1.0 - saturate(dot(normal, normalize(input.eye))), 3.0);

    float3 shadow = mmdColor * float3(0.45, 0.4, 0.8);
    return lerp(shadow, mmdColor, light) + rim * float3(0.1, 0.5, 0.6);
}
```

スクリプトエディタのPythonで差し替えます。

```python
from mmd_tools.render import set_render_shader

set_render_shader(r"D:\shaders\look.fx")
```

`.fx`を書き直したら、同じ行をもう一度実行すると反映されます。標準のシェーダーに戻すには`set_render_shader(None)`を実行します。

`CustomLook`の中身を書き換えると、ルックが変わります。`mmdColor`はトゥーン、スフィア、セルフシャドウまで計算した色で、返した色が画面に出ます。どちらもsRGBの値です。次の値も使えます。

| 値 | 内容 |
| --- | --- |
| `input.worldNormal`、`input.worldPosition` | 法線と位置（ワールド空間） |
| `input.eye` | 面からカメラへの向き |
| `input.texCoord0` | テクスチャのUV |
| `MMDLightDirection`、`MMDLightColor` | MMDライトの向きと色 |
| `DiffuseColorRGB`、`SpecularColor`、`AmbientColor` | マテリアルの色 |

- 差し替えはすべてのモデルとパネルに効き、Mayaを終了すると標準に戻ります。起動時から使うには、環境変数`MMD_TOOLS_NATIVE_SHADER_PATH`に`.fx`のパスを設定します。
- `CustomLook`は輪郭線と不透明度には影響しません。
- `.fx`に誤りがあると`ValueError`になり、コンパイラーのエラーが行番号つきで表示されます。表示は差し替える前のままです。

輪郭線や影まで変えるときは、`mmd_tools/shaders/MMDNativeShader.fx`を別の名前でコピーし、書き換えて指定します。`MMDNative`で始まる10個のtechniqueはすべて残し、頂点シェーダーの入力（`VS_INPUT`）は変えないでください。

## 制限事項

- DirectX 11専用のため、OpenGLのビューポートでは使えません。
- `MMD Render`ウィンドウの`影距離（保存値）`は保存とモーション用で、描画には反映されません。
- 標準のビューポートでの材質モーフは、色と不透明度を近似して表示します。
- MMDとの見た目の完全な一致は保証していません。

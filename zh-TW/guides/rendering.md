---
title: 算繪
description: 在 DirectX 11 環境中切換至 MMD Render，並調整自陰影與材質的繪製設定。
---
MMD Render 是在視埠中顯示接近 MMD 著色效果的算繪器。將視埠的算繪器切換為`MMD Render`後，會依據 PMX 的材質設定繪製 Toon、Sphere、輪廓線、自陰影等效果。

> **注意**：MMD Render 是實驗性功能，僅能在 DirectX 11 的視埠中運作。不保證外觀與 MMD 完全相同。

## 事前準備 [#事前に準備する]

MMD Render 的繪製用資料會在匯入模型時建立。載入模型前，請先在 Maya 的偏好設定中將 Viewport 2.0 的算繪引擎切換為`DirectX 11`，然後重新啟動 Maya。步驟請參閱[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)。

在非 DirectX 11 狀態下載入的模型，即使切換為`MMD Render`，也會以標準視埠顯示，並在指令碼編輯器中出現警告。此時請先啟用 DirectX 11，再於新場景中重新載入模型。

## 切換至 MMD Render [#mmd-renderに切り替える]

1. 選擇要以 MMD Render 顯示的視埠面板。
2. 在面板選單的`Renderer`（算繪器）中選擇`MMD Render`。

切換是以面板為單位進行。您可以在一個面板中以 MMD Render 預覽，同時在另一個面板中以標準視埠進行編輯。

當 MMD Render 進入無法繪製的狀態時，會自動切回標準視埠顯示並顯示警告。請在指令碼編輯器中確認原因。

在標準視埠中，材質會以 Standard Surface 近似顯示。MMD 的材質值另外保存在模型端，因此切換顯示方式並不會改變材質設定。

## 設定自陰影 [#セルフシャドウを設定する]

自陰影設定為場景共用，儲存在`mmd_light`控制器中。

1. 在面板選單的`Renderer`（算繪器）中，開啟`MMD Render`旁邊的選項方塊。
2. 在`MMD Render`視窗的`Self Shadow`（自陰影）中選擇模式。

![MMD Render 選項視窗，顯示自陰影模式、儲存的陰影距離與重新載入按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-self-shadow.png)

如果場景中沒有 MMD 燈光，視窗中會顯示`Create MMD Light`（建立 MMD 燈光）按鈕。點選後會建立燈光，即可變更設定。如果有多個 MMD 燈光則無法變更設定，請先在場景中整理成只剩一個，再點選`Reload`（重新載入）。

VMD 的自陰影模式與距離也會與燈光的動作一起載入。

## 變更材質的繪製設定 [#マテリアルの描画設定を変える]

各材質的繪製設定可在`MMD > MMD Editor`的`Material`（材質）分頁中變更。

![材質分頁右側的繪製設定。圖中 1 為 Basic Properties，圖中 2～4 為 Textures 內的主要項目，圖中 5 為 Apply](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-properties.png)

1. 在左側的`Material List`（材質清單）中選擇材質。
2. 在右側變更數值，然後點選`Apply`（套用）（圖中 5）。

| 編號 | 群組 | 主要項目 |
| --- | --- | --- |
| 1 | `Basic Properties`（基本屬性） | `Diffuse Color`（Diffuse 顏色）、`Transparency`（透明度）、`Specular Color`（Specular 顏色）、`Specular Coefficient`（高光係數）、`Ambient Color`（Ambient 顏色） |
| 2～4 | `Textures`（貼圖） | `Texture Path`（貼圖路徑）（圖中 2）、`Sphere Texture Path`（Sphere 貼圖路徑）、`Sphere Mode`（Sphere 模式）（圖中 3）、`Toon Sharing`（共用 Toon）（圖中 4）、`Toon Texture`（Toon 貼圖） |
| — | `Rendering Flags`（繪製旗標） | `Double Sided`（雙面繪製）、`Ground Shadow`（地面陰影）、`Cast Self Shadow`（繪製至自陰影貼圖）、`Receive Self Shadow`（自陰影）、`Edge Drawing`（邊緣繪製）、`Vertex Color`（頂點顏色）、`Point Drawing`（點繪製）、`Line Drawing`（線繪製）（捲動至下方顯示） |
| — | `Edge Properties`（邊緣設定） | `Edge Color`（邊緣顏色）、`Edge Size`（邊緣大小）（捲動至下方顯示） |

`Sphere Mode`（圖中 3）可從`Disabled`（停用）、`Multiply (SPH)`（乘算(SPH)）、`Additive (SPA)`（加算(SPA)）、`Subtexture`（子貼圖）中選擇。勾選`Toon Sharing`（圖中 4）後，會使用`toon01.bmp`至`toon10.bmp`的共用 Toon。

若要顯示輪廓線，請勾選`Edge Drawing`，並設定`Edge Color`與`Edge Size`。`Edge Properties`中的`Shader Outline`（著色器輪廓）是舊版 DX11 著色器專用的設定，因此在 MMD Render 中請使用`Edge Drawing`。若材質需要同時顯示背面，請勾選`Double Sided`。

![材質分頁下方的 Rendering Flags 與 Edge Properties。圖中 1 為 Double Sided、2 為 Edge Drawing、3 為 Edge Color、4 為 Edge Size](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-flags.png)

## 調整半透明的重疊 [#半透明の重なりを調整する]

MMD Render 與 MMD 相同，會依照 PMX 的材質順序繪製。如果頭髮或衣服半透明部分的重疊方式不正確，請使用`Material`（材質）分頁工具列中的`Up`（上移）・`Down`（下移）調整材質順序。

## 限制事項 [#制限事項]

- MMD Render 僅支援 DirectX 11，無法在 OpenGL 視埠中使用。
- `MMD Render`視窗中的`影距離（保存値）`（陰影距離（儲存值））是用於儲存與動作的值，不會反映在繪製結果中。
- 標準視埠中的材質形態鍵會以近似的顏色與不透明度顯示。
- 不保證外觀與 MMD 完全一致。

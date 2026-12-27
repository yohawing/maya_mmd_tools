---
title: 相容性
description: 支援的 Maya、作業系統與 Python 版本，以及 DirectX 11 需求與已知限制。
---
本頁整理 Maya MMD Tools 的執行環境，以及目前版本已知的限制。各功能的支援狀況請參閱[功能支援一覽](/maya_mmd_tools/zh-TW/reference/features)。

## 執行環境 [#動作環境]

| 項目 | 支援範圍 |
| --- | --- |
| Maya | 2024～2027 |
| 作業系統 | Windows 11 / macOS |
| Python | 3.10 以上（Maya 2024～2027 內建） |

發行版內含適用於 Maya 2024～2027 的 Windows 二進位檔，以及支援 Apple Silicon 與 Intel 的 macOS 通用二進位檔。macOS 版 Maya 中的實機驗證尚未完成。

## 視埠的繪製方式 [#ビューポートの描画方式]

使用 MMD 著色器繪製（MMD Render）僅支援 Windows 上的 DirectX 11，目前屬於實驗性功能。如果 Viewport 2.0 的渲染引擎是 OpenGL，模型仍可匯入，但不會以 MMD Render 顯示，而是以一般的視埠方式顯示。

若要讓以 OpenGL 匯入的模型改用 MMD Render 顯示，請先將渲染引擎切換為 DirectX 11 並重新啟動 Maya，再於新場景中重新匯入模型。設定步驟請參閱[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)。

## 已知限制 [#既知の制限]

- QDEF 與 SDEF 會轉換為 BDEF4 後匯入。由於不保留原有的變形方式，部分模型與動作的組合可能會讓網格看起來變瘦。
- 腿部旋轉，以及連接與骨骼 Morph 衝突的骨骼，只有在控制骨架（Control Rig）底下才能正常運作。骨骼 Morph 與骨骼的連接發生衝突時，可能會無法移動該骨骼。
- PMD 僅支援匯入，模型會匯出為 PMX 2.0。
- 在 MMD Render 中，自陰影的距離值會保留，但不會反映在繪製結果上。
- VMD 匯出有時無法用 VMD 曲線完全重現影格與影格之間的動作。此時會顯示警告，並指出差異最大的骨骼或變形（morph）。整數影格上的值保持一致。

物理運算的精度、匯出的適用範圍等各功能的限制，請參閱[功能支援一覽](/maya_mmd_tools/zh-TW/reference/features)的備註。

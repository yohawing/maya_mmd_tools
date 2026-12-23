---
title: Maya MMD Tools
description: 在 Maya 中匯入、編輯及匯出 MMD 的 PMD、PMX、VMD 檔案的工具。
---
可將 MikuMikuDance（MMD）的模型與動作匯入 Maya 場景，同時保留骨骼、IK、表情（Morph）、物理等結構。匯入的模型可在 MMD Editor 中編輯，並匯出為 PMX 或 VMD。也能在視埠中確認以 MMD 著色器呈現的效果。

![Maya MMD Tools 的螢幕截圖](/maya_mmd_tools/blume-assets/content/assets/feature.png)

版權資訊：模型 [げのげ式ミク](https://bowlroll.net/file/320915)

> **注意**：本工具目前為 Alpha 版，UI 與操作步驟可能會有所變更。

## 快速入門 [#クイックスタート]

1. 從 [GitHub Releases 頁面](https://github.com/yohawing/maya_mmd_tools/releases)下載最新版的 ZIP，並解壓縮至暫存資料夾。
2. 將解壓縮後資料夾中的 `drag_drop_install.py` 拖放到 Maya 的視埠上，然後重新啟動 Maya。
3. 在 `Windows > Settings/Preferences > Plug-in Manager`中，勾選 `mmd_tools_plugin.py` 的 `Loaded`。
4. 開啟 `MMD > MMD Editor`，在 `Import`分頁中選擇 PMX 或 PMD 檔案，然後點選 `Import Model`（匯入模型）。

詳細的安裝步驟請參閱[入門指南](/maya_mmd_tools/zh-TW/getting-started)。

## 功能概覽 [#できること]

- 匯入 PMX、PMD 模型（網格、材質與紋理、骨骼／IK／賦予、表情、顯示框、剛體與關節）
- 匯入 VMD 動作與 VPD 姿勢（骨骼、表情、攝影機、燈光、IK 開／關）
- 透過 RenderOverride 以 MMD 著色器繪製視埠（僅支援 DirectX 11）
- 使用 Bullet 進行物理模擬（即時／烘焙）
- 在 MMD Editor 中編輯模型，以及匯出 PMX、VMD、VPD（實驗性功能）
- 透過 HumanIK 進行重定向（Retarget）及產生控制骨架（Control Rig）（實驗性功能）

## 依目的查找 [#目的から探す]

| 想做的事 | 入口 |
| --- | --- |
| 安裝並匯入第一個模型與動作 | [入門指南](/maya_mmd_tools/zh-TW/getting-started) |
| 匯入動作、姿勢或攝影機 | [動畫](/maya_mmd_tools/zh-TW/guides/animation) |
| 用選取器快速調整姿勢、表情與視埠顯示狀態 | [動畫師工具組](/maya_mmd_tools/zh-TW/guides/animator-toolset) |
| 以物理模擬讓頭髮或服裝動起來 | [物理](/maya_mmd_tools/zh-TW/guides/physics) |
| 在視埠中以接近 MMD 的外觀顯示 | [算繪](/maya_mmd_tools/zh-TW/guides/rendering) |
| 編輯材質、骨骼、表情、顯示框 | [編輯模型](/maya_mmd_tools/zh-TW/guides/editing) |
| 匯出 PMX、VMD 或 VPD | [匯出](/maya_mmd_tools/zh-TW/guides/export) |
| 查詢各功能的支援狀況 | [功能支援一覽](/maya_mmd_tools/zh-TW/reference/features) |
| 調查無法正常運作的原因 | [疑難排解](/maya_mmd_tools/zh-TW/reference/troubleshooting) |

## 相關專案 [#関連プロジェクト]

VMD 的烘焙匯出等功能使用了 [mmd-anim](https://github.com/yohawing/mmd-anim)。開發時參考了 [mmdpaimaya](https://github.com/phyblas/mmdpaimaya) 與 [blender_mmd_tools](https://github.com/MMD-Blender/blender_mmd_tools)。

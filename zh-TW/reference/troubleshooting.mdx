---
title: 疑難排解
description: 在安裝、匯入、顯示或物理模擬發生問題時的診斷與處理方式。
---
在安裝、匯入、顯示或物理模擬發生問題時，可以依照症狀找到應優先檢查的位置與處理方式。

請先開啟 Maya 的 Script Editor（指令碼編輯器），確認最先出現的錯誤或警告。MMD Editor 下方的狀態列也會顯示匯入結果與錯誤摘要。

| 症狀 | 優先檢查的位置 | 處理方式 |
| --- | --- | --- |
| 安裝時顯示 `This download does not contain the plug-in binaries`，或 DLL 載入錯誤 | ZIP 的來源 | 使用[發行頁面](https://github.com/yohawing/maya_mmd_tools/releases/latest)上的 `maya_mmd_tools-*.zip`，而不是 `Code > Download ZIP` |
| 沒有顯示 `MMD` 選單 | Plug-in Manager（外掛程式管理員）中的 `mmd_tools_plugin.py`、Script Editor 中的 `Plugin initialization failed` | 勾選 `Loaded`（載入）。若是剛安裝完成，請依照[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)的步驟重新啟動 Maya |
| 模型匯入失敗並顯示 `PMX import requires C++ Fast Load` | Maya 的版本、安裝位置的 `maya_mmd_tools` 資料夾 | 確認使用的是 Maya 2024～2027，並從發行版 ZIP 重新安裝 |
| 選擇 `MMD Render` 後仍維持標準顯示 | Script Editor 中的 `This model has no MMD render data` | 在 DirectX 11 的狀態下，於新場景中重新載入模型 |
| `MMD Render` 顯示 `Could not use MMD rendering` 警告並回到標準顯示 | 警告後方 `Reason:` 的內容 | 確認原因，並檢查是否在 DirectX 11 下執行 |
| 貼圖沒有顯示、模型變成透明 | 貼圖路徑中的非 ASCII 字元、貼圖檔案是否存在 | 依照[修復貼圖路徑](/maya_mmd_tools/zh-TW/guides/import-model#非asciiのテクスチャパスを修復する)的步驟修正圖片的參照路徑 |
| `Repair Texture Paths` 要求選擇目標模型 | MMD Editor 的 `Current Model`（目前模型） | 將目標模型設為 `Current Model` 後再重新執行 |
| VMD 因 `VMD model motion requires a current model` 而無法載入 | MMD Editor 的 `Current Model` | 先在 `Current Model` 中選擇要套用動作的模型，再進行載入 |
| 拖放的 VMD、VPD 因 `select one MMD model before dropping` 而未被套用 | 場景中 MMD 模型的數量與選取狀態 | 在 Maya 中只選取一個要套用的模型，再重新拖放 |
| 匯入完成但附帶警告 | 警告對話框、Script Editor | 確認警告內容。若只有貼圖相關的警告，可透過修復貼圖來解決 |
| 頭髮或服裝沒有擺動 | 物理模擬分頁的 `Enable Physics`，以及載入時的 `Import Physics` | 勾選 `Enable Physics`。若沒有剛體，請確認[物理的載入設定](/maya_mmd_tools/zh-TW/guides/physics#剛体とジョイントを読み込む)後重新載入 |
| 部分模型或動作的網格看起來變瘦 | PMX 的頂點是否為 SDEF・QDEF | 這是已知的限制。SDEF・QDEF 會轉換為 BDEF4 後載入 |
| 無法移動腿部或部分骨骼 | 與骨骼 Morph 的衝突 | [建立控制骨架](/maya_mmd_tools/zh-TW/guides/control-rig#コントロールリグを作成する)，並選取控制器來操作 |

已知限制的列表請參閱[相容性](/maya_mmd_tools/zh-TW/reference/compatibility)，物理與繪製的設定請參閱[物理](/maya_mmd_tools/zh-TW/guides/physics)與[算繪](/maya_mmd_tools/zh-TW/guides/rendering)。

## 回報問題 [#問題を報告する]

若問題仍未解決，請附上下列資訊，透過 [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) 回報。

- Maya 與作業系統的版本
- 重現步驟
- 錯誤內容（Script Editor 的輸出等）
- 如果可以，請附上模型的發布來源連結與螢幕截圖

回報的撰寫方式也請參閱[參與貢獻](/maya_mmd_tools/zh-TW/project/contributing)。

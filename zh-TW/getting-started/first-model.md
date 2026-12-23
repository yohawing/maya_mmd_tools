---
title: 載入第一個模型
description: 從 MMD Editor 將 PMX 或 PMD 模型載入 Maya，並在視埠中確認顯示結果。
---
從 MMD Editor 匯入 PMX 或 PMD 模型，並在視埠中確認顯示結果。請先完成[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)。若要使用 MMD 著色器顯示，請先將視埠切換為 DirectX 11 再載入。

## 匯入模型 [#モデルをインポートする]

![匯入分頁中模型頁面的檔案選擇與匯入按鈕。圖中 1 為 Browse...，圖中 2 為 Import Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-import.png)

1. 選擇 `MMD > MMD Editor`，開啟 MMD Editor。
2. 開啟 `Import`（匯入）分頁，顯示 `Model`（模型）頁面。
3. 在 `Model Import (PMX/PMD)`（模型匯入 (PMX/PMD)）中，點選 `File Path`（檔案路徑）旁的 `Browse...`（瀏覽...）（圖中 1），選擇 PMX 或 PMD 檔案。
4. 點選 `Import Model`（匯入模型）（圖中 2）。

載入完成後，MMD Editor 上方的 `Current Model`（目前模型）會選取剛載入的模型。之後的編輯與動作載入，都會以這個 `Current Model` 為對象。若模型包含註解（例如使用條款），匯入後會以對話框顯示。

直接將 PMX、PMD 檔案拖放到 Maya 視窗中，也能以相同設定匯入。`Scale`（縮放）、`Use Namespace`（使用命名空間）、`Import Physics`（匯入物理）等載入設定，可在 `Model` 頁面左側調整。各項設定的詳細說明，請參閱[匯入模型](/maya_mmd_tools/zh-TW/guides/import-model)。

## 確認顯示結果 [#表示を確かめる]

匯入後，請確認模型有顯示在視埠中。

- 若要以接近 MMD 的外觀顯示，請在視埠的面板選單中選擇 `Renderer > MMD Render`。詳情請參閱[算繪](/maya_mmd_tools/zh-TW/guides/rendering)。
- 剛載入時物理模擬為關閉狀態。若要讓頭髮或服裝擺動，請勾選 `Physics`（物理模擬）分頁中的 `Enable Physics`（啟用物理）。詳情請參閱[物理](/maya_mmd_tools/zh-TW/guides/physics)。

![物理模擬分頁中的啟用物理核取方塊](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-physics.png)

若有 Maya 無法顯示的貼圖，匯入後會開啟 `Some textures can't be displayed`（有無法顯示的貼圖）對話框。點選 `Fix all`（全部修復）後，會將貼圖以英數字檔名複製到目前 Maya 專案的 `sourceimages` 資料夾，並重新指定貼圖。原始檔案不會被修改。詳細運作方式及事後修復的步驟，請參閱[匯入模型](/maya_mmd_tools/zh-TW/guides/import-model)。

接下來請前往[載入第一個動畫](/maya_mmd_tools/zh-TW/getting-started/first-animation)。

---
title: 匯出
description: 從 Maya 場景匯出 PMX 模型、VMD 動作、VPD 姿勢，以及攝影機與燈光 VMD 的步驟。
---
從 Maya 場景匯出 PMX 模型、VMD 動作、VPD 姿勢，以及攝影機與燈光的 VMD。所有匯出操作都在 `MMD > MMD Editor` 的 `Export`（匯出）分頁中進行。

> **注意**：匯出是實驗性功能。請先在 MMD 或 PMX Editor 中確認匯出檔案的內容，再加以使用。

匯出的是匯出當下 Maya 場景的狀態，並不會原封不動保留原本匯入之 VMD 的關鍵影格。

## 匯出 PMX 模型 [#pmxモデルを書き出す]

![匯出分頁中模型頁面的儲存位置設定與匯出按鈕。圖中 1 為 Browse...，圖中 2 為 Export Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-model.png)

1. 開啟 `MMD > MMD Editor`，在上方的 `Current Model`（目前模型）中選擇要匯出的模型。
2. 開啟 `Export`（匯出）分頁，切換到 `Model`（模型）頁面。
3. 點選 `File Path`（檔案路徑）旁的 `Browse...`（瀏覽...）（圖中 1）指定儲存位置。
4. 點選 `Export Model`（匯出模型）（圖中 2）。

## 匯出 VMD 動作 [#vmdモーションを書き出す]

![匯出分頁的動畫頁面。圖中 1 為 Format、2 為 Use frame range、3 為 Browse...、4 為 Export Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-animation.png)

1. 在 `Current Model`（目前模型）中選擇要匯出的模型。
2. 開啟 `Export`（匯出）分頁的 `Animation`（動畫）頁面，在 `Format`（格式）（圖中 1）中選擇 `VMD`。
3. 若只要匯出部分範圍，請勾選 `Use frame range`（使用影格範圍）（圖中 2），並指定 `Start`（開始）與 `End`（結束）。
4. 點選 `File Path`（檔案路徑）旁的 `Browse...`（瀏覽...）（圖中 3）指定儲存位置，然後點選 `Export Animation`（匯出動畫）（圖中 4）。

VMD 會將目前的時間軸烘焙（bake）後匯出。若有指定影格範圍，則只會匯出該範圍。

## 匯出 VPD 姿勢 [#vpdポーズを書き出す]

1. 在 `Current Model`（目前模型）中選擇要匯出的模型，並將時間軸移到要匯出的影格。
2. 在 `Animation`（動畫）頁面的 `Format`（格式）中選擇 `VPD`。
3. 在 `File Path`（檔案路徑）指定儲存位置，然後點選 `Export Pose`（匯出姿勢）。

會匯出模型在目前影格下評估所得的姿勢。

## 匯出攝影機與燈光 [#カメラとライトを書き出す]

即使沒有選擇模型，也可以匯出攝影機的 VMD。若場景中有 MMD 攝影機，就會匯出該攝影機；若沒有，則匯出在 Maya 中選取的一台攝影機。

![匯出分頁的攝影機頁面。圖中 1 為 Export Strategy、2 為 Light、3 為 Browse...、4 為 Export Camera](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-camera.png)

1. 開啟 `Export`（匯出）分頁的 `Camera`（攝影機）頁面。
2. 選擇 `Export Strategy`（匯出方式）（圖中 1）。

    | 匯出方式 | 說明 |
    | --- | --- |
    | `Bake Timeline` | 將時間軸烘焙後匯出。可透過 `Use frame range`（使用影格範圍）指定範圍。 |
    | `Preserve Keys` | 保留攝影機的關鍵影格直接匯出。無法指定影格範圍。 |

3. 若也要匯出燈光的動作，請勾選 `Light`（燈光）（圖中 2）。
4. 點選 `File Path`（檔案路徑）旁的 `Browse...`（瀏覽...）（圖中 3）指定儲存位置，然後點選 `Export Camera`（匯出攝影機）（圖中 4）。

## 確認匯出前的驗證結果 [#書き出し前の検証を確認する]

匯出前會先執行資料驗證，狀態顯示與驗證結果會顯示在 `Export`（匯出）分頁的右側（初始狀態為 `Editing`（編輯中））。可使用驗證結果下方的 `Copy` 按鈕複製內容。

![匯出分頁的狀態顯示與驗證結果欄位](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-validation.png)

- 若有錯誤，將不會匯出，狀態會變為 `Blocked`（已封鎖）。請確認驗證結果、修正問題後再重新執行。
- 若只有警告，會顯示確認對話框。確認內容後要繼續匯出請點選 `Export Anyway`，要中止請點選 `Cancel`。

## 限制事項 [#制限事項]

- 不支援匯出 PMD。會以 PMX 2.0 格式匯出。
- SDEF 與 QDEF 權重會以 BDEF4 匯出。
- 不支援匯出 VMD 的自身陰影（self shadow）動作。
- 無法匯出包含 PMX 2.1 翻轉變形（Flip Morph）、衝量變形（Impulse Morph）或軟體（Soft Body）的資料。

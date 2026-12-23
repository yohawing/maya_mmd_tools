---
title: 動畫
description: 說明如何載入 VMD 動作、VPD 姿勢、攝影機與燈光，以及如何使用 Animator Toolset 調整姿勢。
---
載入 VMD 動作與 VPD 姿勢，並套用到模型、攝影機和燈光上。本頁也整理了如何使用 Animator Toolset 調整姿勢。最基本的步驟請參閱[載入第一個動畫](/maya_mmd_tools/zh-TW/getting-started/first-animation)。

## 一般 VMD 的載入目標 [#通常のvmd読み込み先]

VMD 會依其包含的資料種類載入到不同的目標。

| VMD 的內容 | 載入目標 |
| --- | --- |
| 骨骼、Morph、IK 開／關 | MMD Editor 上方 `Current Model`（目前模型）中選取的模型 |
| 攝影機 | 場景中的 `mmd_camera`（若不存在則會建立） |
| 燈光 | `mmd_light` 控制器 |

只包含攝影機或燈光的 VMD，即使未選取模型也能載入。若要載入包含骨骼或 Morph 的 VMD，請先在 `Current Model` 中選取目標模型。

## 載入 VMD [#vmdを読み込む]

![匯入分頁中動畫頁面的右側。圖中 1 為 Browse...，2 為 Import Animation，3 為 File History](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-vmd-import.png)

1. 開啟 `MMD > MMD Editor`，在上方的 `Current Model`（目前模型）中選取目標模型。
2. 開啟 `Import`（匯入）分頁，並顯示 `Animation`（動畫）頁面。
3. 按一下 `VMD File`（VMD 檔案）旁的 `Browse...`（瀏覽...）（圖中 1），選取 VMD 檔案。
4. 確認左側的設定後，按一下 `Import Animation`（匯入動畫）（圖中 2）。

將 VMD 檔案拖放到 Maya 視窗中也能載入。套用目標的決定順序為：同時拖放的 PMX／PMD 模型、在 Maya 中選取的 MMD 模型、場景中唯一的 MMD 模型。若場景中有多個模型且都未選取，會顯示警告且不會載入；但若場景中有模型正由 Time Editor 片段驅動，則會開啟確認對話框讓您選擇目標。

匯入紀錄會顯示在 `File History`（檔案紀錄）（圖中 3）中。按兩下項目即可將該路徑填入輸入欄位。

## 選擇載入設定 [#読み込み設定を選ぶ]

`Animation`（動畫）頁面左側的設定如下。

![匯入分頁中動畫頁面左側的設定。編號對應下表](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-import-settings.png)

| 編號 | 設定 | 說明 |
| --- | --- | --- |
| 1 | `Frame Rate`（影格速率） | 載入 VMD 時使用的影格速率，可從 24、30、60 中選擇。MMD 的標準為 30fps。 |
| 2 | `Bake Motion`（烘焙動作） | 將所有影格烘焙並轉換為關鍵影格。不會建立 IK 或付與的綁定。 |
| 3 | `Bake Physics`（烘焙物理） | 將物理模擬的結果也烘焙為關鍵影格。啟用 `Bake Motion` 時才能使用。詳情請參閱[物理](/maya_mmd_tools/zh-TW/guides/physics)。 |
| 4 | `Reduce Bake Keys`（精簡烘焙關鍵影格） | 在容許誤差範圍內精簡烘焙後的關鍵影格。啟用 `Bake Motion` 時才能使用。 |
| — | `Reduce Quality`（精簡品質） | `Reduce Bake Keys` 的強度。1.0 為最高精度，0.0 為最大精簡。啟用 `Bake Motion` 與 `Reduce Bake Keys` 時才會顯示。 |
| 5 | `Clear Existing Motion`（清除現有動作） | 載入前，刪除目標模型現有的 VMD 關鍵影格與 `VMD_Motion` 圖層。 |

啟用 `Bake Motion` 後即可選擇 `Bake Physics` 與 `Reduce Bake Keys`；再啟用 `Reduce Bake Keys` 後，會顯示 `Reduce Quality` 滑桿。

![啟用 Bake Motion 後可選擇 Bake Physics 與 Reduce Bake Keys，啟用 Reduce Bake Keys 後會顯示 Reduce Quality 的操作畫面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-bake-options.gif)

停用 `Bake Motion` 時，會以 Maya 綁定重現 IK 與付與，並在其輸入上設定關鍵影格。對於複雜的動作，啟用 `Bake Motion` 會更接近原本 MMD 的動作。

要在同一個模型上重新載入其他 VMD 時，啟用 `Clear Existing Motion` 可避免與先前的動作混在一起。

## 將 VMD 載入為 Time Editor 的片段 [#vmdをtime-editorのクリップとして読み込む]

此功能適用於 v0.9.0 以後的版本。可將 VMD 動作作為 Time Editor 的片段管理，串接多個動作，或在身體動作上疊加表情。

若要讓模型動起來，請先[載入模型](/maya_mmd_tools/zh-TW/guides/import-model)。

1. 選擇 `MMD > Tools > Time Editor > Import VMD as Clip...`，並選取 VMD 檔案。
2. 若是模型用的動作，請在 `Target` 中選取目標模型，然後按一下 `Import`。僅含攝影機的 VMD 會自動載入到 MMD 攝影機。
3. 若要加入表情，請以相同步驟載入僅含 Morph 的 VMD。它會與身體片段同時播放。

![Time Editor Clip 對話框，選取目標模型後按一下 Import](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-clip.png)

連續載入驅動相同骨骼的 VMD 時，下一個片段會接在前一個片段的結尾。燈光動作不會包含在片段中。

### 將現有關鍵影格轉換為片段 [#既存のキーをクリップへ変換する]

1. 選擇 `MMD > Tools > Time Editor > Convert Animation to Clip`。
2. 在 `Target` 中選取目標模型或 `MMD Camera`。
3. 按一下 `Convert`。

轉換後，目標的關鍵影格會移到片段中。Time Editor 中顯示片段後，請播放時間軸確認動作。

### 為片段驅動的模型追加 VMD [#クリップで動いているモデルへvmdを追加する]

若場景中有由 Time Editor 片段驅動的模型或 MMD 攝影機，從 MMD Editor 的 `Import Animation` 或拖放載入 VMD 時，會開啟確認對話框（`Time Editor is active`／正在使用 Time Editor）。

![向由 Time Editor 驅動的模型載入 VMD 時顯示的確認對話框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-prompt.png)

- 在 `Target`（目標）中選取由 Time Editor 驅動的模型或 `MMD Camera`，再按一下 `Add as Clip`（新增為剪輯），即可新增為片段。
- 若場景中有多個模型，也可以將目標切換為一般模型並選擇 `Import Normally`（正常匯入）。
- 只有一個目標時，勾選 `Automatically add clips when there is only one target`（只有一個目標時自動新增為剪輯），下次即可略過對話框直接新增為片段。

### 無法加入片段時 [#クリップを追加できないとき]

動畫圖層中的動作無法直接轉換為片段。請保留原本的場景，在另一個場景中載入模型，再透過 `Import VMD as Clip...` 加入 VMD。

若從指令碼等處直接呼叫一般 VMD 載入功能，無法寫入由片段驅動的模型或 MMD 攝影機。請使用選單的 `Import VMD as Clip...` 或透過 UI 載入。

## IK 的開／關 [#ikのオンオフ]

VMD 中包含的 IK 開／關切換也會一併載入。啟用 `Bake Motion`（烘焙動作）時，反映切換後的最終姿勢會成為關鍵影格；停用時，則會在 `mmdCcdIk.enabled` 上設定關鍵影格。

## 攝影機與燈光 [#カメラとライト]

載入攝影機的 VMD 後，會在 `mmd_camera` 上設定關鍵影格。若要在視埠中確認攝影機動作，請將顯示攝影機切換為 `mmd_camera`。若要手動製作攝影機動作，請按一下 `Animation`（動畫）頁面中的 `Create MMD Camera`（建立 MMD 攝影機）。場景中沒有 MMD 攝影機時會建立一個，已有時則會選取該攝影機的控制器。

![動畫頁面中的 Create MMD Camera 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-create-camera.png)

燈光的 VMD 會驅動 `mmd_light` 控制器。MMD Render 的自身陰影設定也會儲存在 `mmd_light` 中。詳情請參閱[算繪](/maya_mmd_tools/zh-TW/guides/rendering)。

## 套用 VPD 姿勢 [#vpdポーズを適用する]

VPD 檔案是透過拖放到 Maya 視窗來套用。

1. 在 Maya 中選取要套用姿勢的 MMD 模型（若場景中只有一個模型，未選取也會套用）。
2. 將時間軸移到要設定關鍵影格的影格。
3. 將 VPD 檔案拖放到 Maya 視窗中。

姿勢會套用並在目前影格設定關鍵影格。若場景中有多個 MMD 模型且都未選取，則會顯示警告且不會套用。

## 手動調整姿勢 [#ポーズを手で調整する]

開啟 `MMD > Animator Toolset` 後，即可透過 `Body`、`Finger`、`Morph`、`Display` 分頁的選取器選擇骨骼或 Morph 並調整姿勢與表情。關於顯示狀態切換、多選、Morph 同步編輯與設關鍵影格、重設姿勢與鏡像等詳細步驟，請參閱[動畫師工具組](/maya_mmd_tools/zh-TW/guides/animator-toolset)。

## 限制事項 [#制限事項]

- 支援基本的 MMD 綁定，但不支援具有複雜機關的模型。
- UV Morph 的動畫尚未經過驗證。
- 材質 Morph 在一般視埠顯示中，會以近似的顏色與不透明度呈現。
- 啟用 HumanIK 目標預覽或 HumanIK 控制骨架的模型無法載入 VMD。請先在 [HumanIK](/maya_mmd_tools/zh-TW/guides/humanik) 中執行 `Restore MMD Rig`（還原 MMD 綁定）。
- 從 UI 匯入時，若同時啟用 `Create MMD Control Rig`（建立 MMD 控制骨架）與 `Bake Motion`（烘焙動作），會以 `Bake Motion` 為優先，不會載入到控制骨架中。

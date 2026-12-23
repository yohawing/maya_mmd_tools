---
title: 載入第一個動畫
description: 將 VMD 動作套用到已載入的模型，並在時間軸上播放。
---
將 VMD 動作套用到已載入的模型，並在 Maya 的時間軸上播放。請先完成[載入第一個模型](/maya_mmd_tools/zh-TW/getting-started/first-model)。

## 載入 VMD 動作 [#vmdモーションを読み込む]

![匯入分頁中動畫頁面上的 VMD 檔案選擇與匯入按鈕。圖中 1 為 Browse...，圖中 2 為 Import Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-import.png)

1. 在 MMD Editor 上方的 `Current Model`（目前的模型）中，選擇要套用動作的模型。
2. 開啟 `Import`（匯入）分頁，並顯示 `Animation`（動畫）頁面。
3. 點選 `Animation Import (VMD)`（動畫匯入 (VMD)）中 `VMD File`（VMD 檔案）旁的 `Browse...`（瀏覽...）（圖中 1），然後選擇 VMD 檔案。
4. 點選 `Import Animation`（匯入動畫）（圖中 2）。
5. 在 Maya 的時間軸上播放。

匯入時，場景的影格速率會變更為 `Frame Rate`（影格速率）的設定值（預設為 30），時間軸的範圍也會配合動作長度進行設定。MMD 的動作以 30fps 為標準。

若 VMD 包含骨骼或表情（Morph）的關鍵影格，必須先選擇 `Current Model` 才能載入。

## 常用設定與其他載入方式 [#よく使う設定とその他の読み込み方]

在 `Animation`（動畫）頁面左側，可以切換載入時的選項。

![動畫頁面左側的載入選項。圖中 1 為 Bake Motion，圖中 2 為 Bake Physics，圖中 3 為 Clear Existing Motion](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-options.png)

- 若想讓複雜的動作更接近原本 MMD 中的動態，請啟用 `Bake Motion`（烘焙動作）（圖中 1）。若也想一併烘焙物理運算，請同時啟用 `Bake Physics`（烘焙物理）（圖中 2）。
- 在同一個模型上重新載入其他 VMD 時，啟用 `Clear Existing Motion`（清除現有動作）（圖中 3），就不會與先前的動作混在一起。

VMD 和 VPD 檔案也可以透過拖放到 Maya 視窗的方式載入。只包含攝影機或燈光關鍵影格的 VMD，不需選擇模型即可載入。關於設定的詳細說明、拖放規則、VPD 姿勢，以及攝影機與燈光的處理方式，請參閱[動畫](/maya_mmd_tools/zh-TW/guides/animation)。

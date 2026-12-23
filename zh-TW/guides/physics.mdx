---
title: 物理
description: 以 Bullet 驅動 PMX 的剛體與關節，進行即時播放、碰撞體檢查、數值編輯與烘焙。
---
以 Bullet 計算 PMX 模型的剛體與關節，讓頭髮和服裝動起來。可以選擇配合時間軸計算的即時播放，或是將結果保留為關鍵影格的烘焙，兩種方式皆可使用。

> **注意**：物理運算在效能與品質上有已知問題，精確度仍有限。視模型或動作而定，搖晃效果可能與 MMD 不同。

## 匯入剛體與關節 [#剛体とジョイントを読み込む]

在 `Import`（匯入）分頁的 `Import Physics`（匯入物理）啟用的狀態下匯入 PMX，就會建立剛體與關節。此設定預設為啟用。若模型不需要物理，請在匯入前取消勾選。

![匯入分頁模型頁面中的 Import Physics 核取方塊](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-import-option.png)

剛匯入時物理運算為關閉狀態。

## 即時播放 [#リアルタイムで再生する]

![物理運算分頁中的 Enable Physics 核取方塊](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-enable.png)

1. 開啟 `MMD > MMD Editor`，在 `Current Model`（目前模型）中選擇目標模型。
2. 開啟 `Physics`（物理運算）分頁。
3. 勾選 `Enable Physics`（啟用物理）。
4. 播放時間軸。

取消勾選即可停止物理運算。`Enable Physics` 只有在選取含有物理資料的模型時才能使用。

> **注意**：物理的開啟／關閉也會影響共用同一個物理世界的其他模型。

物理運算是從前一個狀態接續計算，因此若將時間軸往回拖曳，或跳到相距很遠的影格，模擬就會重設。確認結果時，請從起始影格開始連續播放。

## 檢查碰撞體 [#コライダーを確認する]

在 `Physics`（物理運算）分頁中勾選 `Show Colliders`（顯示碰撞體），剛體的形狀就會顯示在視埠中。若頭髮或服裝陷入身體，請檢查碰撞體的大小與位置。

![物理運算分頁中的 Show Colliders 核取方塊](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-show-colliders.png)

## 編輯剛體與關節的數值 [#剛体とジョイントの値を編集する]

在 `Physics`（物理運算）分頁中，可以透過仿照 PMX Editor 的項目來編輯剛體與關節的數值。

![物理運算分頁的剛體清單與剛體數值。圖中 1 為 Shape、2 為 Physics Mode、3 為 Related Bone、4 為 Collision Group、5 為 Non-collision Groups、6 為 Mass](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-rigid-body-values.png)

1. 在左側的 `Rigid Bodies`（剛體）或 `Joints`（關節）分頁中選擇項目。可以用下方的 `Search rigid bodies...`（搜尋剛體...）或 `Search joints...`（搜尋關節...）依名稱篩選。
2. 在右側表單中變更數值。
3. 點選右側窗格底部的 `Apply`（套用），將變更反映到場景中。若要取消變更，請點選 `Reset`（重設）。

剛體可以編輯 `Shape`（形狀）（圖中 1）、`Physics Mode`（物理模式）（圖中 2：`Bone`（追隨骨骼）・`Physics`（物理運算）・`Physics + Bone`（物理運算 + 骨骼））、`Related Bone`（關聯骨骼）（圖中 3）、`Collision Group`（碰撞群組）（圖中 4）、`Non-collision Groups`（非碰撞群組）（圖中 5）、`Mass`（質量）（圖中 6）、`Linear Damping`（移動阻尼）、`Angular Damping`（旋轉阻尼）、`Restitution`（反彈力）、`Friction`（摩擦力）等。關節可以編輯 `Joint Type`（關節類型）、連接的 `Rigid Body A`（剛體 A）・`Rigid Body B`（剛體 B）、移動與旋轉的上下限，以及彈簧的數值。

![物理運算分頁的關節清單與關節數值。圖中 1 為 Joint Type、2 為 Rigid Body A、3 為 Rigid Body B](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-joint-values.png)

套用的變更可以用 Maya 的復原功能還原。

## 烘焙物理 [#物理をベイクする]

若想將物理運算的結果保留為關鍵影格，請在匯入 VMD 時進行烘焙。

![動畫頁面的烘焙設定與匯入按鈕。圖中 1 為 Bake Motion、2 為 Bake Physics、3 為 Import Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-bake.png)

1. 開啟 `Import`（匯入）分頁的 `Animation`（動畫）頁面。
2. 勾選 `Bake Motion`（烘焙動作）（圖中 1）與 `Bake Physics`（烘焙物理）（圖中 2）。
3. 選擇 VMD，然後點選 `Import Animation`（匯入動畫）（圖中 3）。

烘焙後的關鍵影格可以當作一般動畫播放，因此不需要每次播放都計算物理運算。

若使用控制骨架（Control Rig），可以依照[手動調整由物理驅動的骨骼](/maya_mmd_tools/zh-TW/guides/control-rig#物理で動くボーンを手付けする)的步驟，將頭髮或裙子的動作轉換為控制器的關鍵影格。

## 限制事項 [#制限事項]

- 即時播放支援的關節類型僅有附彈簧的 6DOF（Spring 6DOF）。
- 不支援建立、複製或刪除剛體與關節。
- 不支援快取物理運算的結果。
- 不支援 PMX 2.1 的柔體（Soft Body）。
- 服裝與身體的碰撞，並不保證在所有模型與動作中都不會發生穿模。

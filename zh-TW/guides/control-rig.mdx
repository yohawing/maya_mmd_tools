---
title: 控制骨架
description: 為採用準標準骨骼結構的模型建立控制骨架，並使用 Maya 的控制器手動製作動作的步驟。
---
如果已經載入 VMD，請在建立骨架後[轉移動作](/maya_mmd_tools/zh-TW/guides/control-rig#リグ間でモーションを移す)。

> **注意**：控制骨架是實驗性功能，還原與烘焙存在已知問題。開始作業前請先儲存場景。

## 建立控制骨架 [#コントロールリグを作成する]

控制骨架可以在載入模型時建立，也可以在載入後從 `MMD > Manage Control Rig` 建立。

若要在載入時建立，請在 `Import`（匯入）分頁的 `Model`（模型）頁面勾選 `Create MMD Control Rig`（建立 MMD 控制骨架），再載入 PMX。骨架會自動連接到模型，之後載入的 VMD 會直接載入到控制骨架上。

![匯入分頁模型頁面中的 Create MMD Control Rig 核取方塊](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-import-option.png)

若要在載入後建立，請依照以下步驟進行設定。

![MMD 控制骨架管理視窗中的 Setup 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-setup.png)

1. 選擇 `MMD > Manage Control Rig`。若從[動畫師工具組](/maya_mmd_tools/zh-TW/guides/animator-toolset)開啟，請點選右下角的 `Manage rig`（骨架管理）。
2. 在上方的下拉式選單中選擇目標角色。如果清單中沒有，請點選 `Refresh`（重新整理）。
3. 點選 `Setup`（設定）。

## 在骨架之間轉移動作 [#リグ間でモーションを移す]

想用控制器編輯 MMD 骨骼上的動作，或想把編輯後的動作寫回骨骼時，需要在骨架之間轉換關鍵影格。這項操作稱為烘焙。

### v0.9.0 以後 [#v090以降]

1. 點選動畫師工具組右下角的 `Bake…`（烘焙…）。
2. 若要用控制器編輯，請選擇「MMD → 控制骨架」；若要將編輯結果寫回骨骼，請選擇「控制骨架 → MMD」。
3. 確認目標模型與開始、結束影格後，按下「烘焙」。

![在整合烘焙對話框中選擇 MMD → Control Rig 的畫面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-dialog.png)

骨架會以整個模型為單位切換。若要轉移整段動作，請指定從動作開頭到結尾的範圍。

### v0.8.5

在骨架管理視窗中選擇目標角色，並依轉換方向使用下列按鈕。

**要用控制器編輯時**，請點選 `Bake to Control Rig`。

![骨架管理畫面中將動作轉移到控制器的按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-control.png)

**要將編輯結果寫回骨骼時**，請點選 `Bake to MMD Rig`。寫回的動作可以依照[匯出](/maya_mmd_tools/zh-TW/guides/export)的步驟輸出為 VMD。

![骨架管理畫面中將動作寫回骨骼的按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-mmd.png)

## 手臂的 IK/FK 切換與範圍烘焙 [#腕のikfk切替と範囲ベイク]

這是 v0.9.0 以後的功能。依序旋轉肩膀與手肘來擺出姿勢的方式稱為 FK；移動手腕來決定手臂彎曲方式的方式稱為 IK。

### 以 IK/FK 切換手臂 [#腕をikfkで切り替える]

![啟用控制骨架時的 Animator Toolset，左右手臂旁顯示 IK 按鈕，右下角顯示 Manage rig 與 Bake… 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-arm-ik-picker.png)

1. 在 `Animator Toolset` 的身體選取器中，按下左臂或右臂的「IK」按鈕。
2. 會在維持目前姿勢的狀態下選取手腕控制器，同時啟用手臂 IK 一側的肩 P（Shoulder P）控制器會暫時隱藏。移動、旋轉手腕；若要改變手肘方向，請點選選取器上的上臂並旋轉。
3. 再次按下「IK」即可回到 FK，肩 P 控制器會恢復顯示，目前的姿勢會記錄為該影格的 FK 關鍵影格。手臂 IK 與 FK 的切換本身無法設定關鍵影格。

如果手臂伸成一直線無法彎曲，請先稍微旋轉上臂，再移動手腕。此外，上臂與大腿的控制器也會跟隨 IK 姿勢。

### 對手臂或腿部進行範圍烘焙 [#腕や脚を範囲ベイクする]

![在整合烘焙對話框中選擇 FK → IK 的畫面，用於指定要轉換的手臂／腿部與開始、結束影格](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-limb-bake.png)

1. 開啟「烘焙…」，選擇模型以及「FK → IK」或「IK → FK」。
2. 選擇要轉換的手臂或腿部，可以一次選擇多個部位。腿部會讓足 IK 與腳尖 IK 的開關狀態一致。
3. 確認「開始」與「結束」。若已在時間滑桿上選取區段，會填入該範圍；若未選取，則填入播放範圍。數值可以直接修改。
4. 按下「烘焙」後，指定範圍內的每個影格都會設定關鍵影格。請在視埠中連同區段前後一起播放，確認姿勢沒有突然變化。若在操作後立即執行，按一次「復原」即可取消。

> **注意**：對於手臂，以及沒有切換關鍵影格的腿部，IK 與 FK 的切換會影響到指定範圍之外。若要保留整段動作，請指定整段範圍。

「FK → IK」會保留原本的 FK 關鍵影格。若區段內已有 IK 關鍵影格，轉換會中止。「IK → FK」會更新區段內的 FK 關鍵影格。

將滑鼠移到畫面下方的訊息上，即可查看完整的錯誤內容。

以[Time Editor 的片段](/maya_mmd_tools/zh-TW/guides/animation)驅動動作時，無法執行會導致片段動作遺失的操作。如果需要切換骨架或烘焙，請在轉換為片段之前的場景中作業。

## 還原 MMD 骨架、刪除骨架 [#mmdリグを復元するリグを削除する]

若要將編輯過的動作保留在骨骼上，請先依照[在骨架之間轉移動作](/maya_mmd_tools/zh-TW/guides/control-rig#リグ間でモーションを移す)的步驟進行烘焙。

![骨架管理畫面中由左至右依序為設定、還原、刪除按鈕。圖中 1 為還原，2 為刪除](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-restore-delete.png)

若要保留控制骨架並恢復原本的連接，請點選 `Restore MMD rig`（圖中 1）。

若不再需要控制骨架本身，請點選 `Delete rig`（圖中 2）。這會先恢復原本的連接，再刪除控制骨架。

還原或刪除控制骨架時，未使用動畫層所做的編輯會遺失。動畫層上的編輯會保留。

建立物理控制器後，重新載入上次匯入的同一個 VMD 會取代上次的動作，並保留您自行新增的動畫層。

## 手動製作物理驅動骨骼的動作 [#物理で動くボーンを手付けする]

頭髮、裙子等由物理驅動的骨骼也可以建立控制器。此功能適用於已設定控制骨架的模型。

> **注意**：物理的開關也會影響共用同一個物理世界的其他模型。烘焙後，該物理世界的物理運算會停止。

### 使用物理控制器（v0.9.0 以後） [#物理コントローラーを使うv090以降]

![物理控制器的操作。圖中 1 為建立，2 為物理切換，3 為刪除](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-physics.png)

1. 在骨架管理的 `Physics Controls` 中按下 `Create`（圖中 1）。
2. 取消勾選 `Enable Physics`（圖中 2）。
3. 在視埠中移動控制器並設定關鍵影格。

若要將物理運算的動作保留為關鍵影格，請勾選圖中 2。接著在動畫師工具組的「烘焙…」中選擇「物理 → 控制器」，確認模型與範圍後按下「烘焙」。

若要刪除物理控制器，請按下圖中 3 的 `Delete`。已設定的關鍵影格會轉移到骨骼上。

### 使用物理控制器（v0.8.5） [#物理コントローラーを使うv085]

![舊版畫面的物理控制器操作。圖中 1 為建立，2 為物理切換，3 為烘焙](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-secondary.png)

在骨架管理的 `Create Controllers from Physics` 中，從圖中 1 建立控制器。要手動調整時，請取消勾選圖中 2。若要將目前播放範圍內的物理運算轉換為關鍵影格，請勾選圖中 2，再按下圖中 3 的 `Bake`。

## 限制事項 [#制限事項]

- 控制骨架是依據準標準骨骼結構建立的。
- 腿部旋轉，以及與骨骼變形（bone morph）連接發生衝突的骨骼，只能在控制骨架上操作。
- VMD 匯出有時無法用 VMD 曲線完全重現影格與影格之間的動作。此時會顯示警告，並指出差異最大的骨骼或變形（morph）。整數影格上的值保持一致。
- 從 UI 匯入時，若同時啟用 `Create MMD Control Rig`（建立 MMD 控制骨架）與 `Bake Motion`（烘焙動作），會以 `Bake Motion` 為優先。
- HumanIK 與 MMD 控制骨架無法同時編輯同一個模型。

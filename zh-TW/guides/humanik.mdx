---
title: HumanIK
description: 說明如何使用 Maya 的 HumanIK，將動作重新定向（retarget）到 MMD 模型。
---
使用 Maya 的 HumanIK，將某個 MMD 模型的動作重新定向到另一個體型不同的 MMD 模型。操作會在從 `MMD > HumanIK (Experimental)` 開啟的 `HumanIK (Experimental)` 視窗中進行。

> **注意**：使用 HumanIK 進行重新定向是實驗性功能，主要以已匯入的 MMD 模型之間互相重新定向為前提。開始作業前，請先儲存場景。

以下將帶有動作的模型稱為「來源」，將接收動作的模型稱為「目標」。

## 設定模型 [#モデルをセットアップする]

將來源與目標模型設定為可供 HumanIK 使用。

![HumanIK (Experimental) 視窗中的 Set Up Selected Model 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-setup.png)

1. 匯入來源模型與 VMD 動作，接著匯入目標模型。
2. 選擇 `MMD > HumanIK (Experimental)`。
3. 在 Maya 中選取來源模型，然後點選 `Set Up Selected Model`（設定所選模型）。
4. 以相同步驟設定目標模型。

設定完成的模型會顯示在 `Character`（角色）與 `SOURCE` 的清單中。

## 預覽動作 [#モーションをプレビューする]

![HumanIK (Experimental) 視窗中的 SOURCE 選擇欄](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-preview.png)

1. 在 `Character`（角色）中選擇目標模型。
2. 在 `SOURCE` 中選擇來源模型。

來源與目標隨即連接，播放時間軸時，目標會依照來源的動作移動。在 `SOURCE` 中選擇 `(none)`（(無)）即可解除連接。

`SOURCE` 也可以指定場景中已完成角色定義的 HumanIK 角色。

## 烘焙動作 [#モーションをベイクする]

將預覽中確認過的動作保留為目標的關鍵影格。

![HumanIK (Experimental) 視窗的烘焙設定。圖中 1 為 Start，2 為 Bake to Control Rig，3 為 Bake to MMD Rig，4 為 Execute Bake](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-bake.png)

1. 在 `Bake`（烘焙）區段中，於 `Start`（開始）（圖中 1）與 `End`（結束）指定要烘焙的影格範圍（若區段已收合，請點選 `Bake` 展開）。
2. 選擇烘焙目的地。

    | 編號 | 烘焙目的地 | 說明 |
    | --- | --- | --- |
    | 2 | `Bake to Control Rig`（烘焙到控制骨架） | 在 HumanIK 的控制骨架上設定關鍵影格。需事先使用 `Create Control Rig`（建立控制骨架）建立控制骨架。烘焙後，在執行 `Restore MMD Rig`（還原 MMD 骨架）之前仍可繼續編輯。 |
    | 3 | `Bake to MMD Rig`（烘焙到 MMD 骨架） | 在目標的 MMD 骨骼上設定關鍵影格（預設）。足部 IK 也會一併烘焙，完成後預覽隨即結束。 |

3. 點選 `Execute Bake`（執行烘焙）（圖中 4）。

烘焙到 MMD 骨架的動作，可依照[匯出](/maya_mmd_tools/zh-TW/guides/export)的步驟輸出為 VMD。

## 還原 MMD 骨架 [#mmdリグを復元する]

![HumanIK (Experimental) 視窗中的 Restore MMD Rig 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-restore.png)

完成 HumanIK 的作業後，請點選 `Restore MMD Rig`（還原 MMD 骨架）。HumanIK 的控制骨架與目標預覽會隨即結束，暫時解除的 MMD 足部 IK、賦予及約束連接也會恢復原狀。HumanIK 的角色定義則會保留。

> **注意**：請勿從大綱視窗（Outliner）等處直接刪除 HumanIK 正在使用的節點。解除狀態時，請務必使用 `Restore MMD Rig`。

## 限制事項 [#制限事項]

- 可設定為目標（`Character`（角色））的，僅限已匯入的 MMD 模型。
- 設定時會調整 T 姿勢，但視模型而定，手臂角度等處可能仍會殘留些微偏差（即使出現警告，處理仍會繼續）。
- 已啟用目標預覽或 HumanIK 控制骨架的模型無法匯入 VMD。若要匯入，請先執行 `Restore MMD Rig`（還原 MMD 骨架）。
- HumanIK 與 MMD 控制骨架無法同時編輯同一個模型。

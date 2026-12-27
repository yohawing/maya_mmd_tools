---
title: 動畫師工具組
description: 使用 Animator Toolset 的身體、手指、Morph 與顯示框選取器調整姿勢與表情的步驟。
---
`MMD > Animator Toolset` 是透過視覺化選取器直覺選擇骨骼、手指與表情（Morph），並調整姿勢和表情的視窗。它是獨立於 MMD Editor 的可停靠視窗，可常駐在視埠旁進行動畫製作。

在已啟用控制骨架的模型上，選取器的選擇與姿勢操作會自動切換到控制骨架的控制器。

![Animator Toolset 的整體畫面（Body 分頁）](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset.png)

## 切換目標模型與顯示狀態 [#対象モデルと表示を切り替える]

視窗上方可切換操作對象模型以及視埠中的顯示狀態。

- **模型選擇**：從上方的下拉式選單選擇目標 MMD 模型。新增或刪除模型後，點選右側的重新整理按鈕更新清單。
- **`Visibility`（顯示）**：由左至右排列著 `Mesh`（網格）、`Joints`（骨骼）、`Colliders`（碰撞體）與 `Control Rig`（控制骨架）4 個圖示按鈕。每次點選都會依序切換**顯示 → 參考（不可選取） → 隱藏** 3 種狀態。`Control Rig` 僅在選取已建立控制骨架的模型時才會啟用。

## 在 Body 分頁中選擇身體骨骼 [#bodyタブで体のボーンを選ぶ]

在 `Body`（身體）分頁中，可從人形身體選取器選擇身體各部位對應的骨骼或控制器。

- **點選選擇**：以滑鼠左鍵點選部位即可選取對應的骨骼或控制器；點選背景即可取消選取。
- **多選與框選**：按住 `Shift` 點選或拖曳可加入選取，按住 `Ctrl` 點選或拖曳可從選取中移除。從背景拖曳可框選矩形範圍內的多個部位。
- **全選與清除**：點選選取器中的 `ALL` 可選取模型的所有骨骼，點選 `Clear` 可取消選取。
- **切換至手指選取器**：點選選取器上的左手或右手區域即可切換到 `Finger` 分頁。
- **IK 開／關**：腳邊左右的 `IK` 按鈕可切換腳部 IK 開關，並在目前影格設定關鍵影格。啟用控制骨架時，左右手臂旁也會顯示 `IK` 按鈕，可切換手臂的 IK 與 FK（詳情請參閱[控制骨架](/maya_mmd_tools/zh-TW/guides/control-rig#腕をikfkで切り替える)）。

## 在 Finger 分頁中選擇手指 [#fingerタブで指を選ぶ]

在 `Finger`（手指）分頁中，可依部位點選或拖曳選取左右手的指關節。與 `Body` 分頁相同，支援 `Shift` 加入選取、`Ctrl` 排除選取，以及從背景拖曳框選。

![Animator Toolset 的 Finger 分頁](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-finger.png)

點選左上角的 `‹ Back to Body` 即可回到 `Body` 分頁。

## 在 Morph 分頁中調整表情 [#morphタブで表情を調整する]

在 `Morph`（Morph）分頁中，可從清單選擇表情或變形 Morph，並透過滑桿即時調整數值。

![Animator Toolset 的 Morph 分頁](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-morph.png)

- **切換顯示模式**：透過上方下拉式選單在 `Normal`（依眉、眼、口、其他分類）與 `Display frames`（依 PMX 顯示框分類）之間切換。
- **搜尋 Morph**：點選右上角的放大鏡圖示即可展開搜尋欄並依名稱篩選。即使收起搜尋欄，只要篩選條件生效，圖示仍會維持醒目顯示。
- **多選與同步編輯**：點選列即可選取，按住 `Ctrl` 點選可個別增減選取，按住 `Shift` 點選可範圍選取。選取多列後拖曳滑桿，相同數值會同時套用到所有選取的 Morph。
- **設定關鍵影格**：選取 Morph 列後，按下 Maya 的設關鍵影格快速鍵（預設為 `S`），即可在目前的動畫圖層上設定關鍵影格。

## 在 Display 分頁中從顯示框選擇 [#displayタブで表示枠から選ぶ]

在 `Display`（顯示框）分頁中，PMX 的顯示框架構會以樹狀清單呈現。點選項目即可選取對應的骨骼或控制器。

![Animator Toolset 的 Display 分頁](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-display.png)

`Display` 分頁為唯讀選取器。若要新增顯示框或重新排序項目，請使用[編輯模型](/maya_mmd_tools/zh-TW/guides/editing#表示枠を編集する)中的 `Display Pane`（顯示框）分頁。

## 重設姿勢、鏡像與烘焙 [#ポーズのリセットミラーとベイク]

視窗下方排列著姿勢調整與控制骨架相關操作的按鈕。

- **`Reset Pose`（重設姿勢）**：左下角的旋轉箭頭圖示（於 `Body` 與 `Finger` 分頁顯示）。將選取的骨骼或控制器恢復至初始姿勢；未選取任何項目時則重設整個模型。
- **`Mirror`（鏡像）**：左下角的左右翻轉圖示（於 `Body` 與 `Finger` 分頁顯示）。將所選骨骼或控制器的姿勢左右鏡像到另一側。如果另一側已有關鍵影格，則在目前影格設定關鍵影格。關鍵影格位於動畫圖層時，會寫入所選的圖層；未選擇圖層時，寫入原有關鍵影格所在的圖層。
- **`Manage rig`（骨架管理）**：開啟控制骨架管理視窗。
- **`Bake…`（烘焙…）**：開啟整合烘焙對話框，執行 MMD 與控制骨架之間的轉換、手臂與腿部的 `FK → IK`／`IK → FK` 範圍烘焙，以及將物理烘焙至控制器。詳細步驟請參閱[控制骨架](/maya_mmd_tools/zh-TW/guides/control-rig)。

視窗最下方的狀態列會顯示最近一次的操作結果或錯誤訊息。將滑鼠游標移到文字上，即可在工具提示中查看完整內容。

## 限制事項 [#制限事項]

- 選取器的各個部位對應 MMD 的標準與準標準骨骼構成。若模型缺少對應骨骼，部分區域可能無法選取。
- `Display` 分頁為唯讀檢視。變更顯示框構成請前往 MMD Editor 的 `Display Pane` 分頁。
- 手臂 IK／FK 切換與 `Bake…` 的各項烘焙操作，僅適用於已設定控制骨架的模型。

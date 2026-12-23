---
title: 功能支援一覽
description: 各項模型與動畫功能的支援狀況，以及 MMD 選單的構成。
---
本頁彙整 PMX・PMD 模型與 VMD・VPD 動畫各項功能的支援狀況。本工具目前為 Alpha 版，支援範圍日後可能會有所變動。執行環境與已知限制請參閱[相容性](/maya_mmd_tools/zh-TW/reference/compatibility)。

圖例：✅ 支援 · ℹ️ 部分支援／有限制 · 🧪 實驗性

## 模型（PMX・PMD） [#モデルpmxpmd]

| 功能 | 狀態 | 備註 |
| --- | --- | --- |
| [網格](/maya_mmd_tools/zh-TW/guides/import-model#sdefqdefの扱い) | ℹ️ | SDEF・QDEF 會以近似方式匯入，變形效果相當於 BDEF4。追加 UV 會以中繼資料的形式保留。 |
| [材質・紋理](/maya_mmd_tools/zh-TW/guides/rendering) | ℹ️ | 僅限 DirectX 11。請在視埠的`Renderer > MMD Render`中切換。 |
| Maya 名稱解析 | ✅ | 將名稱轉換為 Maya 可用的名稱。若圖片無法顯示，請[修復紋理路徑](/maya_mmd_tools/zh-TW/guides/import-model#非asciiのテクスチャパスを修復する)。 |
| 骨骼・骨架・綁定（IK・付與・局部軸） | ℹ️ | 支援 PMX 2.0 基本的 IK、付與、軸、物理後變形等功能。複雜的綁定有已知問題。 |
| [顯示框](/maya_mmd_tools/zh-TW/guides/editing#表示枠を編集する) | ✅ | 可編輯顯示框的名稱、特殊框，以及骨骼／形態鍵項目。 |
| 形態鍵（頂點・骨骼・材質・群組・UV） | ℹ️ | 支援頂點、骨骼、材質、群組。PMX 2.0 的 UV／追加 UV 形態鍵（type 3～7）會保留中繼資料，但不會反映到 Maya 的 UV 集。 |
| [物理（剛體・關節）](/maya_mmd_tools/zh-TW/guides/physics#剛体とジョイントの値を編集する) | ℹ️ | 效能與品質有已知問題。尚不支援建立、複製、刪除等操作。 |
| 匯出 | 🧪 | PMX 2.0 匯出功能為實驗性，尚未在各種模型上完成驗證。PMD 僅支援匯入。 |

## 動畫（VMD・VPD） [#アニメーションvmdvpd]

| 功能 | 狀態 | 備註 |
| --- | --- | --- |
| [骨骼動畫](/maya_mmd_tools/zh-TW/guides/animation) | ℹ️ | 支援基本的 MMD 綁定，但不支援複雜的機關。烘焙處理使用 [mmd-anim](https://github.com/yohawing/mmd-anim)。亦支援作為 Time Editor 片段載入並與表情片段併用。 |
| VPD | ✅ | 可透過拖放匯入。 |
| 形態鍵動畫 | ℹ️ | UV 形態鍵尚未驗證。材質形態鍵會反映在標準材質的預覽（以近似方式顯示顏色與不透明度）以及 MMD Render 中。 |
| 攝影機動畫 | ✅ | 建立`mmd_camera`並設定關鍵影格。燈光則透過`mmd_light`控制器來驅動。 |
| IK 開／關影格 | ℹ️ | 支援匯入與烘焙。執行階段烘焙會反映到最終姿勢；綁定模式則會在`mmdCcdIk.enabled`上設定關鍵影格。 |
| 物理 | ℹ️ | 支援以 Bullet 進行即時運算與烘焙。剛匯入時預設為關閉，可在`Physics`（物理運算）分頁中開啟。精準度仍有限。 |
| [HumanIK・重定向](/maya_mmd_tools/zh-TW/guides/humanik) | 🧪 | 可在 MMD 模型之間轉移動作。 |
| [控制骨架](/maya_mmd_tools/zh-TW/guides/control-rig) | 🧪 | 可選擇產生基於準標準骨骼結構的控制骨架。還原與烘焙有已知問題。 |
| 匯出 | 🧪 | 支援 VMD（角色・攝影機・燈光）與 VPD。角色僅支援烘焙匯出，攝影機支援`Bake Timeline`與`Preserve Keys`。尚不支援自陰影。 |

## MMD 選單 [#mmdメニュー]

啟用外掛程式後，Maya 的選單列會新增`MMD`選單。

| 項目 | 內容 |
| --- | --- |
| `MMD Editor` | 開啟主視窗，可進行匯入、匯出，以及編輯材質、骨骼、形態鍵、顯示框與物理運算。 |
| `Repair Texture Paths` | 修復目前模型中無法顯示的紋理路徑。 |
| `Tools` | 額外工具的子選單。內含以字典轉換 MMD 名稱的`Translate MMD Names`，以及將 VMD 作為片段處理的`Time Editor`（`Import VMD as Clip...`、`Convert Animation to Clip`）。 |
| [`Animator Toolset`](/maya_mmd_tools/zh-TW/guides/animator-toolset) | 開啟用於調整姿勢與形態鍵的工具組。 |
| `Manage Control Rig` | 開啟控制骨架的管理視窗（實驗性）。 |
| `HumanIK (Experimental)` | 開啟使用 HumanIK 進行重定向的視窗（實驗性）。 |

操作步驟可從[依目的分類的指南](/maya_mmd_tools/zh-TW/guides)中查找。若出現錯誤，請至[疑難排解](/maya_mmd_tools/zh-TW/reference/troubleshooting)確認症狀。

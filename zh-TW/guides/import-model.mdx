---
title: 匯入模型
description: 說明 PMX・PMD 模型的匯入設定、從範本新建模型，以及名稱轉換與材質貼圖修復的步驟。
---
本頁整理匯入 PMX・PMD 模型時的設定，以及工具在匯入時自動執行的名稱轉換與材質貼圖修復。基本的匯入步驟請參閱[載入第一個模型](/maya_mmd_tools/zh-TW/getting-started/first-model)。

若要以 MMD Render 顯示，請在匯入模型前，先將 Viewport 2.0 的算繪引擎切換為 DirectX 11。設定方式請參閱[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)與[算繪](/maya_mmd_tools/zh-TW/guides/rendering)。

## 選擇匯入設定 [#インポート設定を選ぶ]

設定位於 `MMD > MMD Editor` 的 `Import`（匯入）分頁中，排列在 `Model`（模型）頁面的左側。變更後的值會被儲存，之後的匯入與拖放匯入也會沿用。

![匯入分頁中模型頁面左側的設定。編號與下表對應](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-settings.png)

| 編號 | 設定 | 內容 |
| --- | --- | --- |
| 1 | `Scale`（縮放比例） | 匯入時套用到模型的倍率。 |
| 2 | `Use Namespace`（使用命名空間） | 為每個模型建立 Maya 的命名空間，避免名稱衝突。勾選 `Custom namespace`（自訂 namespace）即可指定名稱，留空時會自動產生。 |
| 3 | `New File`（新增檔案） | 在匯入前建立新的場景。 |
| 4 | `Create MMD Control Rig`（建立 MMD 控制骨架） | 匯入後建立控制骨架（實驗性功能）。詳情請參閱[控制骨架](/maya_mmd_tools/zh-TW/guides/control-rig)。 |
| 5 | `Separate Meshes by Material`（依材質分割網格） | 依材質分別匯入為不同的網格。 |
| 6 | `Auto-resolve textures`（自動修復材質貼圖） | 自動修復包含非 ASCII 字元的材質貼圖路徑。預設為啟用。 |
| 7 | `Import Physics`（匯入物理） | 根據 PMX 的物理資料建立剛體與關節。預設為啟用。 |

若要多次匯入同一個模型，或場景中已有同名節點，請啟用 `Use Namespace`。若模型包含註解（例如使用條款），匯入後會以對話框顯示。

## 從範本建立新模型 [#テンプレートから新しいモデルを作る]

不需匯入 PMX 檔案，即可從內建的範本建立新的 MMD 模型。

![匯入分頁中模型頁面上的 New MMD Model 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-new-model.png)

1. 在 `Import`（匯入）分頁的 `Model`（模型）頁面中，點選 `New MMD Model`（新建 MMD 模型）。
2. 在 `Template`（範本）中選擇 `1ボーン1Cube` 或 `準標準ボーン`。
3. 輸入 `Model Name (JP)`（模型名稱 (JP)）與 `Model Name (EN)`（模型名稱 (EN)），然後點選 `OK`。

![New MMD Model 對話框，用於選擇範本並輸入日文與英文模型名稱](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-create-dialog.png)

建立的模型會被設為 `Current Model`（目前模型）。接著可依照[編輯模型](/maya_mmd_tools/zh-TW/guides/editing)的步驟編輯材質、骨骼、表情（Morph）等。

## 名稱轉換 [#名前の変換]

Maya 的節點名稱無法使用日文等字元。因此，骨骼、材質、表情等名稱在匯入時會透過字典轉換為英文名稱；字典中沒有的名稱，則會轉換為使用雜湊值的安全名稱。原本的 PMX 名稱會與節點名稱分開保存，可在 MMD Editor 的各分頁中以 `Japanese Name`（日文名稱）與 `English Name`（英文名稱）確認與編輯。

若想在匯入後重新批次設定英文名稱，請使用 `MMD > Tools > Translate MMD Names`。

![在 Translate MMD Names 對話框中使用標準名稱字典顯示轉換預覽的畫面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-translate-names.png)

1. 若場景中有多個 MMD 模型，請在 Maya 中選取目標模型（場景中只有一個模型時會自動選取）。
2. 選擇 `MMD > Tools > Translate MMD Names`。
3. 在 `Dictionary CSV` 中指定字典 CSV。預設值為內建的標準名稱字典。
4. 點選 `Preview`，確認變更內容。
5. 偵測到變更時，`Apply` 會變為可用。點選 `Apply` 套用變更。

啟用 `Also rename Maya nodes` 後，大綱視窗（Outliner）中的節點名稱也會改為安全且唯一的名稱。套用的變更可以透過一次復原還原。

## 修復非 ASCII 的材質貼圖路徑 [#非asciiのテクスチャパスを修復する]

包含日文等字元的材質貼圖路徑，可能會導致 Maya 無法讀取而不顯示材質貼圖。啟用 `Auto-resolve textures`（自動修復材質貼圖）時，匯入過程會將相關材質貼圖複製為英數字名稱的檔案，並重新指定給材質。原始檔案不會被變更。

若有無法自動修復的材質貼圖，匯入後會開啟 `Some textures can't be displayed`（有無法顯示的材質貼圖）對話框。

![列出無法顯示的材質貼圖的對話框，紅框處為 Fix all 按鈕](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-repair-textures.png)

1. 在清單中確認有問題的材質貼圖及原因。選取某一列即可顯示完整路徑。
2. 點選 `Fix all`（全部修復）。各檔案會以英數字名稱複製到目前 Maya 專案的 `sourceimages` 資料夾，並重新指定。
3. 若想確認複製目的地，請點選 `Open folder`（開啟資料夾）。

若想在匯入後重新修復，請先在 MMD Editor 中將目標模型設為 `Current Model`（目前模型），再選擇 `MMD > Repair Texture Paths`。

> **注意**：指向模型資料夾以外的路徑、不存在的檔案，以及不支援格式的檔案皆無法修復。原因會顯示在對話框的 `Problem`（問題）欄中。

## SDEF・QDEF 的處理方式 [#sdefqdefの扱い]

PMX 的 SDEF・QDEF 權重會以相當於 BDEF4 的線性蒙皮權重匯入。由於不會重現 SDEF・QDEF 特有的變形，依模型與動作的組合不同，關節周圍的網格可能會看起來變細。匯出時也會以 BDEF4 輸出。

## 限制事項 [#制限事項]

- PMD 僅支援匯入。匯出僅支援 PMX 2.0。
- 追加 UV 會以中繼資料保存，但不會反映到 Maya 的 UV 集。
- 不支援 PMX 2.1 的翻轉表情（Flip Morph）、衝量表情（Impulse Morph）與軟體（Soft Body）。
- 對於具有複雜骨架的模型，IK 與賦予（付与）的行為存在已知問題。

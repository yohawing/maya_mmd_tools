---
title: 安裝
description: 從下載發行版 ZIP、啟用外掛程式、設定 DirectX 11，到更新與解除安裝的步驟。
---
取得發行版 ZIP 後，以拖放方式安裝到 Maya，再啟用外掛程式。本頁也說明以 MMD 著色器顯示所需的 DirectX 11 設定，以及更新與解除安裝的步驟。

## 系統需求 [#システム要件]

- Maya：2024～2027
- 作業系統：Windows 11 / macOS
- Python：3.10 以上（Maya 2024～2027 內建）

發行版內含適用於 Maya 2024～2027 的 Windows 二進位檔，以及支援 Apple Silicon 與 Intel 的 macOS 通用二進位檔。macOS 版 Maya 中的實機驗證尚未完成。詳情請參閱[相容性](/maya_mmd_tools/zh-TW/reference/compatibility)。

## 下載檔案 [#ファイルをダウンロードする]

1. 從 [GitHub 發行頁面](https://github.com/yohawing/maya_mmd_tools/releases)下載最新版的 `maya_mmd_tools-*.zip`。從儲存庫頁面的 `Code > Download ZIP` 取得的 ZIP 不含外掛程式二進位檔，無法安裝。
2. 將 ZIP 檔解壓縮到暫存資料夾。

## 以拖放方式安裝 [#ドラッグドロップでインストールする]

1. 啟動 Maya。
2. 將解壓縮後資料夾中的`drag_drop_install.py`拖放到 Maya 的視埠（viewport）中。
3. 在安裝完成對話框中確認複製目的地資料夾與模組檔案，然後按一下`OK`。
4. 重新啟動 Maya。

安裝程式會將 Maya MMD Tools 的整組檔案複製到 Maya 使用者`modules`資料夾內的`maya_mmd_tools`資料夾，並在同一個`modules`資料夾中建立`maya_mmd_tools.mod`。安裝完成後，安裝程式也會嘗試在當前工作階段載入外掛程式；若未出現`MMD`選單，請重新啟動 Maya。

## 啟用外掛程式 [#プラグインを有効にする]

1. 啟動 Maya。若已啟動，請重新啟動。
2. 開啟`Windows > Settings/Preferences > Plug-in Manager`（外掛程式管理器）。
3. 找到`mmd_tools_plugin.py`。
4. 勾選`Loaded`（載入）。若要在 Maya 啟動時自動載入，也請勾選`Auto load`（自動載入）。

## 確認安裝結果 [#インストールを確かめる]

若 Maya 的選單列中新增了`MMD`選單，且其中有`MMD Editor`，即表示安裝完成。選擇`MMD > MMD Editor`即可開啟 MMD Editor 視窗。

MMD Editor 的顯示語言可在`Settings`（設定）分頁（圖中 1）的`Language`（語言）（圖中 2）切換。預設值為日文。

![MMD Editor 設定分頁中的語言切換。圖中 1 為 Settings 分頁，圖中 2 為 Language](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/installation-language.png)

## 將視埠設為 DirectX 11 [#ビューポートをdirectx-11にする]

以 MMD 著色器繪製（MMD Render）僅支援 Windows 上的 DirectX 11。維持 OpenGL 仍可載入模型，但無法以 MMD Render 顯示。若要使用 MMD Render，請在載入模型前完成以下設定。

1. 開啟 Maya 的偏好設定（Preferences）。
2. 將`Display > Viewport 2.0`（英文 UI 中的名稱）的`Rendering engine`（算繪引擎）設為`DirectX 11`。
3. 重新啟動 Maya。

切換顯示方式的方法請參閱[算繪](/maya_mmd_tools/zh-TW/guides/rendering)。

## 更新 [#更新する]

解壓縮新版本的 ZIP，依相同步驟將`drag_drop_install.py`拖放到 Maya 的視埠，然後重新啟動 Maya。安裝程式會先刪除`modules`資料夾內現有`maya_mmd_tools`資料夾的內容，再複製新檔案，並重新寫入`maya_mmd_tools.mod`。

## 解除安裝 [#アンインストールする]

本工具沒有專用的解除安裝程式。請依以下步驟刪除。

1. 在外掛程式管理器中，取消勾選`mmd_tools_plugin.py`的`Loaded`（載入）與`Auto load`（自動載入）。
2. 結束 Maya。
3. 從 Maya 使用者`modules`資料夾中刪除`maya_mmd_tools`資料夾與`maya_mmd_tools.mod`。

`modules`資料夾的位置可透過安裝完成對話框中顯示的路徑確認。

接下來請前往[載入第一個模型](/maya_mmd_tools/zh-TW/getting-started/first-model)。

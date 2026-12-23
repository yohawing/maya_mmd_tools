---
title: 開發環境
description: 從原始碼建置、測試、lint 及確認文件的步驟。
---
本頁說明如何從儲存庫的原始碼建置 Maya MMD Tools 並執行測試。如果只是要使用工具，請前往[安裝](/getting-started/installation)。

## 準備環境 [#環境を用意する]

開發時會使用下列工具。

- Maya 2024～2027（測試以 `mayapy` 執行）
- [uv](https://docs.astral.sh/uv/)（以 `uvx nox` 執行任務）
- CMake 與 Maya devkit（建置 C++ 外掛時需要）
- Rust 與 Cargo（建置 `mmd-anim` 的原生函式庫時需要）

儲存庫使用 Git LFS 與子模組。複製儲存庫後，請初始化子模組。

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

Maya 的安裝位置會依序參照環境變數 `MAYA_LOCATION_<版本>`（例如：`MAYA_LOCATION_2024`）與 `MAYA_LOCATION`；若皆未設定，則使用各作業系統的標準安裝位置。

## 儲存庫結構 [#リポジトリの構成]

| 路徑 | 內容 |
| --- | --- |
| `mmd_tools/` | Python 套件本體，分為 `core`、`io`、`converters`、`ui` 等部分。 |
| `plug-ins/` | Maya 外掛的進入點 `mmd_tools_plugin.py`，以及各 Maya 版本的 C++ 外掛。 |
| `cpp/` | C++ 外掛 `mmd_tools_cpp` 的原始碼。 |
| `external/mmd-anim/` | MMD 動畫評估函式庫 [mmd-anim](https://github.com/yohawing/mmd-anim) 的子模組。 |
| `tests/` | 單元測試、整合測試與 GUI 測試的測試案例和 fixture。 |
| `tools/` | Nox 任務的實作與驗證用腳本等開發工具。 |
| `docs/`、`docs-site/` | 本文件的內文與網站設定。 |
| `noxfile.py` | 建置與驗證任務的共通入口。 |

## 使用 Nox 執行任務 [#noxでタスクを実行する]

建置與驗證任務都整理在 `noxfile.py` 中。Nox 不會建立虛擬環境，而是呼叫 `mayapy`、CMake、Cargo 等既有工具。

```sh
# 不啟動 Maya 的單元測試（與 CI 相同）
uvx nox -s ci_unit

# 使用 mayapy 執行單元測試
uvx nox -s tests

# 使用 mayapy 執行整合測試
uvx nox -s tests -- --type integration

# Maya 圖形介面測試
uvx nox -s gui_tests

# 建置 mmd-anim FFI 並確認 Python 能載入
uvx nox -s ffi_build
uvx nox -s native_smoke

# 建置 C++ 外掛程式並確認 mayapy 能載入
uvx nox -s cpp_build -- --maya 2024 --config Debug
uvx nox -s maya_smoke -- --maya 2024 --config Debug

# 一併驗證 C++ 與原生程式碼路徑
uvx nox -s cpp_verify -- --maya 2024 --config Debug

# 使用 mayapy 擷取離屏視埠畫面
uvx nox -s maya_viewport_capture -- --maya 2024
```

`tests` session 可以用 `--test` 縮小執行範圍。未指定 Maya 版本時會使用 2024。可用的 session 清單可透過 `uvx nox --list` 確認。

## 測試種類 [#テストの種類]

| 種類 | 位置 | 內容 |
| --- | --- | --- |
| 單元測試 | `tests/unit/` | 確認個別模組的行為。不依賴 Maya 的測試也會在 CI 中執行。 |
| 整合測試 | `tests/integration/` | 在 `mayapy` 上確認匯入、轉換等一連串的處理。 |
| GUI 測試 | `tests/gui/` | 啟動 Maya，操作 MMD Editor 等 UI 來進行確認。 |

涉及匯入、骨架（rig）或繪製的變更，請在單元測試通過後，也在 Maya 上確認實際行為。

## 執行 lint [#lintを実行する]

lint 使用 Ruff。由於 `pyproject.toml` 已啟用自動修正，請只針對變更過的檔案執行。

```sh
ruff check <已修改的檔案>
```

CI 會執行不改寫檔案的 `ruff check --no-fix .`。

## 編輯文件 [#ドキュメントを編集する]

內文位於 `docs/`，網站設定位於 `docs-site/blume.config.ts`。請在 `docs-site` 中安裝相依套件後，執行下列指令。

```sh
cd docs-site
npm ci
npm run dev
npm run check
npm run build
```

`npm run dev` 會啟動開發伺服器，`npm run check` 會檢查網站，`npm run build` 會產生靜態網站。

文件以日文（`docs/` 根目錄下）為正本，英文（`docs/en/`）、簡體中文（`docs/zh-CN/`）與繁體中文（`docs/zh-TW/`）的翻譯由 Blume 管理。更新日文內文後，請執行下列指令檢查差異並更新翻譯。

```sh
cd docs-site
npm run translate:check
npm run translate
```

執行 `npm run translate` 後會自動執行 `translation-assets.mjs`，修正翻譯頁面中的圖片路徑。

## 文件用螢幕截圖 [#ドキュメント用スクリーンショット]

變更 UI 後，可以在背景啟動 Maya，將 UI 螢幕截圖一次重新拍攝到 `docs/assets/screenshots/ui/`。

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

拍攝對象由 `tools/maya_gui/docs_shots.json` 管理。若要變更拍攝時使用的模型，請以 `--model` 指定 PMX 檔案。

在各項目的 `marks` 中列出英文 UI 的標示（按鈕名稱、核取方塊名稱等），就會以紅框圈出該元件，並依排列順序標上編號。在 `crop` 中列出標示，則只會裁切出包含這些元件的範圍。UI 一律以英文拍攝。

在 `steps` 中列出英文 UI 的標示，就會依序點擊並逐格拍攝，儲存為 `<name>.gif`。產生 GIF 需要 ffmpeg。由於點擊會改變 UI 狀態，`steps` 的項目請排在同一視窗的靜態圖之後。無法指定會開啟對話框的操作。

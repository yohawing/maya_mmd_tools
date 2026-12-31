---
title: 開發環境
description: 從原始碼建置、測試、lint 及確認文件的步驟。
---
本頁說明如何從原始碼建置 Maya MMD Tools 並執行測試。如果只是要使用工具，請前往[安裝](/maya_mmd_tools/zh-TW/getting-started/installation)。

## 準備環境 [#環境を用意する]

開發時會使用下列工具。

- Maya 2024～2027（測試以 `mayapy` 執行）
- [uv](https://docs.astral.sh/uv/)（以 `uvx nox` 執行任務）
- CMake 與 Maya devkit（建置 C++ 外掛時需要）
- Rust 與 Cargo（建置 `mmd-anim` 的原生函式庫時需要）

複製儲存庫後，請取得 Git LFS 的檔案並初始化子模組。

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

Maya 的安裝位置會依序參照環境變數 `MAYA_LOCATION_<版本>`（例如：`MAYA_LOCATION_2024`）與 `MAYA_LOCATION`；若皆未設定，則使用作業系統的標準安裝位置。

## 儲存庫結構 [#リポジトリの構成]

| 路徑 | 內容 |
| --- | --- |
| `mmd_tools/` | Python 套件本體（`core`、`io`、`converters`、`ui` 等）。 |
| `plug-ins/` | Maya 外掛的進入點 `mmd_tools_plugin.py`，以及各版本的 C++ 外掛。 |
| `cpp/` | C++ 外掛 `mmd_tools_cpp` 的原始碼。 |
| `external/mmd-anim/` | MMD 動畫評估函式庫 [mmd-anim](https://github.com/yohawing/mmd-anim) 的子模組。 |
| `tests/` | 單元、整合與 GUI 的測試和 fixture。 |
| `tools/` | Nox 任務與驗證用腳本等開發工具。 |
| `docs/` | 文件的內文與網站設定。 |
| `noxfile.py` | 建置與驗證任務的入口。 |

## 使用 Nox 執行任務 [#noxでタスクを実行する]

Nox 不會建立虛擬環境，而是呼叫既有的 `mayapy`、CMake、Cargo 等工具。

```sh
# Mayaを使わない単体テスト（CIと同じ）
uvx nox -s ci_unit

# 単体テスト（mayapyで実行した後、pytest形式のテストをuvxで実行）
uvx nox -s tests

# mayapyでの統合テスト
uvx nox -s tests -- --type integration

# MayaのGUIテスト
uvx nox -s gui_tests

# mmd-anim FFIのビルドと、Pythonからの読み込み確認
uvx nox -s ffi_build
uvx nox -s native_smoke

# C++プラグインのビルドと、mayapyでの読み込み確認
uvx nox -s cpp_build -- --maya 2024 --config Debug
uvx nox -s maya_smoke -- --maya 2024 --config Debug

# C++とネイティブ経路をまとめて検証
uvx nox -s cpp_verify -- --maya 2024 --config Debug

# mayapyでのオフスクリーンのビューポートキャプチャ
uvx nox -s maya_viewport_capture -- --maya 2024
```

`tests` session 可以用 `--test` 縮小執行範圍。省略 Maya 版本時會使用 2024。session 清單可透過 `uvx nox --list` 確認。

## 測試種類 [#テストの種類]

| 種類 | 位置 | 內容 |
| --- | --- | --- |
| 單元測試 | `tests/unit/` | 確認個別模組的行為。不使用 Maya 的測試也會在 CI 中執行。 |
| 整合測試 | `tests/integration/` | 以 `mayapy` 確認匯入、轉換等一連串的處理。 |
| GUI 測試 | `tests/gui/` | 啟動 Maya，操作 MMD Editor 等 UI 來進行確認。 |

變更匯入、骨架（rig）或繪製後，請在單元測試通過後，也在 Maya 上確認實際行為。

## 執行 lint [#lintを実行する]

lint 使用 Ruff。由於 `pyproject.toml` 已啟用自動修正，請只針對變更過的檔案執行。

```sh
ruff check <変更したファイル>
```

CI 會執行不改寫檔案的 `ruff check --no-fix .`。

## 編輯文件 [#ドキュメントを編集する]

內文位於 `docs/`，網站設定位於 `docs/blume.config.ts`。

```sh
cd docs
npm ci
npm run dev
npm run check
npm run build
```

以 `npm ci` 安裝相依套件後，`dev` 會啟動開發伺服器，`check` 會檢查網站，`build` 會產生靜態網站。

文件以日文（`docs/` 根目錄下）為正本，英文（`docs/en/`）、簡體中文（`docs/zh-CN/`）與繁體中文（`docs/zh-TW/`）的翻譯由 Blume 管理。更新日文內文後，請檢查差異並更新翻譯。

```sh
cd docs
npm run translate:check
npm run translate
```

`npm run translate` 也會自動修正翻譯頁面中的圖片路徑。

## 文件用螢幕截圖 [#ドキュメント用スクリーンショット]

變更 UI 後，可以在背景啟動 Maya，將螢幕截圖一次重新拍攝到 `docs/assets/screenshots/ui/`。

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

拍攝對象由 `tools/maya_gui/docs_shots.json` 管理。若要變更模型，請以 `--model` 指定 PMX 檔案。

UI 一律以英文拍攝，因此各項目的設定請使用英文 UI 的標示（按鈕名稱、核取方塊名稱等）。在 `marks` 中列出標示，就會以紅框圈出該元件，並依排列順序標上編號；在 `crop` 中列出標示，則只會裁切出包含這些元件的範圍。

在 `steps` 中列出標示，就會依序點擊並逐格拍攝，儲存為 `<name>.gif`（需要 ffmpeg）。由於點擊會改變 UI 狀態，`steps` 請排在同一視窗的靜態圖之後。無法指定會開啟對話框的操作。

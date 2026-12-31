---
title: 開発環境
description: ソースコードからのビルド、テスト、lint、ドキュメント確認の手順です。
---

ソースコードからMaya MMD Toolsをビルドし、テストする手順です。ツールを使うだけの場合は、[インストール](/maya_mmd_tools/getting-started/installation)へ進んでください。

## 環境を用意する

開発には次のツールを使います。

- Maya 2024〜2027（テストは`mayapy`で実行します）
- [uv](https://docs.astral.sh/uv/)（`uvx nox`でタスクを実行します）
- CMakeとMaya devkit（C++プラグインをビルドする場合）
- RustとCargo（`mmd-anim`のネイティブライブラリをビルドする場合）

クローン後、Git LFSのファイルを取得してサブモジュールを初期化します。

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

Mayaのインストール先は環境変数`MAYA_LOCATION_<バージョン>`（例：`MAYA_LOCATION_2024`）、`MAYA_LOCATION`の順に参照します。未設定ならOSの標準インストール先を使います。

## リポジトリの構成

| パス | 内容 |
| --- | --- |
| `mmd_tools/` | Pythonパッケージ本体（`core`、`io`、`converters`、`ui`など）です。 |
| `plug-ins/` | Mayaプラグインの入口`mmd_tools_plugin.py`と、バージョンごとのC++プラグインです。 |
| `cpp/` | C++プラグイン`mmd_tools_cpp`のソースです。 |
| `external/mmd-anim/` | MMDアニメーション評価ライブラリ[mmd-anim](https://github.com/yohawing/mmd-anim)のサブモジュールです。 |
| `tests/` | 単体・統合・GUIのテストとフィクスチャです。 |
| `tools/` | Noxタスクや検証用スクリプトなどの開発用ツールです。 |
| `docs/` | ドキュメントの本文とサイト設定です。 |
| `noxfile.py` | ビルドと検証タスクの入口です。 |

## Noxでタスクを実行する

Noxは仮想環境を作らず、既存の`mayapy`、CMake、Cargoなどを呼び出します。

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

`tests`セッションは`--test`で対象を絞れます。Mayaのバージョンを省略すると2024を使います。セッション一覧は`uvx nox --list`で確認できます。

## テストの種類

| 種類 | 場所 | 内容 |
| --- | --- | --- |
| 単体テスト | `tests/unit/` | モジュールごとの動作を確かめます。Mayaを使わないものはCIでも実行します。 |
| 統合テスト | `tests/integration/` | `mayapy`でインポートや変換などの一連の処理を確かめます。 |
| GUIテスト | `tests/gui/` | Mayaを起動し、MMD EditorなどのUIを操作して確かめます。 |

インポート・リグ・描画を変更したら、単体テストを通したうえで、Maya上でも動作を確かめてください。

## lintを実行する

Ruffを使います。`pyproject.toml`で自動修正が有効なため、変更したファイルだけに実行します。

```sh
ruff check <変更したファイル>
```

CIではファイルを書き換えない`ruff check --no-fix .`を実行します。

## ドキュメントを編集する

本文は`docs/`、サイト設定は`docs/blume.config.ts`にあります。

```sh
cd docs
npm ci
npm run dev
npm run check
npm run build
```

`npm ci`で依存を導入した後、`dev`で開発サーバーを起動し、`check`でサイトを検査し、`build`で静的サイトを生成します。

日本語（`docs/`直下）を正本とし、英語（`docs/en/`）・簡体字（`docs/zh-CN/`）・繁体字（`docs/zh-TW/`）はBlumeで翻訳を管理します。日本語を更新したら、差分を確認して翻訳を更新します。

```sh
cd docs
npm run translate:check
npm run translate
```

`npm run translate`は翻訳ページ内の画像パスも自動で補正します。

## ドキュメント用スクリーンショット

UIを変更したら、Mayaをバックグラウンド起動して`docs/assets/screenshots/ui/`へ一括で撮り直せます。

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

撮影対象は`tools/maya_gui/docs_shots.json`で管理します。モデルを変える場合は`--model`でPMXファイルを指定します。

UIは常に英語で撮影するため、各項目の設定には英語UIの表記（ボタン名やチェックボックス名など）を使います。`marks`に並べると赤枠で囲んで並び順の番号を付け、`crop`に並べるとそれらを含む範囲だけを切り出します。

`steps`に表記を並べると、その順にクリックしながら1コマずつ撮影して`<name>.gif`に保存します（ffmpegが必要です）。クリックでUIの状態が変わるため、`steps`は同じウィンドウの静止画より後に並べます。ダイアログが開く操作は指定できません。

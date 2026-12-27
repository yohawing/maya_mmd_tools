---
title: 開発環境
description: ソースコードからのビルド、テスト、lint、ドキュメント確認の手順です。
---

リポジトリのソースコードからMaya MMD Toolsをビルドし、テストを実行するための手順です。ツールを使うだけの場合は、[インストール](/maya_mmd_tools/getting-started/installation)へ進んでください。

## 環境を用意する

開発には次のツールを使います。

- Maya 2024〜2027（テストは`mayapy`で実行します）
- [uv](https://docs.astral.sh/uv/)（`uvx nox`でタスクを実行します）
- CMakeとMaya devkit（C++プラグインをビルドする場合）
- RustとCargo（`mmd-anim`のネイティブライブラリをビルドする場合）

リポジトリはGit LFSとサブモジュールを使います。クローン後にサブモジュールを初期化します。

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

Mayaのインストール先は、環境変数`MAYA_LOCATION_<バージョン>`（例：`MAYA_LOCATION_2024`）、`MAYA_LOCATION`の順に参照し、未設定ならOSごとの標準インストール先を使います。

## リポジトリの構成

| パス | 内容 |
| --- | --- |
| `mmd_tools/` | Pythonパッケージ本体。`core`、`io`、`converters`、`ui`などに分かれています。 |
| `plug-ins/` | Mayaプラグインの入口`mmd_tools_plugin.py`と、MayaバージョンごとのC++プラグインです。 |
| `cpp/` | C++プラグイン`mmd_tools_cpp`のソースです。 |
| `external/mmd-anim/` | MMDアニメーション評価ライブラリ[mmd-anim](https://github.com/yohawing/mmd-anim)のサブモジュールです。 |
| `tests/` | 単体・統合・GUIのテストケースとフィクスチャです。 |
| `tools/` | Noxタスクの実装や検証用スクリプトなどの開発用ツールです。 |
| `docs/` | このドキュメントの本文とサイト設定です。 |
| `noxfile.py` | ビルドと検証のタスクの共通入口です。 |

## Noxでタスクを実行する

ビルドと検証のタスクは`noxfile.py`にまとめています。Noxは仮想環境を作らず、`mayapy`、CMake、Cargoなどの既存ツールを呼び出します。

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

`tests`セッションは`--test`で対象を絞り込めます。Mayaのバージョンを指定しない場合は2024を使います。利用できるセッションの一覧は`uvx nox --list`で確認できます。

## テストの種類

| 種類 | 場所 | 内容 |
| --- | --- | --- |
| 単体テスト | `tests/unit/` | 個々のモジュールの動作を確かめます。Mayaに依存しないものはCIでも実行します。 |
| 統合テスト | `tests/integration/` | `mayapy`上でインポートや変換などの一連の処理を確かめます。 |
| GUIテスト | `tests/gui/` | Mayaを起動し、MMD EditorなどのUIを操作して確かめます。 |

インポート、リグ、描画に関わる変更は、単体テストが通ったうえでMaya上でも動作を確かめてください。

## lintを実行する

lintにはRuffを使います。`pyproject.toml`で自動修正が有効になっているため、変更したファイルだけを対象に実行します。

```sh
ruff check <変更したファイル>
```

CIではファイルを書き換えない`ruff check --no-fix .`を実行します。

## ドキュメントを編集する

本文は`docs/`、サイト設定は`docs/blume.config.ts`にあります。`docs`で依存を導入してから、次のコマンドを実行します。

```sh
cd docs
npm ci
npm run dev
npm run check
npm run build
```

`npm run dev`で開発サーバーを起動し、`npm run check`でサイトを検査し、`npm run build`で静的サイトを生成します。

日本語（`docs/`直下）を正本とし、英語（`docs/en/`）・簡体字（`docs/zh-CN/`）・繁体字（`docs/zh-TW/`）の翻訳はBlumeで管理しています。日本語の本文を更新した後は、次のコマンドで翻訳の差分を確認して更新します。

```sh
cd docs
npm run translate:check
npm run translate
```

`npm run translate`の実行後には`translation-assets.mjs`が自動で走り、翻訳ページ内の画像パスを補正します。

## ドキュメント用スクリーンショット

UIを変更したときは、Mayaをバックグラウンド起動してUIスクリーンショットを`docs/assets/screenshots/ui/`へ一括で撮り直せます。

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

撮影対象は`tools/maya_gui/docs_shots.json`で管理しています。撮影に使うモデルを変える場合は、`--model`でPMXファイルを指定します。

各項目の`marks`に英語UIの表記（ボタン名やチェックボックス名など）を並べると、その部品を赤枠で囲み、並び順の番号を付けます。`crop`に表記を並べると、それらを含む範囲だけを切り出します。UIは常に英語で撮影します。

`steps`に英語UIの表記を並べると、その順にクリックしながら1コマずつ撮影し、`<name>.gif`として保存します。GIFの作成にはffmpegが必要です。クリックでUIの状態が変わるため、`steps`の項目は同じウィンドウの静止画より後に並べます。ダイアログが開く操作は指定できません。

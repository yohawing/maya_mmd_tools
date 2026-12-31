---
title: インストール
description: リリースZIPのダウンロードからプラグインの有効化、DirectX 11の設定、更新・アンインストールまでの手順です。
---

## システム要件

- Maya：2024〜2027
- OS：Windows 11 / macOS
- Python：3.10以降（Maya 2024〜2027に同梱）

macOS版はApple SiliconとIntelに対応していますが、実機検証は未完了です。詳しくは[互換性](/maya_mmd_tools/reference/compatibility)を参照してください。

## ファイルをダウンロードする

1. [GitHubリリースページ](https://github.com/yohawing/maya_mmd_tools/releases)から最新版の`maya_mmd_tools-*.zip`をダウンロードします。リポジトリの`Code > Download ZIP`で入手したZIPにはプラグイン本体が含まれないため、インストールできません。
2. ZIPファイルを一時フォルダへ解凍します。

## ドラッグ＆ドロップでインストールする

1. Mayaを起動します。
2. 解凍したフォルダ内の`drag_drop_install.py`をMayaのビューポートへドラッグ＆ドロップします。
3. インストール完了ダイアログでコピー先フォルダとモジュールファイルを確認し、`OK`をクリックします。
4. Mayaを再起動します。

Mayaのユーザー`modules`フォルダに`maya_mmd_tools`フォルダと`maya_mmd_tools.mod`が作成されます。

## プラグインを有効にする

1. Mayaを起動します。起動中の場合は再起動します。
2. `ウィンドウ > 設定・プリファレンス > プラグインマネージャー`を開きます。
3. `mmd_tools_plugin.py`の`ロード`にチェックを入れます。起動時に自動で読み込む場合は`自動ロード`にもチェックを入れます。

## インストールを確かめる

メニューバーに`MMD`メニューがあり、`MMD > MMD Editor`でMMD Editorが開けば完了です。メニューが表示されない場合はMayaを再起動します。

表示言語は`Settings`（設定）タブ（図の1）の`Language`（言語）（図の2）で切り替えられます。初期値は日本語です。

![MMD Editorの設定タブにある言語の切り替え。図の1がSettingsタブ、図の2がLanguageです](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/installation-language.png)

## ビューポートをDirectX 11にする

MMDシェーダーでの描画（MMD Render）はWindowsのDirectX 11専用です。OpenGLのままでもモデルは読み込めますが、MMD Renderでは表示されません。MMD Renderを使う場合は、モデルを読み込む前に設定します。

1. Mayaのプリファレンスを開きます。
2. `Display > Viewport 2.0`（英語UIでの表記）の`Rendering engine`を`DirectX 11`にします。
3. Mayaを再起動します。

表示の切り替え方は[レンダリング](/maya_mmd_tools/guides/rendering)を参照してください。

## 更新する

新しいZIPを解凍し、同じ手順で`drag_drop_install.py`をビューポートへドラッグ＆ドロップしてMayaを再起動します。既存の`maya_mmd_tools`フォルダの中身は削除されて新しいファイルに置き換わり、`maya_mmd_tools.mod`も書き直されます。

## アンインストールする

専用のアンインストーラーはありません。

1. プラグインマネージャーで`mmd_tools_plugin.py`の`ロード`と`自動ロード`のチェックを外します。
2. Mayaを終了します。
3. Mayaのユーザー`modules`フォルダから`maya_mmd_tools`フォルダと`maya_mmd_tools.mod`を削除します。

`modules`フォルダの場所は、インストール完了ダイアログに表示されたパスで確認できます。

次は[最初のモデルを読み込む](/maya_mmd_tools/getting-started/first-model)へ進みます。

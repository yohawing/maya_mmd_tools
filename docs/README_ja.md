# Maya MMD Tools

Maya MMD Tools は、Autodesk Maya に PMX・PMD モデルを読み込んで VMD モーションで動かし、Maya 上でポーズや表情を編集できる MikuMikuDance (MMD) 向けツールです。

- [English README](../README.md)
- [最新版をダウンロード](https://github.com/yohawing/maya_mmd_tools/releases/latest)
- 公式サイト — [日本語](https://yohawing.github.io/maya_mmd_tools/) · [English](https://yohawing.github.io/maya_mmd_tools/en/) · [简体中文](https://yohawing.github.io/maya_mmd_tools/zh-CN/) · [繁體中文](https://yohawing.github.io/maya_mmd_tools/zh-TW/)

![Maya MMD Tools ビューポート表示例](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/feature.png)

> クレジット — モデル [げのげ式ミク](https://bowlroll.net/file/320915)

## 主な機能

- **PMX・PMD モデルの取り込みと編集**に対応し、ボーン、IK、付与、モーフ、表示枠、物理を Maya 上で扱えます。PMD は取り込み専用で、PMX 2.0 の書き出しは試験的です。
- **MMD Render** をビューポートで選ぶと、トゥーンやスフィアマップを用いた MMD 調の見た目を確認できます（Windows の DirectX 11 専用）。
- **Time Editor での VMD クリップ併用**に対応しており、体用と表情用の VMD を別クリップとして重ねられます。カメラ VMD・ライト VMD・VPD ポーズも通常の読み込みに対応しています。
- **Animator Toolset** を Maya にドッキングして、指のポーズや表情を調整できます。
- **コントロールリグ（試験的）と Bullet 物理**にも対応しています。
- **VMD 書き出し**はキャラクターがベイク出力に対応し、カメラは `Bake Timeline` と `Preserve Keys` の両方を選べます。

![Animator Toolset の UI](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/screenshots/ui/animator-toolset.png)

対応状況の詳細や制限事項は、公式サイトの[機能リファレンス](https://yohawing.github.io/maya_mmd_tools/reference/features/)にまとめています。

## 対応環境

- Autodesk Maya 2024〜2027（Python 3.10 以降同梱）
- Windows 11（`MMD Render` は Windows の DirectX 11 専用）
- macOS 向けバイナリも同梱していますが、macOS 版 Maya の実機検証は未完了です

## インストール

1. [最新リリース](https://github.com/yohawing/maya_mmd_tools/releases/latest)の Assets から `maya_mmd_tools-<version>.zip` をダウンロードします。
2. ZIP ファイルをローカルフォルダへ展開します。
3. Maya を起動し、展開したフォルダ内の `drag_drop_install.py` を Maya のビューポートへドラッグ＆ドロップします。
4. 完了ダイアログでコピー先を確認し、`OK` をクリックします。
5. `MMD` メニューが表示されない場合は Maya を再起動し、`プラグインマネージャー` で `mmd_tools_plugin.py` の `ロード` を有効にしてください（`自動ロード` は任意）。

更新・アンインストール方法やトラブルシューティングは、公式サイトの[インストールガイド](https://yohawing.github.io/maya_mmd_tools/getting-started/installation/)を参照してください。

## クイックスタート

1. メニューバーから `MMD > MMD Editor` を開きます。
2. `Import > Model` で PMX または PMD ファイルを選び、`Import Model` をクリックします。
3. `Current Model` で読み込んだモデルを選択します。
4. `Import > Animation` で VMD ファイルを選び、`Import Animation` をクリックします。
5. タイムラインで再生します。

## ライセンス

Maya MMD Tools は [MIT ライセンス](../LICENSE)の下で公開されています。

## サポート

不具合報告や質問は、Maya と OS のバージョン、再現手順、エラー内容を添えて [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) へお寄せください。

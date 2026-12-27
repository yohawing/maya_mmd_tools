---
title: トラブルシューティング
description: インストール、インポート、表示、物理で問題が起きたときの診断と対処方法です。
---

インストール、インポート、表示、物理で問題が起きたときに、症状から最初に調べる箇所と対処を探せます。

まずMayaのスクリプトエディタを開き、最初に出ているエラーや警告を確認します。MMD Editorの下部にあるステータスバーにも、インポート結果やエラーの要約が表示されます。

| 症状 | 最初に調べる箇所 | 対処 |
| --- | --- | --- |
| インストール時に`This download does not contain the plug-in binaries`と表示される、またはDLLの読み込みエラーになる | ZIPの入手元 | `Code > Download ZIP`ではなく、[リリースページ](https://github.com/yohawing/maya_mmd_tools/releases/latest)の`maya_mmd_tools-*.zip`を使う |
| `MMD`メニューが表示されない | プラグインマネージャーの`mmd_tools_plugin.py`、スクリプトエディタの`Plugin initialization failed` | `ロード`にチェックを入れる。インストール直後なら[インストール](/maya_mmd_tools/getting-started/installation)の手順どおりにMayaを再起動する |
| モデルのインポートが`PMX import requires C++ Fast Load`で失敗する | Mayaのバージョン、インストール先の`maya_mmd_tools`フォルダ | Maya 2024〜2027で使っているか確かめ、リリースZIPから再インストールする |
| `MMD Render`を選んでも標準表示のままになる | スクリプトエディタの`This model has no MMD render data` | DirectX 11の状態で、新しいシーンにモデルを読み込み直す |
| `MMD Render`が`Could not use MMD rendering`と警告して標準表示に戻る | 警告に続く`Reason:`の内容 | 理由を確認し、DirectX 11で動作しているか確かめる |
| テクスチャが表示されない、モデルが透明になる | テクスチャパスの非ASCII文字、テクスチャファイルの有無 | [テクスチャパスを修復する](/maya_mmd_tools/guides/import-model#非asciiのテクスチャパスを修復する)手順で画像の参照先を直す |
| `Repair Texture Paths`で対象モデルの選択を求められる | MMD Editorの`Current Model`（現在のモデル） | 対象モデルを`Current Model`にしてから再実行する |
| VMDが`VMD model motion requires a current model`で読み込めない | MMD Editorの`Current Model` | モーションを適用するモデルを`Current Model`に選んでから読み込む |
| ドロップしたVMD・VPDが`select one MMD model before dropping`で適用されない | シーン内のMMDモデルの数と選択状態 | 適用先のモデルをMayaで1体だけ選択してから再度ドロップする |
| 警告付きでインポートが完了する | 警告ダイアログ、スクリプトエディタ | 警告の内容を確認する。テクスチャだけの警告ならテクスチャ修復で解消できる |
| 髪や衣装が揺れない | 物理演算タブの`Enable Physics`と、読み込み時の`Import Physics` | `Enable Physics`にチェックを入れる。剛体がない場合は[物理の読み込み設定](/maya_mmd_tools/guides/physics#剛体とジョイントを読み込む)を確認して読み込み直す |
| 一部のモデルやモーションでメッシュが痩せて見える | PMXの頂点がSDEF・QDEFかどうか | 既知の制限です。SDEF・QDEFはBDEF4に変換して読み込みます |
| 脚や一部のボーンを動かせない | ボーンモーフとの競合 | [コントロールリグを作成](/maya_mmd_tools/guides/control-rig#コントロールリグを作成する)し、コントローラーを選んで動かす |

既知の制限の一覧は[互換性](/maya_mmd_tools/reference/compatibility)を、物理と描画の設定は[物理](/maya_mmd_tools/guides/physics)と[レンダリング](/maya_mmd_tools/guides/rendering)を参照してください。

## 問題を報告する

解決しない場合は、次の情報を添えて[GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues)で報告してください。

- MayaとOSのバージョン
- 再現手順
- エラー内容（スクリプトエディタの出力など）
- 可能であれば、モデルの配布元リンクとスクリーンショット

報告の書き方は[コントリビュート](/maya_mmd_tools/project/contributing)も参照してください。

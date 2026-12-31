---
title: コントリビュート
description: 不具合の報告と、リポジトリへ変更を提案する手順です。
---

## 不具合を報告する

報告の前に、[トラブルシューティング](/maya_mmd_tools/reference/troubleshooting)と[互換性](/maya_mmd_tools/reference/compatibility)の既知の制限を確認してください。

[GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues)に、症状を再現できる形で次の情報を添えて報告します。

- MayaとOSのバージョン
- 再現手順と、期待した結果・実際の結果
- エラー内容（スクリプトエディタの出力など）
- 可能であれば、モデルやモーションの配布元リンクとスクリーンショット

ファイルを添付する前に、再配布できるか配布条件を確かめます。添付できない場合は配布元のリンクを示します。ローカルの絶対パスや個人情報は除いてください。

## 変更を提案する

1. [開発環境](/maya_mmd_tools/project/development)に従ってリポジトリを準備します。
2. `develop`ブランチから作業用のブランチを作成します。
3. 変更を加え、関係するテストとlintを実行します。
4. `develop`ブランチへのプルリクエストを作成します。

プルリクエストには、解決する問題、変更後の動作、実行した検証を記載します。作成すると、GitHub ActionsがRuffのlint、Mayaを使わない単体テスト、数値比較テストを実行します。

コミットは1つの目的ごとに分け、メッセージは`fix:`や`docs:`などの接頭辞を付けたConventional Commits形式で書きます。インポートや描画に関わる変更は、単体テストに加えてMaya上で動作を確かめてください。

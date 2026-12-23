---
name: maya-mmd-tools
description: "Read the Maya MMD Tools docs instead of answering from memory. MayaでMMDのPMD/PMX/VMDを読み込み、編集、書き出しするためのツールのドキュメントです。 Use when a task involves Maya MMD Tools: how it works, how to set it up or configure it, or its API."
---

# Maya MMD Tools

MayaでMMDのPMD/PMX/VMDを読み込み、編集、書き出しするためのツールのドキュメントです。

This skill points you at the Maya MMD Tools docs, at https://yohawing.github.io/maya_mmd_tools. When a task involves Maya MMD Tools, read the relevant page before relying on what you remember: the docs are the source of truth, and they change.

## Reading the docs

- Any page as Markdown: add `.md` to its URL (the home page is https://yohawing.github.io/maya_mmd_tools/index.md). Every page link below already points at the Markdown.
- [llms.txt](https://yohawing.github.io/maya_mmd_tools/llms.txt): every page with a one-line summary.
- [llms-full.txt](https://yohawing.github.io/maya_mmd_tools/llms-full.txt): every page in one file, for when you need all of it.
- [JSON API](https://yohawing.github.io/maya_mmd_tools/api/docs/pages.json): the page index, with each page as JSON and Markdown.

## Pages

- [Maya MMD Tools](https://yohawing.github.io/maya_mmd_tools/index.md): MayaでMMDのPMD・PMX・VMDを読み込み、編集、書き出しするためのツールです。

### はじめに

- [はじめに](https://yohawing.github.io/maya_mmd_tools/getting-started.md): Maya MMD Toolsを導入し、最初のモデルとアニメーションを読み込むまでの手順です。
- [インストール](https://yohawing.github.io/maya_mmd_tools/getting-started/installation.md): リリースZIPのダウンロードからプラグインの有効化、DirectX 11の設定、更新・アンインストールまでの手順です。
- [最初のモデルを読み込む](https://yohawing.github.io/maya_mmd_tools/getting-started/first-model.md): MMD EditorからPMXまたはPMDモデルをMayaに読み込み、ビューポートで表示を確かめます。
- [最初のアニメーションを読み込む](https://yohawing.github.io/maya_mmd_tools/getting-started/first-animation.md): 読み込んだモデルにVMDモーションを適用し、タイムラインで再生します。

### ガイド

- [ガイド](https://yohawing.github.io/maya_mmd_tools/guides.md): モデルの読み込みから編集、物理、描画、書き出しまでの目的別操作ガイドです。
- [モデルのインポート](https://yohawing.github.io/maya_mmd_tools/guides/import-model.md): PMX・PMDモデルの読み込み設定、テンプレートからの新規作成、名前変換とテクスチャ修復の手順です。
- [アニメーション](https://yohawing.github.io/maya_mmd_tools/guides/animation.md): VMDモーション・VPDポーズ・カメラ・ライトの読み込みと、Animator Toolsetでのポーズ調整の手順です。
- [アニメーターツールセット](https://yohawing.github.io/maya_mmd_tools/guides/animator-toolset.md): Animator Toolsetでボーン・指・モーフ・表示枠をピッカーから操作し、ポーズや表情を調整する手順です。
- [物理](https://yohawing.github.io/maya_mmd_tools/guides/physics.md): PMXの剛体・ジョイントをBulletで動かし、リアルタイム再生・コライダー確認・値編集・ベイクを行います。
- [レンダリング](https://yohawing.github.io/maya_mmd_tools/guides/rendering.md): DirectX 11環境でMMD Renderへ切り替え、セルフシャドウとマテリアルの描画設定を調整します。
- [モデルの編集](https://yohawing.github.io/maya_mmd_tools/guides/editing.md): MMD Editorの各タブで、モデル情報、マテリアル、ボーン、モーフ、表示枠を編集する手順です。
- [エクスポート](https://yohawing.github.io/maya_mmd_tools/guides/export.md): MayaのシーンからPMXモデル、VMDモーション、VPDポーズ、カメラ・ライトのVMDを書き出す手順です。
- [コントロールリグ](https://yohawing.github.io/maya_mmd_tools/guides/control-rig.md): 準標準ボーン構成のモデルにコントロールリグを作成し、Mayaのコントローラーでモーションを手付けする手順です。
- [HumanIK](https://yohawing.github.io/maya_mmd_tools/guides/humanik.md): MayaのHumanIKを使って、MMDモデルへモーションをリターゲットする手順です。

### リファレンス

- [リファレンス](https://yohawing.github.io/maya_mmd_tools/reference.md): 機能の対応状況、動作環境、トラブルシューティング、用語集への案内です。
- [機能サポート一覧](https://yohawing.github.io/maya_mmd_tools/reference/features.md): モデルとアニメーションの機能ごとの対応状況と、MMDメニューの構成です。
- [互換性](https://yohawing.github.io/maya_mmd_tools/reference/compatibility.md): 対応するMaya・OS・Pythonのバージョン、DirectX 11要件、既知の制限です。
- [トラブルシューティング](https://yohawing.github.io/maya_mmd_tools/reference/troubleshooting.md): インストール、インポート、表示、物理で問題が起きたときの診断と対処方法です。
- [用語集](https://yohawing.github.io/maya_mmd_tools/reference/glossary.md): ドキュメントで使うMMDとMayaの主な用語の定義です。

### プロジェクト

- [プロジェクト](https://yohawing.github.io/maya_mmd_tools/project.md): Maya MMD Toolsの開発への参加方法と開発環境の構築手順への案内です。
- [コントリビュート](https://yohawing.github.io/maya_mmd_tools/project/contributing.md): 不具合の報告と、リポジトリへ変更を提案する手順です。
- [開発環境](https://yohawing.github.io/maya_mmd_tools/project/development.md): ソースコードからのビルド、テスト、lint、ドキュメント確認の手順です。

# Maya MMD Tools

Maya MMD Tools は、Autodesk Maya に PMX・PMD モデルを読み込んで VMD モーションで動かし、Maya 上でポーズや表情を編集できる MikuMikuDance (MMD) 向けツールです。

- [English README](../README.md)
- [最新版をダウンロード](https://github.com/yohawing/maya_mmd_tools/releases/latest)
- 公式サイト — [日本語](https://yohawing.github.io/maya_mmd_tools/) · [English](https://yohawing.github.io/maya_mmd_tools/en/) · [简体中文](https://yohawing.github.io/maya_mmd_tools/zh-CN/) · [繁體中文](https://yohawing.github.io/maya_mmd_tools/zh-TW/)

![Maya MMD Tools ビューポート表示例](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/feature.png)

> クレジット — モデル [げのげ式ミク](https://bowlroll.net/file/320915)

## モデルを編集してPMXに書き出す

PMXやPMDのモデルを読み込むと、メッシュ、ボーン、材質、モーフがMayaシーン上に構築されます。WindowsのDirectX 11環境ではMMD Renderを使い、ビューポート上でトゥーンとスフィアマップの見え方を確認できます。

MMD Editorのタブと項目名はPMX Editorを参考にしています。材質の色やテクスチャを変えたり、ボーンやモーフを調整したりして、編集後のモデルをPMX 2.0で書き出せます。

## モーションを編集してVMDに書き出す

VMDを読み込み、Mayaでボーンの動きや表情のキーを編集できます。IKや付与をリグとして残す方法と、各フレームの姿勢をキーにベイクする方法を選べます。

準標準ボーン用のControl Rigを使ったポーズ調整や、Bulletによる物理の再生とベイクにも対応します。編集後は、タイムライン全体または指定したフレーム範囲をVMDに書き出せます。

**追加機能**として、指や表情を調整するAnimator Toolset、モデル間で動きを移すHumanIK、複数のVMDをクリップとして扱うTime Editor連携があります。

## 対応形式と制限

| 形式 | 読み込み | 書き出し | 主な制限 |
| --- | --- | --- | --- |
| PMX | 対応 | PMX 2.0のみ | SDEFとQDEFはBDEF4相当で扱う。UVモーフはメタデータ保持のみでUVセットには適用しない |
| PMD | 対応 | 非対応 | 読み込み専用のため、編集後に書き出す場合はPMX 2.0を使う |
| キャラクターVMD | 対応 | 対応 | Mayaでの評価結果をベイクするため、元のキー配置は保持されない |
| カメラ / ライトVMD | 対応 | 対応 | カメラは `Bake Timeline` と `Preserve Keys` を選択可能。セルフシャドウの書き出しは非対応 |
| VPD | 対応 | 対応 | 1ポーズ単位。書き出し対象は現在のフレーム |

書き出し、Control Rig、HumanIK、MMD Renderは試験的な機能です。物理演算は初期設定ではオフで、計算結果はMMDと異なる場合があります。

[機能別の対応状況](https://yohawing.github.io/maya_mmd_tools/reference/features/) · [互換性と既知の制限](https://yohawing.github.io/maya_mmd_tools/reference/compatibility/)

## 対応環境

- Autodesk Maya 2024〜2027（Python 3.10 以降同梱）
- Windows 11（`MMD Render` は Windows の DirectX 11 専用）
- macOS 向けバイナリも同梱していますが、macOS 版 Maya の実機検証は未完了です

[インストール・更新方法](https://yohawing.github.io/maya_mmd_tools/getting-started/installation/)

## 開発と検証

本体はPythonのMaya UI、C++プラグイン、mmd-animで構成され、GitHub ActionsでRuff、Maya不要の単体テスト、GoldenOracleの数値比較を実行しています。

v0.9.2のリリース前に、Windows上のMaya 2024〜2027で単体・統合テストを実行しました。Maya 2024では、次の検証も行いました。

- **モデルの再読み込み** — テスト用のPMXモデル2体を読み込み、PMXに書き出して再読み込みし、対応項目を比較しました。
- **モーションの再現性** — 実際のPMXモデル1体に、キー密度の異なるVMDを4本適用しました。各モーションの先頭・中間・末尾で、ベイクとリグの2通りで読み込んだメッシュの頂点位置を比較し、全12時点で差が許容範囲内に収まりました。

この比較はMaya内の2つの読み込み方法を対象としています。MMD本体との一致や、すべてのモデルでの動作を保証するものではありません。

開発時は、Maya不要の単体テストを実行する `uvx nox -s ci_unit` と、Maya環境で統合テストを実行する `uvx nox -s tests -- --type integration` を使い分けます。

[開発ガイド](https://yohawing.github.io/maya_mmd_tools/project/development/)

## ライセンス

Maya MMD Tools は [MIT ライセンス](../LICENSE)の下で公開されています。

## サポート

不具合報告や質問は、Maya と OS のバージョン、再現手順、エラー内容を添えて [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) へお寄せください。

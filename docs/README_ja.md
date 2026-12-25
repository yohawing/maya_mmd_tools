# Maya MMD Tools

Maya MMD Toolsは、MikuMikuDance（MMD）のモデルとモーションをAutodesk Mayaで編集するプラグインです。編集したモデルはPMX、モーションはVMDで書き出せます。

- [English README](../README.md)
- [最新版をダウンロード](https://github.com/yohawing/maya_mmd_tools/releases/latest)
- 公式サイト — [日本語](https://yohawing.github.io/maya_mmd_tools/) · [English](https://yohawing.github.io/maya_mmd_tools/en/) · [简体中文](https://yohawing.github.io/maya_mmd_tools/zh-CN/) · [繁體中文](https://yohawing.github.io/maya_mmd_tools/zh-TW/)

![Mayaのビューポートに表示したモデルとMMD Editor](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/feature.png)

> 使用モデルは[げのげ式ミク](https://bowlroll.net/file/320915)です。

## モデルの編集

PMX・PMDモデルを読み込み、材質の色やテクスチャ、ボーン、モーフを編集できます。MMD Editorのタブ構成と項目名はPMX Editorを参考にしています。

MMD Renderを使うと、トゥーンやスフィアマップの効果をビューポートで確認できます。WindowsのDirectX 11環境が必要です。

## モーションの編集

VMDの読み込み時に、IKや付与をリグに残すか、各フレームの姿勢をキーにベイクするかを選べます。ボーンや表情のキーを編集し、必要な区間だけを書き出せます。

準標準ボーンのモデルでは、Control Rigでポーズを調整できます。Bulletによる物理演算の結果も再生・ベイクできます。

### 追加機能

- **Animator Toolset**で指のポーズや表情を調整
- **HumanIK**で別のモデルにモーションを転送
- **Time Editor**で複数のVMDをつなぎ、体の動きに表情を重ねる

## 対応形式と制限

| 形式 | 読み込み | 書き出し | 主な制限 |
| --- | --- | --- | --- |
| PMX | 対応 | PMX 2.0のみ | SDEFとQDEFに固有の変形は再現しません。読み込み時の変形はBDEF4相当です。UVモーフはメタデータのみ保持 |
| PMD | 対応 | 非対応 | 編集後のモデルはPMXで保存 |
| キャラクターVMD | 対応 | 全体または指定範囲 | 動きをベイクするため、元のキー配置は保持されない |
| カメラ・ライトVMD | 対応 | 対応 | カメラはベイクまたはキー保持を選択可能。セルフシャドウの書き出しは非対応 |
| VPD | 対応 | 現在のポーズ | 1ファイルにつき1ポーズ |

書き出し、Control Rig、HumanIK、MMD Renderは試験的な機能です。物理演算は初期設定でオフです。有効にすると、髪や衣装の動きがMMDと異なる場合があります。

[機能別の対応状況](https://yohawing.github.io/maya_mmd_tools/reference/features/) · [互換性と既知の制限](https://yohawing.github.io/maya_mmd_tools/reference/compatibility/)

## 対応環境

- Autodesk Maya 2024〜2027（Python 3.10以降を同梱）
- Windows 11
- macOS向けバイナリも同梱しています。macOS版Mayaでの動作は未検証です。

[リリースページ](https://github.com/yohawing/maya_mmd_tools/releases/latest)の`maya_mmd_tools-*.zip`を使ってください。`Code > Download ZIP`のZIPにはプラグイン本体が含まれません。

[インストール・更新方法](https://yohawing.github.io/maya_mmd_tools/getting-started/installation/)

## 開発と品質管理

ユーザーインターフェースはPython、MayaのノードはC++で実装しています。モーションの計算にはRust製の[mmd-anim](https://github.com/yohawing/mmd-anim)を使います。

uvをインストールし、リポジトリのルートで次のNoxコマンドを実行します。

| 検証内容 | コマンド |
| --- | --- |
| Mayaを使わない単体テスト | `uvx nox -s ci_unit` |
| モーションの計算結果と基準値の比較 | `uvx nox -s golden_oracle` |
| Maya上の単体テスト | `uvx nox -s tests` |
| Maya上の統合テスト | `uvx nox -s tests -- --type integration` |
| テスト用モデルの読み込み、PMXへの書き出し、再読み込み | `uvx nox -s pmx_roundtrip -- --maya 2024` |

リリース前には、配布モデルにモーションを適用して動きを確認し、Mayaのバージョン間で描画結果を比較します。

[開発ガイド](https://yohawing.github.io/maya_mmd_tools/project/development/) · [既知の制限](https://yohawing.github.io/maya_mmd_tools/reference/compatibility/)

## ライセンス

[MITライセンス](../LICENSE)

## サポート

質問や不具合の報告は[GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues)で受け付けています。不具合の報告には、MayaとOSのバージョン、再現手順、エラーメッセージを添えてください。

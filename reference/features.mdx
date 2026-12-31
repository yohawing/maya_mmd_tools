---
title: 機能サポート一覧
description: モデルとアニメーションの機能ごとの対応状況と、MMDメニューの構成です。
---

動作環境と既知の制限は[互換性](/maya_mmd_tools/reference/compatibility)を参照してください。

凡例：✅ 対応 · ℹ️ 一部対応／制限あり · 🧪 試験的

## モデル（PMX・PMD）

| 機能 | 状態 | 備考 |
| --- | --- | --- |
| [メッシュ](/maya_mmd_tools/guides/import-model#sdefqdefの扱い) | ℹ️ | SDEF・QDEFはBDEF4相当に近似して読み込みます。追加UVはメタデータとして保持します。 |
| [マテリアル・テクスチャ](/maya_mmd_tools/guides/rendering) | ℹ️ | DirectX 11専用です。ビューポートの`レンダラ > MMD Render`で切り替えます。 |
| Maya向け名前解決 | ✅ | Mayaで使える名前に変換します。画像が表示されない場合は[テクスチャパスを修復します](/maya_mmd_tools/guides/import-model#非asciiのテクスチャパスを修復する)。 |
| ボーン・スケルトン・リグ（IK・付与・ローカル軸） | ℹ️ | PMX 2.0の基本的なIK・付与・軸・物理後変形などに対応します。複雑なリグには既知の問題があります。 |
| [表示枠](/maya_mmd_tools/guides/editing#表示枠を編集する) | ✅ | 名前・特殊枠・ボーン／モーフ項目を編集できます。 |
| モーフ（頂点・ボーン・材質・グループ・UV） | ℹ️ | 頂点・ボーン・材質・グループに対応します。PMX 2.0のUV／追加UVモーフ（type 3〜7）はメタデータのみ保持し、MayaのUVセットには反映されません。 |
| [物理（剛体・ジョイント）](/maya_mmd_tools/guides/physics#剛体とジョイントの値を編集する) | ℹ️ | パフォーマンスや品質に既知の問題があります。作成・複製・削除などは未対応です。 |
| エクスポート | 🧪 | PMX 2.0の書き出しは試験的です。幅広いモデルでの動作確認は終わっていません。PMDはインポートのみ対応します。 |

## アニメーション（VMD・VPD）

| 機能 | 状態 | 備考 |
| --- | --- | --- |
| [ボーンアニメーション](/maya_mmd_tools/guides/animation) | ℹ️ | 基本的なMMDリグに対応します。複雑なギミックは未対応です。ベイクには[mmd-anim](https://github.com/yohawing/mmd-anim)を使います。Time Editorのクリップとして読み込め、表情クリップとも併用できます。 |
| VPD | ✅ | ドラッグ＆ドロップでインポートできます。 |
| モーフアニメーション | ℹ️ | UVモーフは未検証です。材質モーフは標準マテリアルのプレビュー（色・不透明度を近似表示）とMMD Renderに反映されます。 |
| カメラアニメーション | ✅ | `mmd_camera`を作成してキーを設定します。ライトは`mmd_light`コントローラーを動かします。 |
| IKオン／オフフレーム | ℹ️ | インポートとベイクに対応します。ランタイムベイクでは最終姿勢に反映し、リグモードでは`mmdCcdIk.enabled`にキーを設定します。 |
| 物理 | ℹ️ | Bulletによるリアルタイム計算とベイクに対応します。読み込み直後はオフで、`Physics`（物理演算）タブでオンにできます。精度はまだ限定的です。 |
| [HumanIK・リターゲット](/maya_mmd_tools/guides/humanik) | 🧪 | MMDモデル同士でモーションを移せます。 |
| [コントロールリグ](/maya_mmd_tools/guides/control-rig) | 🧪 | 準標準ボーン構成に基づくリグをオプションで生成できます。復元やベイクに既知の問題があります。 |
| エクスポート | 🧪 | VMD（キャラクター・カメラ・ライト）とVPDに対応します。キャラクターはベイク書き出しのみ、カメラは`Bake Timeline`と`Preserve Keys`に対応します。セルフシャドウは未対応です。 |

## MMDメニュー

プラグインを有効にすると、Mayaのメニューバーに`MMD`メニューが追加されます。

| 項目 | 内容 |
| --- | --- |
| `MMD Editor` | インポート、エクスポート、材質・ボーン・モーフ・表示枠・物理演算を編集するメインウィンドウを開きます。 |
| `Repair Texture Paths` | 現在のモデルで表示できないテクスチャパスを修復します。 |
| `Tools` | MMDの名前を辞書で変換する`Translate MMD Names`と、VMDをクリップとして扱う`Time Editor`（`Import VMD as Clip...`、`Convert Animation to Clip`）があります。 |
| [`Animator Toolset`](/maya_mmd_tools/guides/animator-toolset) | ポーズやモーフを調整するツールセットを開きます。 |
| `Manage Control Rig` | コントロールリグの管理ウィンドウを開きます（試験的）。 |
| `HumanIK (Experimental)` | HumanIKでリターゲットするウィンドウを開きます（試験的）。 |

操作手順は[目的別ガイド](/maya_mmd_tools/guides)から探せます。エラーが出た場合は[トラブルシューティング](/maya_mmd_tools/reference/troubleshooting)を確認します。

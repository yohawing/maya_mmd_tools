---
title: 功能支持一览
description: 按功能列出模型与动画的支持情况，以及 MMD 菜单的结构。
---
本页汇总了 PMX・PMD 模型与 VMD・VPD 动画各项功能的支持情况。本工具目前为 Alpha 版，支持范围今后可能会有变化。运行环境与已知限制请参阅[兼容性](/maya_mmd_tools/zh-CN/reference/compatibility)。

图例：✅ 支持 · ℹ️ 部分支持／有限制 · 🧪 实验性

## 模型（PMX・PMD） [#モデルpmxpmd]

| 功能 | 状态 | 备注 |
| --- | --- | --- |
| [网格](/maya_mmd_tools/zh-CN/guides/import-model#sdefqdefの扱い) | ℹ️ | SDEF・QDEF 会以近似方式导入，变形效果相当于 BDEF4。附加 UV 作为元数据保留。 |
| [材质・纹理](/maya_mmd_tools/zh-CN/guides/rendering) | ℹ️ | 仅支持 DirectX 11。可在视口的 `Renderer > MMD Render`（渲染器 > MMD Render）中切换。 |
| 面向 Maya 的名称解析 | ✅ | 将名称转换为 Maya 可用的名称。如果图片无法显示，请[修复纹理路径](/maya_mmd_tools/zh-CN/guides/import-model#非asciiのテクスチャパスを修復する)。 |
| 骨骼・骨架・绑定（IK・付与・局部轴） | ℹ️ | 支持 PMX 2.0 的基本 IK、付与（赋予）、轴、物理后变形等。复杂绑定存在已知问题。 |
| [显示框](/maya_mmd_tools/zh-CN/guides/editing#表示枠を編集する) | ✅ | 可编辑显示框的名称、特殊框以及骨骼／表情项目。 |
| 表情（顶点・骨骼・材质・组・UV） | ℹ️ | 支持顶点、骨骼、材质和组表情。PMX 2.0 的 UV／附加 UV 表情（type 3～7）会保留元数据，但不会反映到 Maya 的 UV 集中。 |
| [物理（刚体・关节）](/maya_mmd_tools/zh-CN/guides/physics#剛体とジョイントの値を編集する) | ℹ️ | 性能和质量方面存在已知问题。尚不支持创建、复制、删除等操作。 |
| 导出 | 🧪 | PMX 2.0 导出为实验性功能，尚未在大量模型上完成验证。PMD 仅支持导入。 |

## 动画（VMD・VPD） [#アニメーションvmdvpd]

| 功能 | 状态 | 备注 |
| --- | --- | --- |
| [骨骼动画](/maya_mmd_tools/zh-CN/guides/animation) | ℹ️ | 支持基本的 MMD 绑定，但不支持复杂的机关结构。烘焙处理使用 [mmd-anim](https://github.com/yohawing/mmd-anim)。也支持作为 Time Editor 片段导入并与表情片段同时使用。 |
| VPD | ✅ | 可通过拖放导入。 |
| 表情动画 | ℹ️ | UV 表情尚未验证。材质表情会反映在标准材质预览（以近似方式显示颜色和不透明度）和 MMD Render 中。 |
| 相机动画 | ✅ | 创建 `mmd_camera` 并设置关键帧。灯光则通过驱动 `mmd_light` 控制器实现。 |
| IK 开启／关闭帧 | ℹ️ | 支持导入和烘焙。运行时烘焙会反映到最终姿势中；绑定模式下则会在 `mmdCcdIk.enabled` 上设置关键帧。 |
| 物理 | ℹ️ | 支持基于 Bullet 的实时计算和烘焙。导入后默认关闭，可在 `Physics`（物理演算）选项卡中开启。精度目前仍有限。 |
| [HumanIK・重定向](/maya_mmd_tools/zh-CN/guides/humanik) | 🧪 | 可在 MMD 模型之间迁移动作。 |
| [控制绑定](/maya_mmd_tools/zh-CN/guides/control-rig) | 🧪 | 可选择生成基于准标准骨骼结构的控制绑定。还原和烘焙方面存在已知问题。 |
| 导出 | 🧪 | 支持 VMD（角色・相机・灯光）和 VPD。角色仅支持烘焙导出；相机支持 `Bake Timeline` 和 `Preserve Keys`。尚不支持自阴影。 |

## MMD 菜单 [#mmdメニュー]

启用插件后，Maya 的菜单栏中会添加 `MMD` 菜单。

| 项目 | 内容 |
| --- | --- |
| `MMD Editor` | 打开主窗口，用于导入、导出，以及编辑材质、骨骼、表情、显示框和物理演算。 |
| `Repair Texture Paths` | 修复当前模型中无法显示的纹理路径。 |
| `Tools` | 附加工具的子菜单。包含通过词典转换 MMD 名称的 `Translate MMD Names`，以及将 VMD 作为片段处理的 `Time Editor`（`Import VMD as Clip...`、`Convert Animation to Clip`）。 |
| [`Animator Toolset`](/maya_mmd_tools/zh-CN/guides/animator-toolset) | 打开用于调整姿势和表情的工具集。 |
| `Manage Control Rig` | 打开控制绑定的管理窗口（实验性）。 |
| `HumanIK (Experimental)` | 打开用于 HumanIK 重定向的窗口（实验性）。 |

操作步骤可在[按目的分类的指南](/maya_mmd_tools/zh-CN/guides)中查找。如果出现错误，请在[故障排除](/maya_mmd_tools/zh-CN/reference/troubleshooting)中确认相应症状。

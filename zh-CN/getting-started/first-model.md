---
title: 加载第一个模型
description: 通过 MMD Editor 将 PMX 或 PMD 模型加载到 Maya 中，并在视口中确认显示效果。
---
通过 MMD Editor 导入 PMX 或 PMD 模型，并在视口中确认显示效果。请先完成[安装](/maya_mmd_tools/zh-CN/getting-started/installation)。如果要使用 MMD 着色器显示，请先将视口切换为 DirectX 11，然后再加载模型。

## 导入模型 [#モデルをインポートする]

![导入选项卡模型页面中的文件选择和导入按钮。图中 1 为 Browse...，图中 2 为 Import Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-import.png)

1. 选择 `MMD > MMD Editor`，打开 MMD Editor。
2. 打开 `Import`（导入）选项卡，显示 `Model`（模型）页面。
3. 在 `Model Import (PMX/PMD)`（模型导入 (PMX/PMD)）中，点击 `File Path`（文件路径）旁边的 `Browse...`（浏览...）（图中 1），选择 PMX 或 PMD 文件。
4. 点击 `Import Model`（导入模型）（图中 2）。

加载完成后，MMD Editor 顶部的 `Current Model`（当前模型）会选中刚加载的模型。之后的编辑和动作加载都以这个 `Current Model` 为对象。如果模型包含注释（如使用条款等），导入后会通过对话框显示。

将 PMX 或 PMD 文件直接拖放到 Maya 窗口中，也能以相同的设置导入。`Scale`（缩放）、`Use Namespace`（使用命名空间）、`Import Physics`（导入物理）等加载设置可以在 `Model` 页面左侧调整。各项设置的详细说明请参阅[导入模型](/maya_mmd_tools/zh-CN/guides/import-model)。

## 确认显示效果 [#表示を確かめる]

导入后，确认模型已显示在视口中。

- 如需以接近 MMD 的外观显示，请在视口的面板菜单中选择 `Renderer > MMD Render`（渲染器 > MMD Render）。详情请参阅[渲染](/maya_mmd_tools/zh-CN/guides/rendering)。
- 物理模拟在刚加载时处于关闭状态。如果要让头发或服装动起来，请在 `Physics`（物理模拟）选项卡中勾选 `Enable Physics`（启用物理）。详情请参阅[物理](/maya_mmd_tools/zh-CN/guides/physics)。

![物理模拟选项卡中的启用物理复选框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-physics.png)

如果存在 Maya 无法显示的纹理，导入后会弹出 `Some textures can't be displayed`（存在无法显示的纹理）对话框。点击 `Fix all`（全部修复）后，纹理会以英文和数字组成的文件名复制到当前 Maya 项目的 `sourceimages` 文件夹中，并重新指定。原始文件不会被修改。具体机制以及之后再修复的步骤，请参阅[导入模型](/maya_mmd_tools/zh-CN/guides/import-model)。

接下来请前往[加载第一个动画](/maya_mmd_tools/zh-CN/getting-started/first-animation)。

---
title: 导入模型
description: 介绍 PMX/PMD 模型的导入设置、从模板新建模型，以及名称转换和纹理修复的操作步骤。
---
本页汇总了导入 PMX/PMD 模型时的设置，以及导入时工具自动执行的名称转换和纹理修复。基本导入步骤请参阅[导入第一个模型](/maya_mmd_tools/zh-CN/getting-started/first-model)。

如果要用 MMD Render 显示模型，请在导入模型前将 Viewport 2.0 的渲染引擎切换为 DirectX 11。设置方法请参阅[安装](/maya_mmd_tools/zh-CN/getting-started/installation)和[渲染](/maya_mmd_tools/zh-CN/guides/rendering)。

## 选择导入设置 [#インポート設定を選ぶ]

这些设置位于 `MMD > MMD Editor` 的 `Import`（导入）选项卡中 `Model`（模型）页面的左侧。修改后的值会被保存，之后执行导入或拖放导入时也会沿用。

![导入选项卡模型页面左侧的设置。编号与下表对应](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-settings.png)

| 编号 | 设置 | 说明 |
| --- | --- | --- |
| 1 | `Scale`（缩放） | 导入时应用于模型的缩放倍率。 |
| 2 | `Use Namespace`（使用命名空间） | 为每个模型创建 Maya 命名空间，防止名称冲突。勾选 `Custom namespace`（自定义命名空间）后可以指定名称；留空则自动生成。 |
| 3 | `New File`（新建文件） | 在导入前新建场景。 |
| 4 | `Create MMD Control Rig`（创建 MMD 控制绑定） | 导入后创建控制绑定（实验性功能）。详情请参阅[控制绑定](/maya_mmd_tools/zh-CN/guides/control-rig)。 |
| 5 | `Separate Meshes by Material`（按材质拆分网格） | 按材质分别导入为独立的网格。 |
| 6 | `Auto-resolve textures`（自动修复纹理） | 自动修复包含非 ASCII 字符的纹理路径。默认启用。 |
| 7 | `Import Physics`（导入物理） | 根据 PMX 的物理数据创建刚体和关节。默认启用。 |

如果要多次导入同一个模型，或者场景中已有同名节点，请启用 `Use Namespace`。如果模型包含注释（如使用条款等），导入后会在对话框中显示。

## 从模板新建模型 [#テンプレートから新しいモデルを作る]

无需导入 PMX 文件，即可从附带的模板新建 MMD 模型。

![导入选项卡模型页面中的 New MMD Model 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-new-model.png)

1. 在 `Import`（导入）选项卡的 `Model`（模型）页面中，点击 `New MMD Model`（新建 MMD 模型）。
2. 在 `Template`（模板）中选择 `1ボーン1Cube` 或 `準標準ボーン`。
3. 输入 `Model Name (JP)`（模型名称（日文））和 `Model Name (EN)`（模型名称（英文）），然后点击 `OK`。

![New MMD Model 对话框，用于选择模板并输入日文和英文模型名称](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-create-dialog.png)

新建的模型会被选为 `Current Model`（当前模型）。接下来可以按照[编辑模型](/maya_mmd_tools/zh-CN/guides/editing)中的步骤编辑材质、骨骼、表情变形（Morph）等。

## 名称转换 [#名前の変換]

Maya 的节点名称不能使用日文等字符。因此，骨骼、材质、表情变形等的名称在导入时会通过词典转换为英文名称；词典中没有的名称则会转换为基于哈希值的安全名称。原始 PMX 名称与节点名称分开保存，可以在 MMD Editor 各选项卡中作为 `Japanese Name`（日文名称）和 `English Name`（英文名称）查看和编辑。

如果要在导入后批量重新设置英文名称，请使用 `MMD > Tools > Translate MMD Names`。

![在 Translate MMD Names 对话框中使用标准名称词典显示转换预览的界面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-translate-names.png)

1. 如果场景中有多个 MMD 模型，请在 Maya 中选择目标模型（场景中只有一个模型时会自动选中）。
2. 选择 `MMD > Tools > Translate MMD Names`。
3. 在 `Dictionary CSV` 中指定词典 CSV。默认值为附带的标准名称词典。
4. 点击 `Preview`，确认更改内容。
5. 如果检测到更改，`Apply` 会变为可用。点击 `Apply` 应用更改。

启用 `Also rename Maya nodes` 后，大纲视图中的节点名称也会改为安全且唯一的名称。应用的更改可以通过一次撤销还原。

## 修复非 ASCII 纹理路径 [#非asciiのテクスチャパスを修復する]

包含日文等字符的纹理路径可能无法被 Maya 读取，导致纹理不显示。启用 `Auto-resolve textures`（自动修复纹理）后，导入时会将相应纹理复制为以英文和数字命名的文件，并重新指定给材质。原始文件不会被修改。

如果有无法自动修复的纹理，导入后会打开 `Some textures can't be displayed`（部分纹理无法显示）对话框。

![列出无法显示的纹理的对话框，红框处为 Fix all 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-repair-textures.png)

1. 在列表中确认有问题的纹理及原因。选中某一行会显示完整路径。
2. 点击 `Fix all`（全部修复）。各文件会以英文和数字名称复制到当前 Maya 项目的 `sourceimages` 文件夹，并重新指定。
3. 如果要确认复制目标位置，请点击 `Open folder`（打开文件夹）。

如果要在导入后再次修复，请先在 MMD Editor 中将目标模型设为 `Current Model`（当前模型），然后选择 `MMD > Repair Texture Paths`。

> **注意**：指向模型文件夹之外的路径、不存在的文件以及不支持格式的文件无法修复。对话框的 `Problem`（问题）列会显示原因。

## SDEF/QDEF 的处理 [#sdefqdefの扱い]

PMX 的 SDEF/QDEF 权重会作为相当于 BDEF4 的线性蒙皮权重导入。由于不会还原 SDEF/QDEF 特有的变形效果，根据模型和动作的组合，关节附近的网格可能会显得变细。导出时也会以 BDEF4 格式输出。

## 限制事项 [#制限事項]

- PMD 仅支持导入。导出仅支持 PMX 2.0。
- 追加 UV 会作为元数据保留，但不会反映到 Maya 的 UV 集中。
- 不支持 PMX 2.1 的翻转变形（Flip Morph）、冲量变形（Impulse Morph）和软体。
- 对于具有复杂绑定的模型，IK 和赋予（付与）的行为存在已知问题。

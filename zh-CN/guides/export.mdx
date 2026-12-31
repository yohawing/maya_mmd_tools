---
title: 导出
description: 从 Maya 场景导出 PMX 模型、VMD 动作、VPD 姿势以及相机和灯光 VMD 的步骤。
---
PMX 模型、VMD 动作、VPD 姿势以及相机和灯光的 VMD，都在 `MMD > MMD Editor` 的 `Export`（导出）选项卡中导出。

> **注意**：导出是实验性功能。请先在 MMD 或 PMX Editor 中检查导出的文件，然后再使用。

导出的是 Maya 场景的当前状态。最初导入的 VMD 中的关键帧不会原样保留。

## 导出 PMX 模型 [#pmxモデルを書き出す]

![导出选项卡模型页面中的保存位置设置和导出按钮。图中 1 为 Browse...，图中 2 为 Export Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-model.png)

1. 打开 `MMD > MMD Editor`，在顶部的 `Current Model`（当前模型）中选择要导出的模型。
2. 打开 `Export`（导出）选项卡的 `Model`（模型）页面。
3. 点击 `File Path`（文件路径）旁边的 `Browse...`（浏览...）（图中 1），指定保存位置。
4. 点击 `Export Model`（导出模型）（图中 2）。

## 导出 VMD 动作 [#vmdモーションを書き出す]

![导出选项卡的动画页面。图中 1 为 Format，2 为 Use frame range，3 为 Browse...，4 为 Export Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-animation.png)

1. 在 `Current Model`（当前模型）中选择要导出的模型。
2. 打开 `Export`（导出）选项卡的 `Animation`（动画）页面，在 `Format`（格式）（图中 1）中选择 `VMD`。
3. 如果只导出部分范围，请勾选 `Use frame range`（使用帧范围）（图中 2），然后指定 `Start`（开始）和 `End`（结束）。
4. 点击 `File Path`（文件路径）旁边的 `Browse...`（浏览...）（图中 3）指定保存位置，然后点击 `Export Animation`（导出动画）（图中 4）。

导出时会对当前时间轴（或指定的范围）进行烘焙。

## 导出 VPD 姿势 [#vpdポーズを書き出す]

1. 在 `Current Model`（当前模型）中选择要导出的模型，并将时间轴移到要导出的帧。
2. 在 `Animation`（动画）页面的 `Format`（格式）中选择 `VPD`。
3. 在 `File Path`（文件路径）中指定保存位置，然后点击 `Export Pose`（导出姿势）。

导出的是模型在当前帧求值后的姿势。

## 导出相机和灯光 [#カメラとライトを書き出す]

即使没有选择模型，也可以导出相机 VMD。如果场景中有 MMD 相机，则导出该相机；如果没有，则导出在 Maya 中选中的一个相机。

![导出选项卡的相机页面。图中 1 为 Export Strategy，2 为 Light，3 为 Browse...，4 为 Export Camera](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-camera.png)

1. 打开 `Export`（导出）选项卡的 `Camera`（相机）页面。
2. 选择 `Export Strategy`（导出方式）（图中 1）。

    | 导出方式 | 说明 |
    | --- | --- |
    | `Bake Timeline` | 对时间轴进行烘焙。可以通过 `Use frame range`（使用帧范围）指定范围。 |
    | `Preserve Keys` | 保留相机的关键帧进行导出。无法指定范围。 |

3. 如果还要导出灯光动作，请勾选 `Light`（灯光）（图中 2）。
4. 点击 `File Path`（文件路径）旁边的 `Browse...`（浏览...）（图中 3）指定保存位置，然后点击 `Export Camera`（导出相机）（图中 4）。

## 查看导出前的验证结果 [#書き出し前の検証を確認する]

导出前会对数据进行验证，状态和验证结果显示在 `Export`（导出）选项卡的右侧（初始状态为 `Editing`（编辑中））。点击验证结果下方的 `Copy`（复制）按钮可以复制其内容。

![导出选项卡的状态显示和验证结果栏](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-validation.png)

- 如果存在错误，则不会导出，状态变为 `Blocked`（已阻止）。请修正问题后重新执行。
- 如果只有警告，会弹出确认对话框。检查内容后，要继续导出请点击 `Export Anyway`（仍然导出），要中止请点击 `Cancel`（取消）。

## 限制 [#制限事項]

- 不支持导出 PMD。模型将导出为 PMX 2.0。
- SDEF 和 QDEF 权重会导出为 BDEF4。
- 不支持导出 VMD 的自阴影动作。
- VMD 使用 CP932（Shift_JIS 系字符编码）保存骨骼和变形的名称。如果名称中包含简体字等 CP932 中没有的字符，对应的动作不会被导出，该名称会显示在警告中。改为 CP932 能够表示的名称后即可导出。
- 重新导入已导出的 VMD，或保存场景后重新打开时，腿部、头发等由 IK 驱动的骨骼在某些帧上的角度可能会变化几度。这是因为在某些姿势下，即使输入只有极微小的差异，IK 的计算结果也会改变。关键帧不会丢失。不使用 IK 的骨骼，其动作在 VMD 曲线的精度范围内（位置 0.001、角度 0.1 度）保持一致。
- 无法导出包含 PMX 2.1 翻转变形（Flip Morph）、冲量变形（Impulse Morph）或软体的数据。

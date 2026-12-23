---
title: HumanIK
description: 使用 Maya 的 HumanIK 将动作重定向到 MMD 模型的步骤。
---
使用 Maya 的 HumanIK，将某个 MMD 模型的动作重定向到体型不同的另一个 MMD 模型上。所有操作都在通过 `MMD > HumanIK (Experimental)` 打开的 `HumanIK (Experimental)` 窗口中进行。

> **注意**：使用 HumanIK 进行重定向是一项实验性功能，主要用于已导入的 MMD 模型之间的重定向。开始操作前请先保存场景。

下文将带有动作的模型称为“源”，将接收动作的模型称为“目标”。

## 设置模型 [#モデルをセットアップする]

将源模型和目标模型设置为可供 HumanIK 使用。

![HumanIK (Experimental) 窗口中的 Set Up Selected Model 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-setup.png)

1. 导入源模型和 VMD 动作，然后导入目标模型。
2. 选择 `MMD > HumanIK (Experimental)`。
3. 在 Maya 中选中源模型，然后点击 `Set Up Selected Model`（设置所选模型）。
4. 按相同步骤设置目标模型。

设置完成的模型会显示在 `Character`（角色）和 `SOURCE` 列表中。

## 预览动作 [#モーションをプレビューする]

![HumanIK (Experimental) 窗口中的 SOURCE 选择栏](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-preview.png)

1. 在 `Character`（角色）中选择目标模型。
2. 在 `SOURCE` 中选择源模型。

源与目标随即建立连接，播放时间轴时，目标会跟随源的动作运动。在 `SOURCE` 中选择 `(none)`（（无））即可断开连接。

`SOURCE` 也可以指定场景中已完成角色定义的 HumanIK 角色。

## 烘焙动作 [#モーションをベイクする]

将预览中确认过的动作作为关键帧保存到目标上。

![HumanIK (Experimental) 窗口中的烘焙设置。图中 1 为 Start，2 为 Bake to Control Rig，3 为 Bake to MMD Rig，4 为 Execute Bake](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-bake.png)

1. 在 `Bake`（烘焙）部分的 `Start`（开始）（图中 1）和 `End`（结束）中指定要烘焙的帧范围（如果该部分处于折叠状态，请点击 `Bake` 展开）。
2. 选择烘焙目标。

    | 编号 | 烘焙目标 | 说明 |
    | --- | --- | --- |
    | 2 | `Bake to Control Rig`（烘焙到控制装备） | 将关键帧设置到 HumanIK 的控制装备上。需要事先通过 `Create Control Rig`（创建控制装备）创建控制装备。烘焙后，在执行 `Restore MMD Rig`（恢复 MMD 装备）之前都可以继续编辑。 |
    | 3 | `Bake to MMD Rig`（烘焙到 MMD 装备） | 将关键帧设置到目标的 MMD 骨骼上（默认）。腿部 IK 也会一并烘焙，完成后预览随即结束。 |

3. 点击 `Execute Bake`（执行烘焙）（图中 4）。

烘焙到 MMD 装备的动作可以按照[导出](/maya_mmd_tools/zh-CN/guides/export)中的步骤导出为 VMD。

## 恢复 MMD 装备 [#mmdリグを復元する]

![HumanIK (Experimental) 窗口中的 Restore MMD Rig 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-restore.png)

在 HumanIK 中的操作完成后，请点击 `Restore MMD Rig`（恢复 MMD 装备）。HumanIK 的控制装备和目标的预览会随之结束，之前临时断开的 MMD 腿部 IK、付与和约束连接也会恢复原状。HumanIK 的角色定义会保留。

> **注意**：请勿通过大纲视图等直接删除 HumanIK 正在使用的节点。解除状态时，请务必使用 `Restore MMD Rig`。

## 限制事项 [#制限事項]

- 只有已导入的 MMD 模型才能被设置为目标（`Character`（角色））。
- 设置时会进行 T 姿势调整，但对于部分模型，手臂角度等处可能仍会残留细微偏差（即使出现警告，处理也会继续进行）。
- 处于目标预览状态或启用了 HumanIK 控制装备的模型无法导入 VMD。如需导入，请先执行 `Restore MMD Rig`（恢复 MMD 装备）。
- HumanIK 和 MMD 控制装备不能同时编辑同一个模型。

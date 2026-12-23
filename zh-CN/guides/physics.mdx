---
title: 物理
description: 使用 Bullet 驱动 PMX 的刚体与关节，进行实时播放、碰撞体检查、数值编辑和烘焙。
---
使用 Bullet 计算 PMX 模型的刚体和关节，让头发和服装动起来。可以通过两种方式使用：一种是随时间轴计算的实时播放，另一种是将结果保存为关键帧的烘焙。

> **注意**：物理模拟目前存在已知的性能和质量问题，精度仍然有限。根据模型和动作的不同，摆动效果可能与 MMD 不一致。

## 导入刚体和关节 [#剛体とジョイントを読み込む]

在 `Import`（导入）选项卡中启用 `Import Physics`（导入物理）后导入 PMX，即可创建刚体和关节。此设置默认启用。对于不需要物理的模型，请在导入前取消勾选。

![导入选项卡模型页面中的 Import Physics 复选框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-import-option.png)

刚导入时，物理模拟处于关闭状态。

## 实时播放 [#リアルタイムで再生する]

![物理选项卡中的 Enable Physics 复选框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-enable.png)

1. 打开 `MMD > MMD Editor`，在 `Current Model`（当前模型）中选择目标模型。
2. 打开 `Physics`（物理）选项卡。
3. 勾选 `Enable Physics`（启用物理）。
4. 播放时间轴。

取消勾选后，物理模拟将停止。只有在选中带有物理数据的模型时，才能使用 `Enable Physics`。

> **注意**：物理的开启／关闭也会影响共享同一物理世界的其他模型。

物理模拟是基于上一时刻的状态向前推进计算的，因此反向拖动时间轴或跳转到相距较远的帧时，模拟会被重置。查看结果时，请从起始帧开始连续播放。

## 检查碰撞体 [#コライダーを確認する]

在 `Physics`（物理）选项卡中勾选 `Show Colliders`（显示碰撞体）后，刚体的形状会显示在视口中。如果头发或服装穿入身体，请检查碰撞体的大小和位置。

![物理选项卡中的 Show Colliders 复选框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-show-colliders.png)

## 编辑刚体和关节的数值 [#剛体とジョイントの値を編集する]

在 `Physics`（物理）选项卡中，可以通过参照 PMX Editor 的项目来编辑刚体和关节的数值。

![物理选项卡中的刚体列表和刚体数值。图中 1 为 Shape，2 为 Physics Mode，3 为 Related Bone，4 为 Collision Group，5 为 Non-collision Groups，6 为 Mass](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-rigid-body-values.png)

1. 在左侧的 `Rigid Bodies`（刚体）或 `Joints`（关节）选项卡中选择项目。可以使用下方的 `Search rigid bodies...`（搜索刚体...）或 `Search joints...`（搜索关节...）按名称筛选。
2. 在右侧的表单中修改数值。
3. 点击右侧窗格底部的 `Apply`（应用）将更改应用到场景。要放弃更改，请点击 `Reset`（重置）。

对于刚体，可以编辑 `Shape`（形状）（图中 1）、`Physics Mode`（物理模式）（图中 2：`Bone`（跟随骨骼）、`Physics`（物理模拟）、`Physics + Bone`（物理模拟 + 骨骼））、`Related Bone`（关联骨骼）（图中 3）、`Collision Group`（碰撞组）（图中 4）、`Non-collision Groups`（非碰撞组）（图中 5）、`Mass`（质量）（图中 6）、`Linear Damping`（移动衰减）、`Angular Damping`（旋转衰减）、`Restitution`（反弹力）、`Friction`（摩擦力）等。对于关节，可以编辑 `Joint Type`（关节类型）、所连接的 `Rigid Body A`（刚体 A）和 `Rigid Body B`（刚体 B）、移动和旋转的上下限，以及弹簧的数值。

![物理选项卡中的关节列表和关节数值。图中 1 为 Joint Type，2 为 Rigid Body A，3 为 Rigid Body B](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-joint-values.png)

已应用的更改可以通过 Maya 的撤销功能还原。

## 烘焙物理 [#物理をベイクする]

如果想将物理模拟的结果保存为关键帧，请在导入 VMD 时进行烘焙。

![动画页面中的烘焙设置和导入按钮。图中 1 为 Bake Motion，2 为 Bake Physics，3 为 Import Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-bake.png)

1. 打开 `Import`（导入）选项卡的 `Animation`（动画）页面。
2. 勾选 `Bake Motion`（烘焙动作）（图中 1）和 `Bake Physics`（烘焙物理）（图中 2）。
3. 选择 VMD，然后点击 `Import Animation`（导入动画）（图中 3）。

烘焙后的关键帧可以作为普通动画播放，因此无需在每次播放时计算物理模拟。

如果使用了控制绑定，可以按照[为物理驱动的骨骼手动设置关键帧](/maya_mmd_tools/zh-CN/guides/control-rig#物理で動くボーンを手付けする)中的步骤，将头发和裙子的运动转换为控制器的关键帧。

## 限制事项 [#制限事項]

- 实时播放仅支持带弹簧的 6DOF（Spring 6DOF）关节类型。
- 不支持创建、复制或删除刚体和关节。
- 不支持缓存物理模拟结果。
- 不支持 PMX 2.1 的软体。
- 服装与身体的碰撞无法保证在所有模型和动作中都不会出现穿模。

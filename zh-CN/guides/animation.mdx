---
title: 动画
description: 介绍如何导入VMD动作、VPD姿势、相机和灯光，以及如何使用Animator Toolset调整姿势。
---
导入VMD动作和VPD姿势，并将其应用到模型、相机和灯光上。本页还介绍了如何使用Animator Toolset调整姿势。最简步骤请参阅[导入第一个动画](/maya_mmd_tools/zh-CN/getting-started/first-animation)。

## 普通VMD的导入目标 [#通常のvmd読み込み先]

VMD导入到哪里，取决于其中包含的数据类型。

| VMD内容 | 导入目标 |
| --- | --- |
| 骨骼、表情（Morph）、IK开/关 | MMD Editor顶部`Current Model`（当前模型）中选中的模型 |
| 相机 | 场景中的`mmd_camera`（不存在时会自动创建） |
| 灯光 | `mmd_light`控制器 |

只含相机或灯光数据的VMD，不选模型也能导入。导入含骨骼或表情的VMD前，需要先在`Current Model`中选择目标模型。

## 导入VMD [#vmdを読み込む]

![Import选项卡中Animation页面的右侧。图中1为Browse...，2为Import Animation，3为File History](/maya_mmd_tools/blume-assets/content/_/2fff42ba5b342efc.png)

1. 打开`MMD > MMD Editor`，在顶部的`Current Model`（当前模型）中选择目标模型。
2. 打开`Import`（导入）选项卡，切换到`Animation`（动画）页面。
3. 点击`VMD File`（VMD文件）旁边的`Browse...`（浏览...）（图中1），选择VMD文件。
4. 检查左侧的设置，然后点击`Import Animation`（导入动画）（图中2）。

也可以将VMD文件直接拖放到Maya窗口中导入。应用目标按以下顺序确定：同时拖入的PMX/PMD模型、Maya中当前选中的MMD模型、场景中唯一的MMD模型。如果场景中有多个模型且一个都没选，会显示警告，并且不会导入。

导入历史显示在`File History`（文件历史）（图中3）中。双击某一项，即可将其路径填入输入框。

## 选择导入设置 [#読み込み設定を選ぶ]

`Animation`（动画）页面左侧的设置如下。

![Import选项卡中Animation页面左侧的设置。编号与下表对应](/maya_mmd_tools/blume-assets/content/_/0c3a2b84f08e1140.png)

| 编号 | 设置 | 说明 |
| --- | --- | --- |
| 1 | `Frame Rate`（帧率） | 导入VMD时使用的帧率，可选24、30或60。MMD的标准帧率为30fps。 |
| 2 | `Bake Motion`（烘焙动作） | 将所有帧烘焙为关键帧。不会创建IK和付与（Append）的绑定。 |
| 3 | `Bake Physics`（烘焙物理） | 将物理模拟的结果也烘焙为关键帧。仅在启用`Bake Motion`时可用。详情请参阅[物理](/maya_mmd_tools/zh-CN/guides/physics)。 |
| 4 | `Reduce Bake Keys`（精简烘焙关键帧） | 在误差允许范围内精简烘焙得到的关键帧。仅在启用`Bake Motion`时可用。 |
| — | `Reduce Quality`（精简质量） | `Reduce Bake Keys`的精简强度。1.0为最高精度，0.0为最大精简。仅在同时启用`Bake Motion`和`Reduce Bake Keys`时显示。 |
| 5 | `Clear Existing Motion`（清除现有动作） | 导入前，删除目标模型已有的VMD关键帧和`VMD_Motion`层。 |

启用`Bake Motion`后，即可选择`Bake Physics`和`Reduce Bake Keys`；再启用`Reduce Bake Keys`，会出现`Reduce Quality`滑块。

![启用Bake Motion后可选择Bake Physics和Reduce Bake Keys，再启用Reduce Bake Keys后显示Reduce Quality的操作演示](/maya_mmd_tools/blume-assets/content/_/7198eaa116e49201.gif)

禁用`Bake Motion`时，IK和付与会以Maya绑定的形式重现，关键帧则设置在这些绑定的输入上。对于复杂的动作，启用`Bake Motion`更能还原MMD中的原始动作。

为同一模型重新导入另一个VMD时，启用`Clear Existing Motion`，可避免与之前的动作混在一起。

## 将VMD作为Time Editor片段导入 [#vmdをtime-editorのクリップとして読み込む]

此功能需要v0.9.0及以上版本。可以将VMD动作作为Time Editor的片段（Clip）来管理，从而串联多段动作，或在身体动作上叠加表情。

如果要驱动模型，请先[导入模型](/maya_mmd_tools/zh-CN/guides/import-model)。

1. 选择`MMD > Tools > Time Editor > Import VMD as Clip...`，然后选择VMD文件。
2. 如果是模型动作，在`Target`（目标）中选择目标模型，然后点击`Import`（导入）。只含相机数据的VMD会自动导入到MMD相机。
3. 如需添加表情，按相同步骤导入只含表情的VMD。它会与身体片段同时播放。

连续导入驱动同一组骨骼的VMD时，后一个片段会接在前一个片段的末尾。灯光动作不会包含在片段中。

### 将现有关键帧转换为片段 [#既存のキーをクリップへ変換する]

1. 选择`MMD > Tools > Time Editor > Convert Animation to Clip`。
2. 在`Target`（目标）中选择目标模型或`MMD Camera`。
3. 点击`Convert`（转换）。

转换后，目标关键帧会移入片段。Time Editor中出现片段后，播放时间轴检查动作。

### 无法添加片段时 [#クリップを追加できないとき]

动画层上的动作无法直接转换为片段。请保留原场景，在另一个场景中导入模型，再通过`Import VMD as Clip...`添加VMD。

已由片段驱动的模型或MMD相机，无法用常规方式导入VMD。要追加VMD，同样请使用`Import VMD as Clip...`。

## IK的开/关 [#ikのオンオフ]

VMD中包含的IK开/关切换也会被导入。启用`Bake Motion`（烘焙动作）时，反映了切换效果的最终姿势会被记录为关键帧；禁用时，关键帧会设置在`mmdCcdIk.enabled`上。

## 相机与灯光 [#カメラとライト]

导入相机VMD后，关键帧会设置在`mmd_camera`上。要在视口中查看相机动作，请将显示相机切换为`mmd_camera`。如需手动制作相机动作，请点击`Animation`（动画）页面中的`Create MMD Camera`（创建MMD相机）。场景中没有MMD相机时会新建一个；已有时则会选中该相机的控制器。

![Animation页面中的Create MMD Camera按钮](/maya_mmd_tools/blume-assets/content/_/0125820ce2b0fef5.png)

灯光VMD用于驱动`mmd_light`控制器。MMD Render的自阴影设置也保存在`mmd_light`中。详情请参阅[渲染](/maya_mmd_tools/zh-CN/guides/rendering)。

## 应用VPD姿势 [#vpdポーズを適用する]

VPD文件通过拖放到Maya窗口中来应用。

1. 在Maya中选择要应用姿势的MMD模型（场景中只有一个模型时，不选也会应用）。
2. 将时间轴移到要设置关键帧的帧。
3. 将VPD文件拖放到Maya窗口中。

姿势应用后，会在当前帧设置关键帧。如果场景中有多个MMD模型且一个都没选，会显示警告，并且不会应用。

## 手动调整姿势 [#ポーズを手で調整する]

打开`MMD > Animator Toolset`，可以从拾取器中选择骨骼或表情来调整姿势。

![Animator Toolset窗口全貌](/maya_mmd_tools/blume-assets/content/_/d2f58d2049fd82a4.png)

- 切换`Body`（身体）、`Finger`（手指）、`Morph`（表情）、`Display`（显示框）选项卡，可以选择骨骼或调整表情数值。
- 在`Body`或`Finger`选项卡中，可以用底部的图标按钮执行`Reset Pose`（重置姿势：恢复初始姿势）和`Mirror`（镜像：左右翻转姿势）。
- 顶部`Visibility`（显示）旁边的图标按钮用于切换`Mesh`（网格）、`Joints`（骨骼）、`Colliders`（碰撞体）、`Control Rig`（控制绑定）的显示状态。

## 限制事项 [#制限事項]

- 支持基本的MMD绑定，但不支持带有复杂机关的模型。
- UV表情（UV Morph）动画尚未经过验证。
- 材质表情（Material Morph）在普通视口中以近似的颜色和不透明度显示。
- 启用了HumanIK目标预览或HumanIK控制绑定的模型无法导入VMD。请先在[HumanIK](/maya_mmd_tools/zh-CN/guides/humanik)中执行`Restore MMD Rig`（恢复MMD绑定）。
- 通过UI导入时，如果同时启用`Create MMD Control Rig`（创建MMD控制绑定）和`Bake Motion`（烘焙动作），将优先执行`Bake Motion`，动作不会导入到控制绑定中。

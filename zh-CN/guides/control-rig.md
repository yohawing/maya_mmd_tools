---
title: 控制绑定
description: 为采用准标准骨骼结构的模型创建控制绑定，并使用 Maya 控制器手动制作动作的步骤。
---
如果已经导入了 VMD，请在创建绑定后[迁移动作](/maya_mmd_tools/zh-CN/guides/control-rig#リグ間でモーションを移す)。

> **注意**：控制绑定是实验性功能，还原和烘焙存在已知问题。开始操作前请先保存场景。

## 创建控制绑定 [#コントロールリグを作成する]

可以在导入模型时创建控制绑定，也可以在导入后通过 `MMD > Manage Control Rig` 创建。

如需在导入时创建，请在 `Import`（导入）选项卡的 `Model`（模型）页面中勾选 `Create MMD Control Rig`（创建 MMD 控制绑定），然后导入 PMX。绑定会自动连接到模型，之后导入的 VMD 会直接导入到控制绑定上。

![导入选项卡模型页面中的 Create MMD Control Rig 复选框](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-import-option.png)

如需在导入后创建，请按以下步骤进行设置。

![MMD 控制绑定管理窗口中的 Setup 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-setup.png)

1. 选择 `MMD > Manage Control Rig`。如果从[动画师工具集](/maya_mmd_tools/zh-CN/guides/animator-toolset)打开，请点击右下角的 `Manage rig`（管理绑定）。
2. 在顶部的下拉菜单中选择目标角色。如果列表中没有该角色，请点击 `Refresh`（刷新）。
3. 点击 `Setup`（设置）。

## 在绑定之间迁移动作 [#リグ間でモーションを移す]

如果想用控制器编辑 MMD 骨骼上已有的动作，或者想把编辑后的动作还原到骨骼上，就需要在绑定之间转换关键帧。这一操作称为烘焙。

### v0.9.0 及以上版本 [#v090以降]

1. 点击动画师工具集右下角的 `Bake…`（烘焙…）。
2. 如需用控制器编辑，请选择“MMD → 控制绑定”；如需将编辑结果还原到骨骼，请选择“控制绑定 → MMD”。
3. 确认目标模型以及起始帧和结束帧，然后点击“烘焙”。

![在统一烘焙对话框中选择 MMD → Control Rig 的界面](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-dialog.png)

绑定会针对整个模型进行切换。如需迁移全部动作，请指定从动作开头到结尾的范围。

### v0.8.5

在绑定管理窗口中选择目标角色，然后根据转换方向使用以下按钮。

**用控制器编辑时**，点击 `Bake to Control Rig`。

![绑定管理界面中将动作迁移到控制器的按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-control.png)

**将编辑结果还原到骨骼时**，点击 `Bake to MMD Rig`。还原后的动作可以按照[导出](/maya_mmd_tools/zh-CN/guides/export)中的步骤导出为 VMD。

![绑定管理界面中将动作还原到骨骼的按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-mmd.png)

## 手臂的 IK/FK 切换与范围烘焙 [#腕のikfk切替と範囲ベイク]

此功能适用于 v0.9.0 及以上版本。依次旋转肩部和肘部来摆出姿势的方法称为 FK，通过移动手腕来决定手臂弯曲方式的方法称为 IK。

### 切换手臂的 IK/FK [#腕をikfkで切り替える]

![启用控制绑定时的 Animator Toolset，左右手臂旁显示 IK 按钮，右下角显示 Manage rig 和 Bake… 按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-arm-ik-picker.png)

1. 在 `Animator Toolset` 的身体拾取器中，点击左臂或右臂的“IK”按钮。
2. 手腕控制器会在保持当前姿势的状态下被选中，同时启用手臂 IK 那一侧的肩 P（Shoulder P）控制器会暂时隐藏。移动和旋转手腕；如需改变肘部朝向，请点击拾取器中的上臂并进行旋转。
3. 再次点击“IK”即可切换回 FK，肩 P 控制器会恢复显示，当前姿势会记录为该帧的 FK 关键帧。手臂 IK 与 FK 的切换本身无法设置关键帧。

如果手臂伸成一条直线而无法弯曲，请先稍微旋转上臂，再移动手腕。此外，上臂和大腿控制器也会跟随 IK 姿势。

### 对手臂或腿部进行范围烘焙 [#腕や脚を範囲ベイクする]

![在统一烘焙对话框中选择 FK → IK 的界面，用于指定要转换的手臂/腿部以及起始和结束帧](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-limb-bake.png)

1. 打开“烘焙…”，选择模型以及“FK → IK”或“IK → FK”。
2. 选择要转换的手臂或腿部。可以同时选择多个部位。对于腿部，请使脚部 IK 和脚尖 IK 的开关状态保持一致。
3. 确认“开始”和“结束”。如果在时间滑块中选择了区间，则填入该范围；如果没有选择，则填入播放范围。数值可以直接修改。
4. 点击“烘焙”后，指定范围内的每一帧都会设置关键帧。请在视口中连同区间前后一起播放，确认姿势没有突变。烘焙后立即执行一次“撤销”即可取消。

> **注意**：对于手臂以及没有切换关键帧的腿部，IK 与 FK 的切换会影响到指定范围之外。如需保持全部动作，请指定整个范围。

“FK → IK”会保留原有的 FK 关键帧。如果区间内存在 IK 关键帧，转换将中止。“IK → FK”会更新区间内的 FK 关键帧。

将鼠标悬停在界面底部的消息上，即可查看完整的错误信息。

使用 [Time Editor 片段](/maya_mmd_tools/zh-CN/guides/animation)驱动动作时，无法执行会导致片段动作丢失的操作。如需切换绑定或烘焙，请在转换为片段之前的场景中进行操作。

## 还原 MMD 绑定与删除绑定 [#mmdリグを復元するリグを削除する]

如果想把编辑后的动作保留在骨骼上，请先按照[在绑定之间迁移动作](/maya_mmd_tools/zh-CN/guides/control-rig#リグ間でモーションを移す)中的步骤进行烘焙。

![绑定管理界面中从左到右依次为设置、还原、删除按钮。图中 1 为还原，2 为删除](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-restore-delete.png)

如需保留控制绑定并恢复原来的连接，请点击 `Restore MMD rig`（图中 1）。

如果不再需要控制绑定本身，请点击 `Delete rig`（图中 2）。该操作会先恢复原来的连接，然后删除控制绑定。

恢复或删除控制绑定时，未使用动画层所做的编辑会丢失。动画层上的编辑会保留。

创建物理控制器后，重新加载上次导入的同一 VMD 会替换上次的动作，并保留您自行添加的动画层。

## 为物理驱动的骨骼手动制作动作 [#物理で動くボーンを手付けする]

也可以为头发、裙子等由物理驱动的骨骼创建控制器。此功能可用于已设置控制绑定的模型。

> **注意**：物理的开关也会影响共享同一物理世界的其他模型。烘焙后，该物理世界的物理模拟将停止。

### 使用物理控制器（v0.9.0 及以上版本） [#物理コントローラーを使うv090以降]

![物理控制器的操作。图中 1 为创建，2 为切换物理，3 为删除](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-physics.png)

1. 在绑定管理的 `Physics Controls` 中点击 `Create`（图中 1）。
2. 取消勾选 `Enable Physics`（图中 2）。
3. 在视口中移动控制器并设置关键帧。

如需将物理模拟的动作保留为关键帧，请勾选图中 2。在动画师工具集的“烘焙…”中选择“物理 → 控制器”，确认模型和范围后点击“烘焙”。

如需删除物理控制器，请点击图中 3 的 `Delete`。已设置的关键帧会转移到骨骼上。

### 使用物理控制器（v0.8.5） [#物理コントローラーを使うv085]

![旧版界面中物理控制器的操作。图中 1 为创建，2 为切换物理，3 为烘焙](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-secondary.png)

在绑定管理的 `Create Controllers from Physics` 中，通过图中 1 创建控制器。手动调整时，请取消勾选图中 2。如需将当前播放范围内的物理模拟转换为关键帧，请勾选图中 2，然后点击图中 3 的 `Bake`。

## 限制事项 [#制限事項]

- 控制绑定基于准标准骨骼结构创建。
- 腿部旋转，以及连接与骨骼变形（Bone Morph）冲突的骨骼，只能在控制绑定上进行操作。
- VMD 导出有时无法用 VMD 曲线完全再现帧与帧之间的动作。此时会显示警告，并指出差异最大的骨骼或变形（morph）。整数帧上的值保持一致。
- 通过 UI 导入时，如果同时启用 `Create MMD Control Rig`（创建 MMD 控制绑定）和 `Bake Motion`（烘焙动作），将优先执行 `Bake Motion`。
- HumanIK 与 MMD 控制绑定不能同时编辑同一个模型。

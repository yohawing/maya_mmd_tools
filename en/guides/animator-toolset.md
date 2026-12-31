---
title: Animator Toolset
description: >-
  Use the Animator Toolset pickers for body bones, fingers, morphs, and display
  frames to adjust poses and facial expressions.
---
`MMD > Animator Toolset` opens a window for selecting bones, fingers, and morphs from pickers to adjust poses and expressions. It docks separately from the MMD Editor, so you can keep it beside the viewport while animating.

On models with an active control rig, selections and pose actions automatically target the controllers.

![Overview of the Animator Toolset window on the Body tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset.png)

## Switch target model and visibility [#対象モデルと表示を切り替える]

- **Model selector**: Choose the target model from the drop-down menu at the top of the window. After adding or removing models, click the refresh button on the far right to update the list.
- **`Visibility`**: Four icon buttons appear from left to right: `Mesh`, `Joints`, `Colliders`, and `Control Rig`. Each click cycles through three states: **visible → reference (unselectable) → hidden**. `Control Rig` is enabled only when the selected model has a control rig.

## Select body bones on the Body tab [#bodyタブで体のボーンを選ぶ]

On the `Body` tab, select parts of the body from a humanoid picker.

- **Click to select**: Left-click a region to select its bone or controller. Click the background to clear the selection.
- **Multi-select and marquee select**: Hold `Shift` while clicking or dragging to add to the selection, or hold `Ctrl` to remove from the selection. Drag from the background to select all regions inside the marquee rectangle.
- **Select all and clear**: Click `ALL` to select every bone, or `Clear` to clear the selection.
- **Jump to the finger picker**: Click the left or right hand to switch to the `Finger` tab.
- **IK on/off**: Click the left or right `IK` buttons near the feet to toggle leg IK and key the state at the current frame. When a control rig is active, `IK` buttons also appear beside the left and right arms to switch arm IK/FK (see [Control Rig](/maya_mmd_tools/en/guides/control-rig#腕をikfkで切り替える) for details).

## Select fingers on the Finger tab [#fingerタブで指を選ぶ]

On the `Finger` tab, click or drag across finger joints on either hand to select them. Just like on the `Body` tab, `Shift` adds to the selection, `Ctrl` removes from the selection, and dragging from the background performs a marquee selection.

![The Finger tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-finger.png)

Click `‹ Back to Body` at the top left to return to the `Body` tab.

## Adjust expressions on the Morph tab [#morphタブで表情を調整する]

On the `Morph` tab, adjust facial and shape morphs with sliders.

![The Morph tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-morph.png)

- **Switch view mode**: Use the drop-down at the top to switch between `Normal` (grouped by Brow, Eye, Mouth, and Other) and `Display frames` (organized by PMX display frames).
- **Search morphs**: Click the search icon at the top right to open the search field and filter morphs by name. While a filter is active, the icon stays highlighted even if the field is collapsed.
- **Multi-select and synchronized editing**: Click a row to select it, `Ctrl`-click to add or remove individual rows, or `Shift`-click to select a range. Moving a slider while multiple rows are selected applies the same value to all selected morphs at once.
- **Set keyframes**: With one or more morph rows selected, press Maya's Set Key hotkey (`S` by default) to key them on the current animation layer.

## Select from display frames on the Display tab [#displayタブで表示枠から選ぶ]

On the `Display` tab, PMX display frames are shown as a tree. Click an entry to select its bone or controller.

![The Display tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-display.png)

The `Display` tab is for selection only. To add display frames or reorder their entries, use the `Display Pane` tab in the MMD Editor. See [Editing Models](/maya_mmd_tools/en/guides/editing#表示枠を編集する) for the steps.

## Reset, mirror, and bake poses [#ポーズのリセットミラーとベイク]

The following buttons appear at the bottom of the window.

- **`Reset Pose`**: The circular arrow icon at the bottom left (`Body` and `Finger` tabs only). Resets the selected bones or controllers to their initial pose, or resets the entire model when nothing is selected.
- **`Mirror`**: The flip icon at the bottom left (`Body` and `Finger` tabs only). Mirrors the pose of the selected bones or controllers onto the opposite side. If the opposite side is keyed, a key is set at the current frame. For keys on an animation layer, the key goes to the selected layer, or to the layer that already holds the keys if none is selected.
- **`Manage rig`**: Opens the Control Rig Manager window.
- **`Bake…`**: Opens the unified bake dialog to bake in either direction between MMD and the control rig, range-bake arm and leg `FK → IK` / `IK → FK`, or bake physics to controllers. See [Control Rig](/maya_mmd_tools/en/guides/control-rig) for the steps.

The status line at the very bottom shows the latest result or error message. Hover over a long message to see its full text in a tooltip.

## Limitations [#制限事項]

- The picker supports standard and semi-standard MMD bone layouts. Some regions may not be selectable on models that do not include the corresponding bones.
- Arm IK/FK switching and `Bake…` require a model with a control rig set up.

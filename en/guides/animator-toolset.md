---
title: Animator Toolset
description: >-
  Use the Animator Toolset pickers for body bones, fingers, morphs, and display
  frames to adjust poses and facial expressions.
---
`MMD > Animator Toolset` opens a dedicated window for selecting bones, fingers, and morphs from visual pickers to adjust poses and expressions. Because it is a dockable window independent of the MMD Editor, you can keep it docked beside the viewport while animating.

On models with an active control rig, picker selections and pose actions automatically target the control rig controllers.

![Overview of the Animator Toolset window on the Body tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset.png)

## Switch target model and visibility [#対象モデルと表示を切り替える]

The top area of the window lets you choose the target model and toggle viewport visibility.

- **Model selector**: Choose the target MMD model from the drop-down menu at the top. Click the refresh button on the right after adding or removing models.
- **`Visibility`**: Four icon buttons appear from left to right: `Mesh`, `Joints`, `Colliders`, and `Control Rig`. Each click cycles through three states: **visible → reference (unselectable) → hidden**. `Control Rig` is enabled only when the selected model has a control rig.

## Select body bones on the Body tab [#bodyタブで体のボーンを選ぶ]

On the `Body` tab, click parts on the body picker to select the corresponding bones or controllers.

- **Click to select**: Left-click a region to select its bone or controller. Click the background to clear the selection.
- **Multi-select and marquee select**: Hold `Shift` while clicking or dragging to add to the selection, or hold `Ctrl` to remove from the selection. Drag from the background to select all regions inside the marquee rectangle.
- **Select all and clear**: Click `ALL` inside the picker to select every bone in the model, or `Clear` to clear the selection.
- **Jump to the finger picker**: Click the left or right hand region on the picker to switch to the `Finger` tab.
- **IK on/off**: Click the left or right `IK` buttons near the feet to toggle leg IK and key the state at the current frame. When a control rig is active, `IK` buttons also appear beside the left and right arms to switch arm IK/FK (see [Control Rig](/maya_mmd_tools/en/guides/control-rig#腕をikfkで切り替える) for details).

## Select fingers on the Finger tab [#fingerタブで指を選ぶ]

On the `Finger` tab, click or drag across finger joints on either hand to select them. Just like on the `Body` tab, `Shift` adds to the selection, `Ctrl` removes from the selection, and dragging from the background performs a marquee selection.

![The Finger tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-finger.png)

Click `‹ Back to Body` at the top left to return to the `Body` tab.

## Adjust expressions on the Morph tab [#morphタブで表情を調整する]

On the `Morph` tab, choose facial and shape morphs from the list and adjust them with sliders.

![The Morph tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-morph.png)

- **Switch view mode**: Use the drop-down at the top to switch between `Normal` (grouped by Brow, Eye, Mouth, and Other) and `Display frames` (organized by PMX display frames).
- **Search morphs**: Click the search icon at the top right to open the search field and filter morphs by name. While a filter is active, the icon stays highlighted even if the field is collapsed.
- **Multi-select and synchronized editing**: Click a row to select it, `Ctrl`-click to add or remove individual rows, or `Shift`-click to select a range. Moving a slider while multiple rows are selected applies the same value to all selected morphs at once.
- **Set keyframes**: With one or more morph rows selected, press Maya's Set Key hotkey (`S` by default) to key them on the active animation layer.

## Select from display frames on the Display tab [#displayタブで表示枠から選ぶ]

On the `Display` tab, the PMX display-frame hierarchy is shown as a tree. Click an entry to select its bone or controller.

![The Display tab of the Animator Toolset](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animator-toolset-display.png)

The `Display` tab is a read-only picker. To add, remove, or reorder display frames and their elements, use the `Display Pane` tab in [Editing Models](/maya_mmd_tools/en/guides/editing#表示枠を編集する).

## Reset, mirror, and bake poses [#ポーズのリセットミラーとベイク]

The bottom bar provides pose actions and entry points for control rig operations.

- **`Reset Pose`**: The circular arrow icon at the bottom left (shown on the `Body` and `Finger` tabs). Resets the selected bones or controllers to their initial pose, or resets the entire model when nothing is selected.
- **`Mirror`**: The flip icon at the bottom left (shown on the `Body` and `Finger` tabs). Mirrors the pose of the selected bones or controllers onto the opposite side. If the opposite side is keyed, a key is set at the current frame. For keys on an animation layer, the key goes to the selected layer, or to the layer that already holds the keys if none is selected.
- **`Manage rig`**: Opens the Control Rig Manager window.
- **`Bake…`**: Opens the unified bake dialog to transfer motion between MMD and Control Rig, range-bake arm and leg `FK → IK` / `IK → FK`, or bake physics to controllers. See [Control Rig](/maya_mmd_tools/en/guides/control-rig) for details.

The status line at the very bottom shows the latest result or error message. Hover over the text to see the full message in a tooltip.

## Limitations [#制限事項]

- Picker regions map to standard and semi-standard MMD bone layouts. Some regions cannot be selected on models that do not include the corresponding bones.
- The `Display` tab is read-only. Edit display frames on the `Display Pane` tab in the MMD Editor.
- Arm IK/FK switching and the `Bake…` operations require a model with a Control Rig set up.

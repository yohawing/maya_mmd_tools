---
title: Export
description: >-
  How to export PMX models, VMD motions, VPD poses, and camera and light VMDs
  from a Maya scene.
---
Export PMX models, VMD motions, VPD poses, and camera and light VMDs from a Maya scene. All exporting is done from the `Export` tab in `MMD > MMD Editor`.

> **Note**: Export is an experimental feature. Check exported files in MMD or PMX Editor before using them.

Exports reflect the state of the Maya scene at the time of export. Keys from the originally imported VMD are not kept as they were.

## Export a PMX model [#pmxモデルを書き出す]

![Save location field and export button on the Model page of the Export tab. Callout 1 is Browse... and callout 2 is Export Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-model.png)

1. Open `MMD > MMD Editor` and choose the model to export from `Current Model` at the top.
2. Open the `Export` tab and go to the `Model` page.
3. Click `Browse...` (1) next to `File Path` and choose where to save the file.
4. Click `Export Model` (2).

## Export a VMD motion [#vmdモーションを書き出す]

![The Animation page of the Export tab. 1 is Format, 2 is Use frame range, 3 is Browse..., and 4 is Export Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-animation.png)

1. Choose the model to export from `Current Model`.
2. On the `Animation` page of the `Export` tab, set `Format` (1) to `VMD`.
3. To export only part of the animation, select `Use frame range` (2) and set `Start` and `End`.
4. Click `Browse...` (3) next to `File Path` to choose where to save the file, then click `Export Animation` (4).

VMD export bakes the current timeline. If you set a frame range, only that range is exported.

## Export a VPD pose [#vpdポーズを書き出す]

1. Choose the model to export from `Current Model`, then move the timeline to the frame you want to export.
2. On the `Animation` page, set `Format` to `VPD`.
3. Choose where to save the file in `File Path`, then click `Export Pose`.

The model's pose as evaluated at the current frame is exported.

## Export cameras and lights [#カメラとライトを書き出す]

You can export a camera VMD even when no model is selected. If the scene has an MMD camera, that camera is exported. Otherwise, the single camera selected in Maya is exported.

![The Camera page of the Export tab. 1 is Export Strategy, 2 is Light, 3 is Browse..., and 4 is Export Camera](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-camera.png)

1. Open the `Camera` page of the `Export` tab.
2. Choose an `Export Strategy` (1).

    | Strategy | Description |
    | --- | --- |
    | `Bake Timeline` | Bakes the timeline and exports it. You can set a range with `Use frame range`. |
    | `Preserve Keys` | Exports the camera while keeping its keys. You cannot set a frame range. |

3. To also export the light motion, select `Light` (2).
4. Click `Browse...` (3) next to `File Path` to choose where to save the file, then click `Export Camera` (4).

## Check pre-export validation [#書き出し前の検証を確認する]

Data is validated before export, and the status and validation results appear on the right side of the `Export` tab. The status starts as `Editing`. Click the `Copy` button below the validation results to copy them.

![Status display and validation results on the Export tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/export-validation.png)

- If there are errors, nothing is exported and the status changes to `Blocked`. Review the validation results, fix the cause, and try again.
- If there are only warnings, a confirmation dialog appears. Review the warnings, then click `Export Anyway` to export or `Cancel` to stop.

## Limitations [#制限事項]

- PMD export is not supported. Models are exported as PMX 2.0.
- SDEF and QDEF weights are exported as BDEF4.
- Exporting VMD self-shadow motion is not supported.
- VMD stores bone and morph names in CP932 (a Shift_JIS-based character encoding). Motion for names that contain characters not in CP932, such as Simplified Chinese characters, is not exported, and those names are listed in a warning. To export the motion, change the names to ones that CP932 can represent.
- When you reimport an exported VMD, or save and reopen the scene, the angles of bones driven by IK, such as legs and hair, may differ by a few degrees on some frames. This is because, in some poses, tiny differences in input change the result of the IK calculation. No keys are lost. The motion of bones that do not use IK matches within the precision of VMD curves (0.001 for position, 0.1 degrees for angle).
- Data that contains PMX 2.1 flip morphs, impulse morphs, or soft bodies cannot be exported.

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

![Save location field and export button on the Model page of the Export tab. Callout 1 is Browse... and callout 2 is Export Model](/maya_mmd_tools/blume-assets/content/_/1782adc742794e9b.png)

1. Open `MMD > MMD Editor` and choose the model to export from `Current Model` at the top.
2. Open the `Export` tab and go to the `Model` page.
3. Click `Browse...` (1) next to `File Path` and choose where to save the file.
4. Click `Export Model` (2).

## Export a VMD motion [#vmdモーションを書き出す]

1. Choose the model to export from `Current Model`.
2. On the `Animation` page of the `Export` tab, set `Format` to `VMD`.
3. To export only part of the animation, select `Use frame range` and set `Start` and `End`.
4. Choose where to save the file in `File Path`, then click `Export Animation`.

VMD export bakes the current timeline. If you set a frame range, only that range is exported.

## Export a VPD pose [#vpdポーズを書き出す]

1. Choose the model to export from `Current Model`, then move the timeline to the frame you want to export.
2. On the `Animation` page, set `Format` to `VPD`.
3. Choose where to save the file in `File Path`, then click `Export Pose`.

The model's pose as evaluated at the current frame is exported.

## Export cameras and lights [#カメラとライトを書き出す]

You can export a camera VMD even when no model is selected. If the scene has an MMD camera, that camera is exported. Otherwise, the single camera selected in Maya is exported.

1. Open the `Camera` page of the `Export` tab.
2. Choose an `Export Strategy`.

    | Strategy | Description |
    | --- | --- |
    | `Bake Timeline` | Bakes the timeline and exports it. You can set a range with `Use frame range`. |
    | `Preserve Keys` | Exports the camera while keeping its keys. You cannot set a frame range. |

3. To also export the light motion, select `Light`.
4. Choose where to save the file in `File Path`, then click `Export Camera`.

## Check pre-export validation [#書き出し前の検証を確認する]

Data is validated before export, and the status and validation results appear on the right side of the `Export` tab. The status starts as `Editing`. Click the `Copy` button below the validation results to copy them.

![Status display and validation results on the Export tab](/maya_mmd_tools/blume-assets/content/_/5b0825cd650511af.png)

- If there are errors, nothing is exported and the status changes to `Blocked`. Review the validation results, fix the cause, and try again.
- If there are only warnings, a confirmation dialog appears. Review the warnings, then click `Export Anyway` to export or `Cancel` to stop.

## Limitations [#制限事項]

- PMD export is not supported. Models are exported as PMX 2.0.
- SDEF and QDEF weights are exported as BDEF4.
- Exporting VMD self-shadow motion is not supported.
- Data that contains PMX 2.1 flip morphs, impulse morphs, or soft bodies cannot be exported.

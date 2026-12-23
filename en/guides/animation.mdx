---
title: Animation
description: >-
  How to load VMD motions, VPD poses, cameras, and lights, and how to adjust
  poses with the Animator Toolset.
---
Load VMD motions and VPD poses and apply them to models, cameras, and lights. This page also covers how to adjust poses with the Animator Toolset. For the minimum steps, see [Load Your First Animation](/maya_mmd_tools/en/getting-started/first-animation).

## Where standard VMD data is loaded [#通常のvmd読み込み先]

Where VMD data is loaded depends on the type of data in the file.

| VMD contents | Loaded into |
| --- | --- |
| Bones, morphs, IK on/off | The model selected in `Current Model` at the top of the MMD Editor |
| Camera | `mmd_camera` in the scene (created if it does not exist) |
| Light | The `mmd_light` controller |

You can load camera-only or light-only VMDs without selecting a model. Before loading a VMD that contains bones or morphs, select the target model in `Current Model`.

## Load a VMD [#vmdを読み込む]

![The right side of the Animation page on the Import tab. 1 is Browse..., 2 is Import Animation, and 3 is File History](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-vmd-import.png)

1. Open `MMD > MMD Editor` and select the target model in `Current Model` at the top.
2. Open the `Import` tab and display the `Animation` page.
3. Click `Browse...` (1) next to `VMD File` and choose a VMD file.
4. Check the settings on the left, then click `Import Animation` (2).

You can also load a VMD file by dragging and dropping it onto the Maya window. The target is chosen in this order: a PMX or PMD model dropped at the same time, the MMD model selected in Maya, or the only MMD model in the scene. If there are multiple models and none is selected, a warning appears and the file is not loaded; however, if any model in the scene is driven by Time Editor clips, a confirmation dialog lets you choose the target.

Your import history appears in `File History` (3). Double-click an entry to put its path in the input field.

## Choose import settings [#読み込み設定を選ぶ]

The settings on the left side of the `Animation` page are as follows.

![Settings on the left side of the Animation page on the Import tab. The numbers match the table below](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-import-settings.png)

| No. | Setting | Description |
| --- | --- | --- |
| 1 | `Frame Rate` | The frame rate used when loading the VMD. Choose 24, 30, or 60. MMD uses 30 fps by default. |
| 2 | `Bake Motion` | Bakes every frame into keyframes. No IK or append rigs are created. |
| 3 | `Bake Physics` | Also bakes the physics simulation results as keys. Available when `Bake Motion` is enabled. For details, see [Physics](/maya_mmd_tools/en/guides/physics). |
| 4 | `Reduce Bake Keys` | Thins out baked keys within a tolerance. Available when `Bake Motion` is enabled. |
| — | `Reduce Quality` | The strength of `Reduce Bake Keys`. 1.0 is the highest accuracy and 0.0 is the maximum reduction. Shown when both `Bake Motion` and `Reduce Bake Keys` are enabled. |
| 5 | `Clear Existing Motion` | Before loading, deletes the target model's existing VMD keys and the `VMD_Motion` layer. |

When you enable `Bake Motion`, `Bake Physics` and `Reduce Bake Keys` become available. When you also enable `Reduce Bake Keys`, the `Reduce Quality` slider appears.

![Enabling Bake Motion makes Bake Physics and Reduce Bake Keys available, and enabling Reduce Bake Keys shows Reduce Quality](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-bake-options.gif)

When `Bake Motion` is disabled, IK and append are recreated as Maya rigs, and keys are set on their inputs. For complex motions, enabling `Bake Motion` gives results closer to the original MMD motion.

When you reload a different VMD onto the same model, enable `Clear Existing Motion` so it does not mix with the previous motion.

## Load a VMD as a Time Editor clip [#vmdをtime-editorのクリップとして読み込む]

This feature is available in v0.9.0 and later. You can manage VMD motions as Time Editor clips, chain multiple motions together, or layer facial expressions over body motion.

To animate a model, [load the model](/maya_mmd_tools/en/guides/import-model) first.

1. Choose `MMD > Tools > Time Editor > Import VMD as Clip...` and select a VMD file.
2. For a model motion, select the target model in `Target` and click `Import`. Camera-only VMDs are loaded into the MMD camera automatically.
3. To add facial expressions, load a morph-only VMD using the same steps. It plays in parallel with the body clip.

![Time Editor Clip dialog for choosing the target model and clicking Import](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-clip.png)

If you load VMDs that animate the same bones one after another, each new clip is appended to the end of the previous one. Light motion is not included in clips.

### Convert existing keys to a clip [#既存のキーをクリップへ変換する]

1. Choose `MMD > Tools > Time Editor > Convert Animation to Clip`.
2. In `Target`, select the target model or `MMD Camera`.
3. Click `Convert`.

After conversion, the target keys move into the clip. When the clip appears in the Time Editor, play the timeline to check the motion.

### Add a VMD to a clip-driven model [#クリップで動いているモデルへvmdを追加する]

If a model or the MMD camera in the scene is driven by Time Editor clips, importing a VMD from `Import Animation` in the MMD Editor or by dragging and dropping opens a confirmation dialog (`Time Editor is active`).

![Confirmation dialog shown when importing a VMD onto a Time Editor-driven model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-time-editor-prompt.png)

- Choose a clip-driven model or `MMD Camera` in `Target` and click `Add as Clip` to add the VMD as a new clip.
- If the scene has multiple models, you can also switch `Target` to a standard model and click `Import Normally`.
- When there is only one target, check `Automatically add clips when there is only one target` to skip the dialog and add clips directly next time.

### When you cannot add a clip [#クリップを追加できないとき]

Motion on animation layers cannot be converted directly to a clip. Keep the original scene, load the model into a separate scene, and add the VMD with `Import VMD as Clip...`.

Scripted calls to the normal VMD importer cannot write directly to a model or MMD camera driven by clips. Use `Import VMD as Clip...` from the menu or import interactively through the UI.

## IK on/off [#ikのオンオフ]

IK on/off switches in the VMD are also loaded. When `Bake Motion` is enabled, the final pose reflecting those switches is keyed. When it is disabled, keys are set on `mmdCcdIk.enabled`.

## Cameras and lights [#カメラとライト]

Loading a camera VMD sets keys on `mmd_camera`. To view the camera motion in the viewport, switch the viewing camera to `mmd_camera`. To animate a camera by hand, click `Create MMD Camera` on the `Animation` page. If the scene has no MMD camera, one is created; if one already exists, its controller is selected.

![The Create MMD Camera button on the Animation page](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/animation-create-camera.png)

A light VMD animates the `mmd_light` controller. MMD Render self-shadow settings are also stored on `mmd_light`. For details, see [Rendering](/maya_mmd_tools/en/guides/rendering).

## Apply a VPD pose [#vpdポーズを適用する]

Apply a VPD file by dragging and dropping it onto the Maya window.

1. In Maya, select the MMD model to apply the pose to (if there is only one model in the scene, it is applied even if nothing is selected).
2. Move the timeline to the frame where you want to set a key.
3. Drag and drop the VPD file onto the Maya window.

The pose is applied and a key is set on the current frame. If the scene has multiple MMD models and none is selected, a warning appears and the pose is not applied.

## Adjust poses by hand [#ポーズを手で調整する]

Open `MMD > Animator Toolset` to select bones and morphs from the `Body`, `Finger`, `Morph`, and `Display` tabs and adjust poses and expressions. For visibility toggles, multi-selection, synchronized morph editing and keying, and pose reset/mirror tools, see [Animator Toolset](/maya_mmd_tools/en/guides/animator-toolset).

## Limitations [#制限事項]

- Basic MMD rigs are supported, but models with complex gimmicks are not.
- UV morph animation has not been tested.
- In the standard viewport display, material morphs show approximated color and opacity.
- You cannot load a VMD onto a model with HumanIK target preview or a HumanIK control rig enabled. First run `Restore MMD Rig` in [HumanIK](/maya_mmd_tools/en/guides/humanik).
- When importing from the UI, if both `Create MMD Control Rig` and `Bake Motion` are enabled, `Bake Motion` takes priority and the motion is not loaded onto the control rig.

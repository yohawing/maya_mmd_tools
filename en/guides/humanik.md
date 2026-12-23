---
title: HumanIK
description: How to retarget motion to MMD models using Maya's HumanIK.
---
Use Maya's HumanIK to retarget motion from one MMD model to another MMD model with a different body shape. All steps take place in the `HumanIK (Experimental)` window, opened from `MMD > HumanIK (Experimental)`.

> **Note**: HumanIK retargeting is an experimental feature. It is mainly intended for retargeting between imported MMD models. Save your scene before you begin.

In the steps below, the model that has the motion is called the "source," and the model that receives the motion is called the "target."

## Set up the models [#モデルをセットアップする]

Set up both the source and target models for HumanIK.

![The Set Up Selected Model button in the HumanIK (Experimental) window](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-setup.png)

1. Import the source model and its VMD motion, then import the target model.
2. Choose `MMD > HumanIK (Experimental)`.
3. Select the source model in Maya and click `Set Up Selected Model`.
4. Set up the target model the same way.

Models that are set up appear in the `Character` and `SOURCE` lists.

## Preview the motion [#モーションをプレビューする]

![The SOURCE field in the HumanIK (Experimental) window](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-preview.png)

1. In `Character`, select the target model.
2. In `SOURCE`, select the source model.

The source and target are now connected. When you play the timeline, the target moves with the source's motion. To disconnect them, select `(none)` in `SOURCE`.

You can also choose a HumanIK character that already has a character definition in the scene as the `SOURCE`.

## Bake the motion [#モーションをベイクする]

Bake the motion you checked in the preview into keys on the target.

![Bake settings in the HumanIK (Experimental) window. 1 is Start, 2 is Bake to Control Rig, 3 is Bake to MMD Rig, and 4 is Execute Bake](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-bake.png)

1. In the `Bake` section, enter the frame range to bake in `Start` (1 in the image) and `End`. If the section is collapsed, click `Bake` to expand it.
2. Choose where to bake.

    | No. | Bake target | Description |
    | --- | --- | --- |
    | 2 | `Bake to Control Rig` | Sets keys on the HumanIK control rig. Create the rig first with `Create Control Rig`. You can keep editing after baking until you click `Restore MMD Rig`. |
    | 3 | `Bake to MMD Rig` | Sets keys on the target's MMD bones (default). Leg IK is included in the bake, and the preview ends when baking finishes. |

3. Click `Execute Bake` (4 in the image).

You can export motion baked to the MMD rig as VMD by following the steps in [Export](/maya_mmd_tools/en/guides/export).

## Restore the MMD rig [#mmdリグを復元する]

![The Restore MMD Rig button in the HumanIK (Experimental) window](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/humanik-restore.png)

When you finish working with HumanIK, click `Restore MMD Rig`. This ends the HumanIK control rig and the target preview, and reconnects the MMD leg IK, append transforms, and constraints that were temporarily disconnected. The HumanIK character definitions are kept.

> **Note**: Do not delete nodes used by HumanIK directly, for example from the Outliner. Always use `Restore MMD Rig` to clear the HumanIK state.

## Limitations [#制限事項]

- Only imported MMD models can be set up as the target (`Character`).
- The T-pose adjustment during setup may leave small offsets, such as in arm angles, on some models. If a warning appears, processing still continues.
- You cannot import VMD onto a model that has an active target preview or HumanIK control rig. To import, run `Restore MMD Rig` first.
- HumanIK and the MMD control rig cannot edit the same model at the same time.

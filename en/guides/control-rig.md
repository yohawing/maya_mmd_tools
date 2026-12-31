---
title: Control Rig
description: >-
  How to create a control rig for a model with the semi-standard bone structure
  and hand-animate motion with Maya controllers.
---
If you have already imported a VMD, create the rig first, then [transfer the motion](/maya_mmd_tools/en/guides/control-rig#リグ間でモーションを移す).

> **Note**: The control rig is an experimental feature. Restoring and baking have known issues. Save your scene before you start.

## Create a control rig [#コントロールリグを作成する]

You can create a control rig when you import a model, or after import from `MMD > Manage Control Rig`.

To create the rig during import, go to the `Import` tab, open the `Model` page, select `Create MMD Control Rig`, and then import the PMX. The rig connects to the model automatically. Any VMD you import after that goes directly onto the control rig.

![The Create MMD Control Rig checkbox on the Model page of the Import tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-import-option.png)

To create the rig after import, follow these steps.

![The Setup button in the MMD Control Rig management window](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-setup.png)

1. Choose `MMD > Manage Control Rig`. If you are in the [Animator Toolset](/maya_mmd_tools/en/guides/animator-toolset), click `Manage rig` in the lower-right corner.
2. Select the target character from the drop-down menu at the top. If it isn't listed, click `Refresh`.
3. Click `Setup`.

## Transfer motion between rigs [#リグ間でモーションを移す]

To edit motion on the MMD bones with the controllers, or to send your edits back to the bones, convert the keys from one rig to the other. This is called baking.

### v0.9.0 and later [#v090以降]

1. Click `Bake…` in the lower-right corner of the Animator Toolset.
2. To edit with the controllers, choose "MMD → Control Rig". To send your edits back to the bones, choose "Control Rig → MMD".
3. Check the target model and the start and end frames, then click "Bake".

![Unified bake dialog with MMD → Control Rig selected](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-dialog.png)

The rig switches for the whole model. To transfer the entire motion, set the range from the first frame to the last frame of the motion.

### v0.8.5

In the rig management window, select the target character and click the button for the direction you want to convert.

**To edit with the controllers**, click `Bake to Control Rig`.

![The button in the rig management window that transfers motion to the controllers](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-control.png)

**To send your edits back to the bones**, click `Bake to MMD Rig`. You can then save that motion as a VMD by following the [export](/maya_mmd_tools/en/guides/export) steps.

![The button in the rig management window that transfers motion back to the bones](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-bake-mmd.png)

## Arm IK/FK switching and range baking [#腕のikfk切替と範囲ベイク]

These features are available in v0.9.0 and later. FK means posing the arm by rotating the shoulder and elbow one joint at a time. IK means moving the wrist and letting it decide how the arm bends.

### Switch an arm between IK and FK [#腕をikfkで切り替える]

![Animator Toolset with a control rig active, showing the arm IK buttons beside the arms and Manage rig and Bake… at the bottom right](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-arm-ik-picker.png)

1. In the body picker of the `Animator Toolset`, click the "IK" button for the left or right arm.
2. The wrist controller is selected while keeping the current pose, and the shoulder P controller on the active arm IK side is temporarily hidden. Move and rotate the wrist. To change the elbow direction, click the upper arm in the picker and rotate it.
3. Click "IK" again to return to FK. The shoulder P controller is restored, and the current pose is recorded as an FK key on that frame. You can't key the IK/FK switch for arms.

If the arm is fully straight and won't bend, rotate the upper arm slightly before you move the wrist. The upper-arm and thigh controllers also follow the IK pose.

### Bake a range for arms and legs [#腕や脚を範囲ベイクする]

![Unified bake dialog with FK → IK selected for choosing limbs and start and end frames](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-limb-bake.png)

1. Open "Bake…", then choose the model and either "FK → IK" or "IK → FK".
2. Select the arms or legs to convert. You can select more than one at a time. For legs, the foot IK and toe IK are switched on or off together.
3. Check "Start" and "End". If you selected a range on the Time Slider, that range is used. Otherwise, the playback range is used. You can type values directly.
4. Click "Bake" to set a key on every frame in the range. Play back the frames before and after the range in the viewport and check for sudden pose changes. Right after baking, a single Undo reverts the bake.

> **Note**: For arms, and for legs that have no switch keys, the IK/FK switch also applies outside the specified range. To keep the whole motion intact, specify the entire range.

"FK → IK" keeps the original FK keys. It stops if the range already contains IK keys. "IK → FK" updates the FK keys in the range.

To see the full error text, hover over the message at the bottom of the window.

When the model is driven by a [Time Editor clip](/maya_mmd_tools/en/guides/animation), operations that would lose the clip's motion can't run. If you need to switch rigs or bake, do so in the scene before you convert the motion to a clip.

## Restore the MMD rig or delete the rig [#mmdリグを復元するリグを削除する]

If you want to keep your edits on the bones, bake them first by following [Transfer motion between rigs](/maya_mmd_tools/en/guides/control-rig#リグ間でモーションを移す).

![From left, the Setup, Restore, and Delete buttons in the rig management window. 1 is Restore and 2 is Delete](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-restore-delete.png)

To return to the original connections while keeping the control rig, click `Restore MMD rig` (1 in the image).

If you no longer need the control rig, click `Delete rig` (2 in the image). This restores the original connections and then deletes the control rig.

Restoring or deleting the rig discards edits made without animation layers. Edits on animation layers are preserved.

After you create physics controls, reloading the same VMD replaces the last imported motion and keeps any layers you added yourself.

## Hand-animate physics bones [#物理で動くボーンを手付けする]

You can also create controllers for bones driven by physics, such as hair and skirts. This works on models that have a control rig set up.

> **Note**: Turning physics on or off also affects other models that share the same physics world. After baking, physics simulation stops for that world.

### Use physics controllers (v0.9.0 and later) [#物理コントローラーを使うv090以降]

![Physics controller controls. 1 is Create, 2 toggles physics, and 3 is Delete](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-physics.png)

1. In the `Physics Controls` section of rig management, click `Create` (1 in the image).
2. Clear `Enable Physics` (2 in the image).
3. Move the controllers in the viewport and set keys.

To keep the physics simulation as keys, select 2 in the image. In the Animator Toolset, open "Bake…", choose "Physics → Controller", check the model and range, and click "Bake".

To delete the physics controllers, click `Delete` (3 in the image). The keys you set are transferred to the bones.

### Use physics controllers (v0.8.5) [#物理コントローラーを使うv085]

![Physics controller controls in the old UI. 1 is Create, 2 toggles physics, and 3 is Bake](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/control-rig-secondary.png)

Under `Create Controllers from Physics` in rig management, create controllers with 1 in the image. To animate by hand, clear 2 in the image. To turn the physics simulation in the current playback range into keys, select 2 in the image and click `Bake` (3 in the image).

## Limitations [#制限事項]

- The control rig is built for the semi-standard bone structure.
- Leg rotations, and bones whose connections conflict with bone morphs, can be moved only on the control rig.
- VMD export cannot always reproduce the motion between frames with VMD curves. When it cannot, a warning names the bone or morph with the largest difference. Values on whole frames are exact.
- When you import from the UI with both `Create MMD Control Rig` and `Bake Motion` enabled, `Bake Motion` takes priority.
- HumanIK and the MMD control rig can't edit the same model at the same time.

---
title: Import Your First Animation
description: Apply a VMD motion to an imported model and play it back on the timeline.
---
Apply a VMD motion to an imported model and play it back on the Maya timeline. Complete [Import Your First Model](/maya_mmd_tools/en/getting-started/first-model) before you start.

## Import a VMD motion [#vmdモーションを読み込む]

![The VMD file field and import button on the Animation page of the Import tab. 1 is Browse... and 2 is Import Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-import.png)

1. In `Current Model` at the top of the MMD Editor, select the model you want to apply the motion to.
2. Open the `Import` tab and go to the `Animation` page.
3. Under `Animation Import (VMD)`, click `Browse...` (1) next to `VMD File` and select a VMD file.
4. Click `Import Animation` (2).
5. Play the animation on the Maya timeline.

When you import, the scene frame rate changes to the `Frame Rate` value (30 by default), and the timeline range is set to match the length of the motion. MMD motions use 30 fps by default.

You must select a model in `Current Model` to import a VMD that contains bone or morph keys.

## Common settings and other ways to import [#よく使う設定とその他の読み込み方]

Use the left side of the `Animation` page to set import options.

![Import options on the left side of the Animation page. 1 is Bake Motion, 2 is Bake Physics, and 3 is Clear Existing Motion](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-animation-options.png)

- For complex motions, enable `Bake Motion` (1) to get results closer to the original MMD playback. To bake physics as well, also enable `Bake Physics` (2).
- When you import a different VMD onto the same model, enable `Clear Existing Motion` (3) so the new motion doesn't mix with the previous one.

You can also import VMD and VPD files by dragging and dropping them onto the Maya window. You can import a VMD that contains only camera or light keys without selecting a model. For details on settings, drag-and-drop rules, VPD poses, and camera and light handling, see [Animation](/maya_mmd_tools/en/guides/animation).

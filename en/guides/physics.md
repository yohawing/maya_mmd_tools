---
title: Physics
description: >-
  Simulate PMX rigid bodies and joints with Bullet, play them back in real time,
  inspect colliders, edit values, and bake the results.
---
Bullet simulates the rigid bodies and joints of a PMX model to move hair and clothing. You can use physics in two ways: real-time playback, which follows the timeline, and baking, which saves the results as keys.

> **Note**: Physics simulation has known performance and quality issues, and its accuracy is still limited. Depending on the model and motion, the motion may not match MMD.

## Import rigid bodies and joints [#剛体とジョイントを読み込む]

When you import a PMX with `Import Physics` enabled on the `Import` tab, rigid bodies and joints are created. This setting is enabled by default. If a model doesn't need physics, clear the checkbox before you import it.

![The Import Physics checkbox on the Model page of the Import tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-import-option.png)

Physics simulation is off right after import.

## Play back in real time [#リアルタイムで再生する]

![The Enable Physics checkbox on the Physics tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-enable.png)

1. Open `MMD > MMD Editor` and select the target model in `Current Model`.
2. Open the `Physics` tab.
3. Select `Enable Physics`.
4. Play the timeline.

Clear the checkbox to stop the physics simulation. `Enable Physics` is available only when the selected model has physics data.

> **Note**: Turning physics on or off also affects other models that share the same physics world.

The simulation advances from the previous state, so it resets when you scrub the timeline backward or jump to a distant frame. To check the results, play through from the start frame.

## Inspect colliders [#コライダーを確認する]

Select `Show Colliders` on the `Physics` tab to display rigid body shapes in the viewport. If hair or clothing clips into the body, check the size and position of the colliders.

![The Show Colliders checkbox on the Physics tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-show-colliders.png)

## Edit rigid body and joint values [#剛体とジョイントの値を編集する]

On the `Physics` tab, you can edit rigid body and joint values using fields modeled after PMX Editor.

![The rigid body list and rigid body values on the Physics tab. 1 is Shape, 2 is Physics Mode, 3 is Related Bone, 4 is Collision Group, 5 is Non-collision Groups, and 6 is Mass](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-rigid-body-values.png)

1. Select an item on the `Rigid Bodies` or `Joints` tab on the left. You can filter by name with `Search rigid bodies...` or `Search joints...` below the list.
2. Change values in the form on the right.
3. Click `Apply` at the bottom of the right pane to apply the changes to the scene. To discard your changes, click `Reset`.

For rigid bodies, you can edit `Shape` (1 in the figure), `Physics Mode` (2 in the figure: `Bone`, `Physics`, or `Physics + Bone`), `Related Bone` (3 in the figure), `Collision Group` (4 in the figure), `Non-collision Groups` (5 in the figure), `Mass` (6 in the figure), `Linear Damping`, `Angular Damping`, `Restitution`, `Friction`, and more. For joints, you can edit `Joint Type`, the connected `Rigid Body A` and `Rigid Body B`, the translation and rotation limits, and the spring values.

![The joint list and joint values on the Physics tab. 1 is Joint Type, 2 is Rigid Body A, and 3 is Rigid Body B](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-joint-values.png)

You can revert applied changes with Maya's undo.

## Bake physics [#物理をベイクする]

To save the physics results as keys, bake them when you import a VMD.

![The bake settings and import button on the Animation page. 1 is Bake Motion, 2 is Bake Physics, and 3 is Import Animation](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/physics-bake.png)

1. Open the `Animation` page on the `Import` tab.
2. Select `Bake Motion` (1 in the figure) and `Bake Physics` (2 in the figure).
3. Select a VMD and click `Import Animation` (3 in the figure).

Baked keys play back as regular animation, so physics doesn't need to be recalculated on every playback.

If you use the control rig, you can convert hair and skirt motion into controller keys by following [Hand-key physics-driven bones](/maya_mmd_tools/en/guides/control-rig#物理で動くボーンを手付けする).

## Limitations [#制限事項]

- Real-time playback supports only the Spring 6DOF joint type.
- Creating, duplicating, and deleting rigid bodies and joints is not supported.
- Caching physics results is not supported.
- PMX 2.1 soft bodies are not supported.
- Collisions between clothing and the body are not guaranteed to be free of clipping for every model and motion.

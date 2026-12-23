---
title: Feature Support
description: >-
  Support status for each model and animation feature, plus the layout of the
  MMD menu.
---
This page summarizes support status by feature for PMX/PMD models and VMD/VPD animations. This tool is in alpha, so the scope of support may change. For system requirements and known limitations, see [Compatibility](/maya_mmd_tools/en/reference/compatibility).

Legend: ✅ Supported · ℹ️ Partially supported / limited · 🧪 Experimental

## Models (PMX/PMD) [#モデルpmxpmd]

| Feature | Status | Notes |
| --- | --- | --- |
| [Mesh](/maya_mmd_tools/en/guides/import-model#sdefqdefの扱い) | ℹ️ | SDEF and QDEF are imported as approximations. Deformation is equivalent to BDEF4. Additional UVs are kept as metadata. |
| [Materials and textures](/maya_mmd_tools/en/guides/rendering) | ℹ️ | DirectX 11 only. Switch to it from `Renderer > MMD Render` in the viewport. |
| Name resolution for Maya | ✅ | Converts names into names that are valid in Maya. If images don't display, [repair the texture paths](/maya_mmd_tools/en/guides/import-model#非asciiのテクスチャパスを修復する). |
| Bones, skeleton, and rig (IK, append/grant, local axes) | ℹ️ | Supports basic PMX 2.0 IK, append (grant), axes, deform-after-physics, and more. Complex rigs have known issues. |
| [Display frames](/maya_mmd_tools/en/guides/editing#表示枠を編集する) | ✅ | You can edit display frame names, special frames, and bone/morph entries. |
| Morphs (vertex, bone, material, group, UV) | ℹ️ | Vertex, bone, material, and group morphs are supported. PMX 2.0 UV and additional UV morphs (types 3–7) keep their metadata but are not applied to Maya UV sets. |
| [Physics (rigid bodies and joints)](/maya_mmd_tools/en/guides/physics#剛体とジョイントの値を編集する) | ℹ️ | There are known performance and quality issues. Creating, duplicating, and deleting are not supported yet. |
| Export | 🧪 | PMX 2.0 export is experimental and has not been tested across a wide range of models. PMD is import-only. |

## Animation (VMD/VPD) [#アニメーションvmdvpd]

| Feature | Status | Notes |
| --- | --- | --- |
| [Bone animation](/maya_mmd_tools/en/guides/animation) | ℹ️ | Basic MMD rigs are supported, but complex gimmicks are not. Baking uses [mmd-anim](https://github.com/yohawing/mmd-anim). Also supports loading as Time Editor clips and layering facial expression clips. |
| VPD | ✅ | Import by drag and drop. |
| Morph animation | ℹ️ | UV morphs are untested. Material morphs are reflected in the standard material preview (color and opacity are approximated) and in MMD Render. |
| Camera animation | ✅ | Creates `mmd_camera` and sets keys on it. Lights drive the `mmd_light` controller. |
| IK on/off frames | ℹ️ | Supported for import and baking. Runtime baking applies them to the final pose; rig mode sets keys on `mmdCcdIk.enabled`. |
| Physics | ℹ️ | Supports real-time simulation and baking with Bullet. Physics is off right after import; turn it on in the `Physics` tab. Accuracy is still limited. |
| [HumanIK and retargeting](/maya_mmd_tools/en/guides/humanik) | 🧪 | Transfer motion between MMD models. |
| [Control rig](/maya_mmd_tools/en/guides/control-rig) | 🧪 | Optionally generates a control rig based on the semi-standard bone structure. Restoring and baking have known issues. |
| Export | 🧪 | Supports VMD (character, camera, and light) and VPD. Characters can only be exported baked; cameras support `Bake Timeline` and `Preserve Keys`. Self shadow is not supported. |

## MMD menu [#mmdメニュー]

When the plugin is enabled, an `MMD` menu is added to Maya's menu bar.

| Item | Description |
| --- | --- |
| `MMD Editor` | Opens the main window for importing, exporting, and editing materials, bones, morphs, display frames, and physics. |
| `Repair Texture Paths` | Repairs texture paths that can't be displayed in the current model. |
| `Tools` | Submenu for additional tools. Includes `Translate MMD Names`, which converts MMD names using a dictionary, and `Time Editor` (`Import VMD as Clip...`, `Convert Animation to Clip`) for working with VMDs as clips. |
| [`Animator Toolset`](/maya_mmd_tools/en/guides/animator-toolset) | Opens a toolset for adjusting poses and morphs. |
| `Manage Control Rig` | Opens the control rig management window (experimental). |
| `HumanIK (Experimental)` | Opens the window for retargeting with HumanIK (experimental). |

Find step-by-step instructions in the [guides](/maya_mmd_tools/en/guides). If you get an error, look up the symptom in [Troubleshooting](/maya_mmd_tools/en/reference/troubleshooting).

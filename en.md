---
title: Maya MMD Tools
description: >-
  Tools for importing, editing, and exporting MMD PMD, PMX, and VMD files in
  Maya.
---
Bring MikuMikuDance (MMD) models and motions into a Maya scene while preserving their structure, including bones, IK, morphs, and physics. You can edit imported models in the MMD Editor and export them as PMX or VMD. You can also preview models in the viewport with the MMD shader.

![Screenshot of Maya MMD Tools](/maya_mmd_tools/blume-assets/content/assets/feature.png)

Credit: Model [Genoge-style Miku](https://bowlroll.net/file/320915)

> **Note**: This tool is currently in alpha, and its UI and workflows may change.

## Quick start [#クイックスタート]

1. Download the latest ZIP from the [GitHub releases page](https://github.com/yohawing/maya_mmd_tools/releases) and extract it to a temporary folder.
2. Drag and drop `drag_drop_install.py` from the extracted folder into the Maya viewport, then restart Maya.
3. In `Windows > Settings/Preferences > Plug-in Manager`, check `Loaded` for `mmd_tools_plugin.py`.
4. Open `MMD > MMD Editor`, select a PMX or PMD file on the `Import` tab, and click `Import Model`.

For detailed installation steps, see [Getting started](/maya_mmd_tools/en/getting-started).

## Features [#できること]

- Import PMX and PMD models (meshes, materials and textures, bones, IK and append transforms, morphs, display frames, rigid bodies and joints)
- Import VMD motions and VPD poses (bones, morphs, camera, lights, IK on/off)
- Viewport rendering with the MMD shader through RenderOverride (DirectX 11 only)
- Physics simulation with Bullet (real-time or baked)
- Model editing in the MMD Editor, and export to PMX, VMD, and VPD (experimental)
- Retargeting and control rig generation with HumanIK (experimental)

## Find by task [#目的から探す]

| What you want to do | Where to start |
| --- | --- |
| Install the tools and load your first model and motion | [Getting started](/maya_mmd_tools/en/getting-started) |
| Load motions, poses, or cameras | [Animation](/maya_mmd_tools/en/guides/animation) |
| Quickly adjust poses, expressions, and viewport visibility with pickers | [Animator Toolset](/maya_mmd_tools/en/guides/animator-toolset) |
| Animate hair and clothing with physics | [Physics](/maya_mmd_tools/en/guides/physics) |
| Display models in the viewport with an MMD-like look | [Rendering](/maya_mmd_tools/en/guides/rendering) |
| Edit materials, bones, morphs, and display frames | [Editing models](/maya_mmd_tools/en/guides/editing) |
| Export PMX, VMD, or VPD | [Export](/maya_mmd_tools/en/guides/export) |
| Check feature support status | [Feature support](/maya_mmd_tools/en/reference/features) |
| Find out why something isn't working | [Troubleshooting](/maya_mmd_tools/en/reference/troubleshooting) |

## Related projects [#関連プロジェクト]

[mmd-anim](https://github.com/yohawing/mmd-anim) is used for features such as baked VMD export. Development was informed by [mmdpaimaya](https://github.com/phyblas/mmdpaimaya) and [blender_mmd_tools](https://github.com/MMD-Blender/blender_mmd_tools).

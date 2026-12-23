---
title: Rendering
description: >-
  Switch to MMD Render in a DirectX 11 environment and adjust self-shadow and
  material drawing settings.
---
MMD Render is a renderer that displays MMD-like shading in the viewport. When you switch the viewport renderer to `MMD Render`, it draws toon shading, sphere maps, outlines, self-shadows, and more, based on the PMX material settings.

> **Note**: MMD Render is an experimental feature and works only in the DirectX 11 viewport. It is not guaranteed to look exactly the same as MMD.

## Before you begin [#事前に準備する]

The drawing data for MMD Render is created when a model is imported. Before loading a model, switch the Viewport 2.0 rendering engine to `DirectX 11` in Maya's Preferences, then restart Maya. For the steps, see [Installation](/maya_mmd_tools/en/getting-started/installation).

If a model was loaded while DirectX 11 was not active, switching to `MMD Render` keeps the standard viewport display, and a warning appears in the Script Editor. In this case, enable DirectX 11 and then reload the model in a new scene.

## Switch to MMD Render [#mmd-renderに切り替える]

1. Select the viewport panel where you want to use MMD Render.
2. From the panel menu, choose `Renderer` > `MMD Render`.

The renderer is set per panel. You can preview one panel in MMD Render while editing in the standard viewport in another panel.

If MMD Render cannot draw the scene, the panel automatically falls back to the standard viewport display and shows a warning. Check the Script Editor for the cause.

In the standard viewport, materials are approximated with Standard Surface. Because the MMD material values are stored separately on the model, switching the display does not change the material settings.

## Set up self-shadows [#セルフシャドウを設定する]

Self-shadow settings are shared across the scene and are stored on the `mmd_light` controller.

1. In the panel menu, open `Renderer` and click the option box next to `MMD Render`.
2. In the `MMD Render` window, choose a mode under `Self Shadow`.

![MMD Render options window showing the self-shadow mode, saved shadow distance, and reload button](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-self-shadow.png)

If the scene has no MMD light, the window shows a `Create MMD Light` button. Click it to create a light and enable the settings. If the scene has more than one MMD light, the settings cannot be changed; reduce them to a single light in the scene, then click `Reload`.

The self-shadow mode and distance from a VMD are also loaded together with the light motion.

## Change material drawing settings [#マテリアルの描画設定を変える]

Drawing settings for each material are changed on the `Material` tab of `MMD > MMD Editor`.

![Drawing settings on the right side of the Material tab. 1 is Basic Properties, 2–4 are the main items under Textures, and 5 is Apply](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-properties.png)

1. Select a material in the `Material List` on the left.
2. Change the values on the right, then click `Apply` (5 in the figure).

| No. | Group | Main items |
| --- | --- | --- |
| 1 | `Basic Properties` | `Diffuse Color`, `Transparency`, `Specular Color`, `Specular Coefficient`, `Ambient Color` |
| 2–4 | `Textures` | `Texture Path` (2 in the figure), `Sphere Texture Path`, `Sphere Mode` (3 in the figure), `Toon Sharing` (4 in the figure), `Toon Texture` |
| — | `Rendering Flags` | `Double Sided`, `Ground Shadow`, `Cast Self Shadow`, `Receive Self Shadow`, `Edge Drawing`, `Vertex Color`, `Point Drawing`, `Line Drawing` (shown further down when you scroll) |
| — | `Edge Properties` | `Edge Color`, `Edge Size` (shown further down when you scroll) |

For `Sphere Mode` (3 in the figure), you can choose `Disabled`, `Multiply (SPH)`, `Additive (SPA)`, or `Subtexture`. When you select `Toon Sharing` (4 in the figure), the material uses one of the shared toon textures, `toon01.bmp` through `toon10.bmp`.

To display outlines, select `Edge Drawing` and set `Edge Color` and `Edge Size`. The `Shader Outline` setting in `Edge Properties` applies only to the legacy DX11 shader, so use `Edge Drawing` with MMD Render. For materials whose back faces should also be visible, select `Double Sided`.

![Rendering Flags and Edge Properties at the bottom of the Material tab. 1 is Double Sided, 2 is Edge Drawing, 3 is Edge Color, and 4 is Edge Size](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-flags.png)

## Fix overlapping semi-transparent parts [#半透明の重なりを調整する]

Like MMD, MMD Render draws materials in PMX material order. If semi-transparent parts of hair or clothing overlap incorrectly, reorder the materials with `Up` and `Down` on the `Material` tab toolbar.

## Limitations [#制限事項]

- MMD Render works only with DirectX 11. It cannot be used in the OpenGL viewport.
- `Shadow Distance (Saved Value)` in the `MMD Render` window is a value for saving and motion only; it does not affect drawing.
- Material morphs in the standard viewport are displayed with approximated color and opacity.
- An exact visual match with MMD is not guaranteed.

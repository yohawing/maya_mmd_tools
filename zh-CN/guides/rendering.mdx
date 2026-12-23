---
title: 渲染
description: 在 DirectX 11 环境下切换到 MMD Render，并调整自阴影和材质的绘制设置。
---
MMD Render 是一款用于在视口中显示接近 MMD 着色效果的渲染器。将视口的渲染器切换为`MMD Render`后，它会根据 PMX 的材质设置绘制卡通着色（Toon）、球面贴图（Sphere）、轮廓线和自阴影等效果。

> **注意**：MMD Render 是实验性功能，仅在 DirectX 11 视口中运行。不保证显示效果与 MMD 完全一致。

## 事先准备 [#事前に準備する]

MMD Render 的绘制数据在导入模型时生成。加载模型前，请在 Maya 的首选项中将 Viewport 2.0 的渲染引擎切换为`DirectX 11`，然后重启 Maya。具体步骤请参阅[安装](/maya_mmd_tools/zh-CN/getting-started/installation)。

如果模型是在非 DirectX 11 状态下加载的，即使切换到`MMD Render`，也只会以标准视口显示，并且脚本编辑器中会出现警告。此时，请先启用 DirectX 11，然后在新场景中重新加载模型。

## 切换到 MMD Render [#mmd-renderに切り替える]

1. 选择要用 MMD Render 显示的视口面板。
2. 在面板菜单的`Renderer`（渲染器）中选择`MMD Render`。

切换按面板进行。你可以在一个面板中用 MMD Render 预览，同时在另一个面板中用标准视口进行编辑。

当 MMD Render 无法绘制时，会自动恢复为标准视口显示并显示警告。请在脚本编辑器中查看原因。

在标准视口中，材质以 Standard Surface 近似显示。MMD 的材质值另外保存在模型中，因此切换显示方式不会改变材质设置。

## 设置自阴影 [#セルフシャドウを設定する]

自阴影设置为整个场景共用，保存在`mmd_light`控制器中。

1. 在面板菜单的`Renderer`（渲染器）中，打开`MMD Render`旁边的选项框。
2. 在`MMD Render`窗口的`Self Shadow`（自阴影）中选择模式。

![MMD Render 选项窗口，显示自阴影模式、保存的阴影距离和重新加载按钮](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-self-shadow.png)

如果场景中没有 MMD 灯光，窗口中会显示`Create MMD Light`（创建 MMD 灯光）按钮。点击后会创建灯光，之后即可更改设置。如果存在多个 MMD 灯光，则无法更改设置，请先将场景中的灯光整理为一个，然后点击`Reload`（重新加载）。

VMD 中自阴影的模式和距离也会与灯光动作一起加载。

## 更改材质的绘制设置 [#マテリアルの描画設定を変える]

各材质的绘制设置在`MMD > MMD Editor`的`Material`（材质）选项卡中更改。

![材质选项卡右侧的绘制设置。图中 1 为 Basic Properties，图中 2～4 为 Textures 中的主要项目，图中 5 为 Apply](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-properties.png)

1. 在左侧的`Material List`（材质列表）中选择材质。
2. 在右侧更改数值，然后点击`Apply`（应用）（图中 5）。

| 编号 | 分组 | 主要项目 |
| --- | --- | --- |
| 1 | `Basic Properties`（基本属性） | `Diffuse Color`（漫反射颜色）、`Transparency`（透明度）、`Specular Color`（高光颜色）、`Specular Coefficient`（高光系数）、`Ambient Color`（环境光颜色） |
| 2～4 | `Textures`（纹理） | `Texture Path`（纹理路径）（图中 2）、`Sphere Texture Path`（球面贴图路径）、`Sphere Mode`（球面贴图模式）（图中 3）、`Toon Sharing`（共享卡通贴图）（图中 4）、`Toon Texture`（卡通贴图） |
| — | `Rendering Flags`（绘制标志） | `Double Sided`（双面绘制）、`Ground Shadow`（地面阴影）、`Cast Self Shadow`（绘制到自阴影贴图）、`Receive Self Shadow`（自阴影）、`Edge Drawing`（边缘绘制）、`Vertex Color`（顶点色）、`Point Drawing`（点绘制）、`Line Drawing`（线绘制）（需向下滚动查看） |
| — | `Edge Properties`（边缘设置） | `Edge Color`（边缘颜色）、`Edge Size`（边缘大小）（需向下滚动查看） |

`Sphere Mode`（图中 3）可从`Disabled`（禁用）、`Multiply (SPH)`（乘算 (SPH)）、`Additive (SPA)`（加算 (SPA)）、`Subtexture`（子纹理）中选择。勾选`Toon Sharing`（图中 4）后，将使用`toon01.bmp`到`toon10.bmp`的共享卡通贴图。

要显示轮廓线，请勾选`Edge Drawing`，并设置`Edge Color`和`Edge Size`。`Edge Properties`中的`Shader Outline`（着色器轮廓）是旧版 DX11 着色器专用的设置，因此在 MMD Render 中请使用`Edge Drawing`。对于需要同时显示背面的材质，请勾选`Double Sided`。

![材质选项卡下方的 Rendering Flags 和 Edge Properties。图中 1 为 Double Sided，2 为 Edge Drawing，3 为 Edge Color，4 为 Edge Size](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/rendering-material-flags.png)

## 调整半透明部分的重叠 [#半透明の重なりを調整する]

MMD Render 与 MMD 一样，按照 PMX 的材质顺序进行绘制。如果头发或服装等半透明部分的重叠显示异常，请使用`Material`（材质）选项卡工具栏中的`Up`（上移）和`Down`（下移）调整材质顺序。

## 限制事项 [#制限事項]

- MMD Render 仅支持 DirectX 11，无法在 OpenGL 视口中使用。
- `MMD Render`窗口中的`影距離（保存値）`（阴影距离（保存值））是用于保存和动作的值，不会反映到绘制中。
- 在标准视口中，材质变形（Morph）会以近似的颜色和不透明度显示。
- 不保证显示效果与 MMD 完全一致。

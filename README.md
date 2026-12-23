# Maya MMD Tools

Maya MMD Tools brings MikuMikuDance (MMD) workflows into Autodesk Maya, letting you import PMX and PMD models, animate them with VMD motions, and edit poses and expressions in Maya.

- [日本語 README](docs/README_ja.md)
- [Download latest release](https://github.com/yohawing/maya_mmd_tools/releases/latest)
- Official site — [English](https://yohawing.github.io/maya_mmd_tools/en/) · [日本語](https://yohawing.github.io/maya_mmd_tools/) · [简体中文](https://yohawing.github.io/maya_mmd_tools/zh-CN/) · [繁體中文](https://yohawing.github.io/maya_mmd_tools/zh-TW/)

![Maya MMD Tools viewport preview](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/feature.png)

> Model credit — [Genoge miku](https://bowlroll.net/file/320915)

## Key Features

- **Import and edit PMX and PMD models** with bones, IK, append transforms, morphs, display frames, and physics directly in Maya. PMD is import-only, and PMX 2.0 export is experimental.
- **Preview MMD looks with MMD Render** for toon shading and sphere maps in the Maya viewport (Windows DirectX 11 only).
- **Combine body and facial VMD clips in Maya's Time Editor** to layer motions non-destructively. Camera VMD, light VMD, and VPD pose files are also supported via standard import.
- **Animator Toolset** can be docked in Maya to adjust finger poses and facial expressions.
- **Control Rig (experimental) and Bullet physics** are also supported.
- **Export VMD motions** using bake export for characters, and either `Bake Timeline` or `Preserve Keys` for cameras.

![Animator Toolset UI](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/screenshots/ui/animator-toolset.png)

Detailed workflow guides, supported formats, and current limitations are collected in the [Feature Reference](https://yohawing.github.io/maya_mmd_tools/en/reference/features/).

## System Requirements

- Autodesk Maya 2024–2027 (bundled Python 3.10 or later)
- Windows 11 (`MMD Render` requires DirectX 11 on Windows)
- macOS binaries are included, though Maya on macOS has not yet been verified on physical hardware

## Installation

1. Download `maya_mmd_tools-<version>.zip` from Assets on the [latest release page](https://github.com/yohawing/maya_mmd_tools/releases/latest).
2. Extract the ZIP archive to a local folder.
3. Start Maya, then drag and drop `drag_drop_install.py` from the extracted folder into the Maya viewport.
4. Check the destination path in the completion dialog and click `OK`.
5. If the `MMD` menu does not appear, restart Maya, open `Plug-in Manager`, and enable `Loaded` for `mmd_tools_plugin.py` (`Auto load` is optional).

For updating, uninstalling, and troubleshooting, see the [Installation Guide](https://yohawing.github.io/maya_mmd_tools/en/getting-started/installation/).

## Quick Start

1. Open `MMD > MMD Editor` from Maya's menu bar.
2. Go to `Import > Model`, select a PMX or PMD file, and click `Import Model`.
3. Select the imported model under `Current Model`.
4. Go to `Import > Animation`, select a VMD file, and click `Import Animation`.
5. Play the animation on the Maya timeline.

## License

Maya MMD Tools is released under the [MIT License](LICENSE).

## Support

For bug reports or questions, open an issue on [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) with your Maya version, OS, reproduction steps, and error details.

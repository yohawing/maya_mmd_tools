# Maya MMD Tools

Maya MMD Tools brings MikuMikuDance (MMD) workflows into Autodesk Maya, letting you import PMX and PMD models, animate them with VMD motions, and edit poses and expressions in Maya.

- [日本語 README](docs/README_ja.md)
- [Download latest release](https://github.com/yohawing/maya_mmd_tools/releases/latest)
- Official site — [English](https://yohawing.github.io/maya_mmd_tools/en/) · [日本語](https://yohawing.github.io/maya_mmd_tools/) · [简体中文](https://yohawing.github.io/maya_mmd_tools/zh-CN/) · [繁體中文](https://yohawing.github.io/maya_mmd_tools/zh-TW/)

![Maya MMD Tools viewport preview](https://raw.githubusercontent.com/yohawing/maya_mmd_tools/e9b6d2c8767ee6b1da865059af6f7c4fcd099a37/docs/assets/feature.png)

> Model credit — [Genoge miku](https://bowlroll.net/file/320915)

## Edit Models and Export PMX

Importing a PMX or PMD model builds its meshes, bones, materials, and morphs inside a Maya scene. On Windows with DirectX 11, MMD Render lets you check toon shading and sphere maps directly in the viewport.

MMD Editor uses tabs and field names familiar to PMX Editor users. Change material colors or textures, adjust bones and morphs, and export the edited model as PMX 2.0.

## Edit Motion and Export VMD

Import a VMD motion to edit bone and facial animation keys in Maya. Keep IK and append transforms as a rig, or bake each frame’s pose into keys.

You can adjust poses with the Control Rig for semi-standard bones, and play back and bake Bullet physics. Export the entire timeline or a selected frame range as a character VMD.

**Optional tools** include Animator Toolset for fingers and expressions, HumanIK for transferring motion between models, and Time Editor integration for arranging VMD clips.

## Format Support and Limitations

| Format | Import | Export | Limitations |
| --- | --- | --- | --- |
| PMX | Supported | PMX 2.0 only | SDEF and QDEF are treated as BDEF4 equivalents. UV morphs keep metadata only and are not applied to UV sets. |
| PMD | Supported | Not supported | Import only. Export edited models as PMX 2.0 instead. |
| Character VMD | Supported | Supported | Original keys are not preserved. Evaluated results over the selected frame range are baked on export. |
| Camera and Light VMD | Supported | Supported | Choose `Bake Timeline` or `Preserve Keys` for cameras. Self-shadow export is unsupported. |
| VPD | Supported | Supported | One pose per file. Export uses the current frame. |

Export, Control Rig, HumanIK, and MMD Render are experimental features. Physics is off by default. Simulation results may differ from MMD.

[Feature support](https://yohawing.github.io/maya_mmd_tools/en/reference/features/) · [Compatibility and known limitations](https://yohawing.github.io/maya_mmd_tools/en/reference/compatibility/)

## System Requirements

- Autodesk Maya 2024–2027 (bundled Python 3.10 or later)
- Windows 11 (`MMD Render` requires DirectX 11 on Windows)
- macOS binaries are included, though Maya on macOS has not yet been verified on physical hardware

[Installation and updates](https://yohawing.github.io/maya_mmd_tools/en/getting-started/installation/)

## Development and Verification

The project consists of a Python Maya UI, a C++ plugin, and mmd-anim. GitHub Actions runs Ruff, Maya-free unit tests, and GoldenOracle numerical comparisons.

For v0.9.2, we ran unit and integration tests on Maya 2024–2027 on Windows. Additional checks in Maya 2024 included the following.

- **Model round trips** — We imported two PMX test models, exported them as PMX, re-imported them, and compared supported fields.
- **Motion consistency** — We applied four VMD motions with different key densities to one real-world PMX model. Mesh vertex positions from baked and rigged imports agreed within tolerance at the start, midpoint, and end of each motion, across all 12 samples.

This comparison covers two import methods in Maya. It does not establish parity with MMD or compatibility with every model.

For development, use `uvx nox -s ci_unit` to run Maya-free unit tests and `uvx nox -s tests -- --type integration` to run integration tests in Maya.

[Development guide](https://yohawing.github.io/maya_mmd_tools/en/project/development/)

## License

Maya MMD Tools is released under the [MIT License](LICENSE).

## Support

For bug reports or questions, open an issue on [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) with your Maya version, OS, reproduction steps, and error details.

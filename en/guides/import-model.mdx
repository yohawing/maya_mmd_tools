---
title: Importing Models
description: >-
  How to configure PMX and PMD imports, create a new model from a template, and
  handle name conversion and texture repair.
---
This page covers the settings for importing PMX and PMD models, and how the tool automatically converts names and repairs textures during import. For the basic import steps, see [Loading Your First Model](/maya_mmd_tools/en/getting-started/first-model).

To display models with MMD Render, switch the Viewport 2.0 rendering engine to DirectX 11 before importing a model. For setup instructions, see [Installation](/maya_mmd_tools/en/getting-started/installation) and [Rendering](/maya_mmd_tools/en/guides/rendering).

## Choosing import settings [#インポート設定を選ぶ]

The settings are on the left side of the `Model` page in the `Import` tab of `MMD > MMD Editor`. Your changes are saved and used for future imports, including drag-and-drop imports.

![Settings on the left side of the Model page in the Import tab. The numbers match the table below](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-settings.png)

| No. | Setting | Description |
| --- | --- | --- |
| 1 | `Scale` | The scale factor applied to the model on import. |
| 2 | `Use Namespace` | Creates a Maya namespace for each model to prevent name collisions. Select `Custom namespace` to specify a name. If left blank, a name is generated automatically. |
| 3 | `New File` | Creates a new scene before importing. |
| 4 | `Create MMD Control Rig` | Creates a control rig after import (experimental). For details, see [Control Rig](/maya_mmd_tools/en/guides/control-rig). |
| 5 | `Separate Meshes by Material` | Imports each material as a separate mesh. |
| 6 | `Auto-resolve textures` | Automatically repairs texture paths that contain non-ASCII characters. Enabled by default. |
| 7 | `Import Physics` | Creates rigid bodies and joints from the PMX physics data. Enabled by default. |

Enable `Use Namespace` when you import the same model more than once or when nodes with the same names already exist in the scene. If the model contains a comment, such as terms of use, it is shown in a dialog after import.

## Creating a new model from a template [#テンプレートから新しいモデルを作る]

You can create a new MMD model from a bundled template without importing a PMX file.

![The New MMD Model button on the Model page of the Import tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-new-model.png)

1. On the `Model` page of the `Import` tab, click `New MMD Model`.
2. In `Template`, select `1ボーン1Cube` or `準標準ボーン`.
3. Enter `Model Name (JP)` and `Model Name (EN)`, and then click `OK`.

![New MMD Model dialog for selecting a template and entering Japanese and English model names](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-create-dialog.png)

The new model is selected as the `Current Model`. You can then edit its materials, bones, morphs, and more by following the steps in [Editing Models](/maya_mmd_tools/en/guides/editing).

## Name conversion [#名前の変換]

Maya node names cannot contain Japanese or other non-ASCII characters. For this reason, the names of bones, materials, morphs, and other elements are converted on import: to English names using a dictionary, or to safe hash-based names when no dictionary entry exists. The original PMX names are kept separately from the node names, and you can view and edit them as `Japanese Name` and `English Name` in each tab of the MMD Editor.

To reassign English names in bulk after import, use `MMD > Tools > Translate MMD Names`.

![Translate MMD Names dialog showing a preview with the bundled standard name dictionary](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-translate-names.png)

1. If the scene contains more than one MMD model, select the target model in Maya. If there is only one model in the scene, it is selected automatically.
2. Choose `MMD > Tools > Translate MMD Names`.
3. In `Dictionary CSV`, specify a dictionary CSV file. The default is the bundled standard name dictionary.
4. Click `Preview` and review the changes.
5. When changes are found, `Apply` becomes available. Click `Apply` to apply them.

When `Also rename Maya nodes` is enabled, node names in the Outliner are also changed to safe, unique names. You can revert the changes with a single undo.

## Repairing non-ASCII texture paths [#非asciiのテクスチャパスを修復する]

Maya may fail to load textures whose paths contain Japanese or other non-ASCII characters, so the textures are not displayed. When `Auto-resolve textures` is enabled, the affected textures are copied to files with alphanumeric names during import and reassigned to the materials. The original files are not modified.

If any textures cannot be repaired automatically, the `Some textures can't be displayed` dialog opens after import.

![Dialog listing textures that cannot be displayed, with the Fix all button outlined in red](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/import-model-repair-textures.png)

1. Check the problem textures and the reasons in the list. Select a row to see the full path.
2. Click `Fix all`. Each file is copied with an alphanumeric name to the `sourceimages` folder of the current Maya project and reassigned.
3. To check the destination, click `Open folder`.

To repair textures again after import, set the target model as the `Current Model` in the MMD Editor, and then choose `MMD > Repair Texture Paths`.

> **Note**: Paths that point outside the model folder, missing files, and files in unsupported formats cannot be repaired. The reason is shown in the `Problem` column of the dialog.

## SDEF and QDEF handling [#sdefqdefの扱い]

PMX SDEF and QDEF weights are imported as linear skin weights equivalent to BDEF4. Because the deformation specific to SDEF and QDEF is not reproduced, the mesh around joints may look thinner depending on the model and motion. These weights are also exported as BDEF4.

## Limitations [#制限事項]

- PMD is supported for import only. Export supports PMX 2.0 only.
- Additional UVs are kept as metadata but are not applied to Maya UV sets.
- PMX 2.1 flip morphs, impulse morphs, and soft bodies are not supported.
- Models with complex rigs have known issues with IK and append (付与) behavior.

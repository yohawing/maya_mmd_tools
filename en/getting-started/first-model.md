---
title: Load Your First Model
description: >-
  Import a PMX or PMD model into Maya from MMD Editor and check how it looks in
  the viewport.
---
Import a PMX or PMD model from MMD Editor and check how it looks in the viewport. Complete the [installation](/maya_mmd_tools/en/getting-started/installation) first. To display the model with the MMD shader, switch the viewport to DirectX 11 before importing.

## Import a model [#モデルをインポートする]

![The file selection and import button on the Model page of the Import tab. 1 is Browse... and 2 is Import Model](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-import.png)

1. Choose `MMD > MMD Editor` to open MMD Editor.
2. Open the `Import` tab and go to the `Model` page.
3. Under `Model Import (PMX/PMD)`, click `Browse...` (1) next to `File Path` and select a PMX or PMD file.
4. Click `Import Model` (2).

When the import finishes, the model is selected in `Current Model` at the top of MMD Editor. Any edits you make and motions you load from then on apply to this `Current Model`. If the model includes a comment, such as terms of use, a dialog shows it after the import.

You can also drag and drop a PMX or PMD file onto the Maya window to import it with the same settings. Import settings such as `Scale`, `Use Namespace`, and `Import Physics` are on the left side of the `Model` page. For details on each setting, see [Importing Models](/maya_mmd_tools/en/guides/import-model).

## Check the display [#表示を確かめる]

After importing, make sure the model appears in the viewport.

- For a look closer to MMD, choose `Renderer > MMD Render` from the viewport panel menu. For details, see [Rendering](/maya_mmd_tools/en/guides/rendering).
- Physics is off right after import. To make hair and clothing move, select `Enable Physics` on the `Physics` tab. For details, see [Physics](/maya_mmd_tools/en/guides/physics).

![The Enable Physics checkbox on the Physics tab](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/first-model-physics.png)

If the model has textures that Maya can't display, the `Some textures can't be displayed` dialog opens after the import. Click `Fix all` to copy those textures to the `sourceimages` folder of the current Maya project with alphanumeric names and relink them. The original files are not changed. For how this works and how to fix textures later, see [Importing Models](/maya_mmd_tools/en/guides/import-model).

Next, go to [Load Your First Animation](/maya_mmd_tools/en/getting-started/first-animation).

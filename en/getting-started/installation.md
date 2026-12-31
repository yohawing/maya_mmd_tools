---
title: Installation
description: >-
  Steps for downloading the release ZIP, enabling the plugin, configuring
  DirectX 11, and updating or uninstalling.
---
## System requirements [#システム要件]

- Maya: 2024–2027
- OS: Windows 11 / macOS
- Python: 3.10 or later (bundled with Maya 2024–2027)

The macOS version supports Apple Silicon and Intel, but validation on actual machines is still pending. For details, see [Compatibility](/maya_mmd_tools/en/reference/compatibility).

## Download the files [#ファイルをダウンロードする]

1. Download the latest `maya_mmd_tools-*.zip` from the [GitHub releases page](https://github.com/yohawing/maya_mmd_tools/releases). The ZIP from `Code > Download ZIP` on the repository page does not contain the plugin itself and cannot be installed.
2. Extract the ZIP file to a temporary folder.

## Install by drag and drop [#ドラッグドロップでインストールする]

1. Start Maya.
2. Drag and drop `drag_drop_install.py` from the extracted folder into the Maya viewport.
3. In the installation complete dialog, check the destination folder and module file, then click `OK`.
4. Restart Maya.

The `maya_mmd_tools` folder and `maya_mmd_tools.mod` are created in your Maya user `modules` folder.

## Enable the plugin [#プラグインを有効にする]

1. Start Maya. If it is already running, restart it.
2. Open `Windows > Settings/Preferences > Plug-in Manager`.
3. Check `Loaded` for `mmd_tools_plugin.py`. To load the plugin automatically when Maya starts, also check `Auto load`.

## Verify the installation [#インストールを確かめる]

The installation is complete when the menu bar contains an `MMD` menu and `MMD > MMD Editor` opens the MMD Editor. If the menu does not appear, restart Maya.

You can change the display language with `Language` (2 in the figure) on the `Settings` tab (1 in the figure). The default is Japanese.

![Language switching on the MMD Editor Settings tab. 1 in the figure is the Settings tab, and 2 is Language](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/installation-language.png)

## Set the viewport to DirectX 11 [#ビューポートをdirectx-11にする]

Drawing with MMD shaders (MMD Render) works only with DirectX 11 on Windows. You can still load models with OpenGL, but they will not be displayed with MMD Render. To use MMD Render, apply the following setting before loading a model.

1. Open Maya Preferences.
2. Under `Display > Viewport 2.0` (as labeled in the English UI), set `Rendering engine` to `DirectX 11`.
3. Restart Maya.

For how to switch the display, see [Rendering](/maya_mmd_tools/en/guides/rendering).

## Update [#更新する]

Extract the new ZIP, drag and drop `drag_drop_install.py` into the viewport using the same steps, and then restart Maya. The contents of the existing `maya_mmd_tools` folder are deleted and replaced with the new files, and `maya_mmd_tools.mod` is also rewritten.

## Uninstall [#アンインストールする]

There is no dedicated uninstaller.

1. In the Plug-in Manager, uncheck `Loaded` and `Auto load` for `mmd_tools_plugin.py`.
2. Quit Maya.
3. Delete the `maya_mmd_tools` folder and `maya_mmd_tools.mod` from your Maya user `modules` folder.

You can find the location of the `modules` folder in the path shown in the installation complete dialog.

Next, go to [Load your first model](/maya_mmd_tools/en/getting-started/first-model).

---
title: 安装
description: 从下载发布版 ZIP、启用插件、设置 DirectX 11，到更新和卸载的操作步骤。
---
获取发布版 ZIP，通过拖放方式安装到 Maya 中，然后启用插件。本页还汇总了使用 MMD 着色器显示所需的 DirectX 11 设置，以及更新和卸载的步骤。

## 系统要求 [#システム要件]

- Maya：2024～2027
- 操作系统：Windows 11 / macOS
- Python：3.10 及以上（Maya 2024～2027 已自带）

发布版包含适用于 Maya 2024～2027 的 Windows 二进制文件以及支持 Apple Silicon 和 Intel 的 macOS 通用二进制文件。macOS 版 Maya 中的实机验证尚未完成。详情请参阅[兼容性](/maya_mmd_tools/zh-CN/reference/compatibility)。

## 下载文件 [#ファイルをダウンロードする]

1. 从 [GitHub 发布页面](https://github.com/yohawing/maya_mmd_tools/releases)下载最新版本的 `maya_mmd_tools-*.zip`。通过仓库页面的 `Code > Download ZIP` 获得的 ZIP 不包含插件二进制文件，无法安装。
2. 将 ZIP 文件解压到一个临时文件夹。

## 通过拖放安装 [#ドラッグドロップでインストールする]

1. 启动 Maya。
2. 将解压后文件夹中的 `drag_drop_install.py` 拖放到 Maya 的视口中。
3. 在安装完成对话框中确认复制目标文件夹和模块文件，然后点击 `OK`。
4. 重启 Maya。

安装程序会将 Maya MMD Tools 的全部文件复制到 Maya 用户 `modules` 文件夹下的 `maya_mmd_tools` 文件夹中，并在同一 `modules` 文件夹中创建 `maya_mmd_tools.mod`。安装程序会尝试在安装后的当前会话中直接加载插件，但如果没有出现 `MMD` 菜单，请重启 Maya。

## 启用插件 [#プラグインを有効にする]

1. 启动 Maya。如果 Maya 已在运行，请重启。
2. 打开 `Windows > Settings/Preferences > Plug-in Manager`（“插件管理器”）。
3. 找到 `mmd_tools_plugin.py`。
4. 勾选 `Loaded`（已加载）。如果希望 Maya 启动时自动加载，请同时勾选 `Auto load`（自动加载）。

## 确认安装 [#インストールを確かめる]

如果 Maya 菜单栏中新增了 `MMD` 菜单，并且其中包含 `MMD Editor`，则说明安装已完成。选择 `MMD > MMD Editor` 即可打开 MMD Editor 窗口。

MMD Editor 的显示语言可以在 `Settings`（设置）选项卡（图中 1）的 `Language`（语言）（图中 2）中切换。默认语言为日语。

![MMD Editor 设置选项卡中的语言切换。图中 1 为 Settings 选项卡，图中 2 为 Language](/maya_mmd_tools/blume-assets/content/assets/screenshots/ui/installation-language.png)

## 将视口设置为 DirectX 11 [#ビューポートをdirectx-11にする]

使用 MMD 着色器进行绘制（MMD Render）仅支持 Windows 上的 DirectX 11。在 OpenGL 下也可以加载模型，但无法以 MMD Render 显示。如需使用 MMD Render，请在加载模型之前完成以下设置。

1. 打开 Maya 的首选项（Preferences）。
2. 将 `Display > Viewport 2.0`（英文界面中的名称）中的 `Rendering engine`（渲染引擎）设置为 `DirectX 11`。
3. 重启 Maya。

关于显示方式的切换，请参阅[渲染](/maya_mmd_tools/zh-CN/guides/rendering)。

## 更新 [#更新する]

解压新版本的 ZIP，按照相同步骤将 `drag_drop_install.py` 拖放到 Maya 的视口中，然后重启 Maya。安装程序会先删除 `modules` 文件夹中现有 `maya_mmd_tools` 文件夹的内容，再复制新文件，并重新写入 `maya_mmd_tools.mod`。

## 卸载 [#アンインストールする]

没有专用的卸载程序。请按照以下步骤删除。

1. 在插件管理器中取消勾选 `mmd_tools_plugin.py` 的 `Loaded`（已加载）和 `Auto load`（自动加载）。
2. 退出 Maya。
3. 从 Maya 用户 `modules` 文件夹中删除 `maya_mmd_tools` 文件夹和 `maya_mmd_tools.mod`。

`modules` 文件夹的位置可以通过安装完成对话框中显示的路径进行确认。

接下来，请前往[加载第一个模型](/maya_mmd_tools/zh-CN/getting-started/first-model)。

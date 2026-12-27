---
title: 故障排除
description: 安装、导入、显示或物理出现问题时的诊断与处理方法。
---
当安装、导入、显示或物理出现问题时，可以根据症状找到首先要检查的位置和处理方法。

首先打开 Maya 的脚本编辑器（Script Editor），查看最先出现的错误或警告。MMD Editor 底部的状态栏也会显示导入结果和错误摘要。

| 症状 | 首先检查的位置 | 处理方法 |
| --- | --- | --- |
| 安装时提示`This download does not contain the plug-in binaries`，或 DLL 加载出错 | ZIP 的来源 | 使用[发布页面](https://github.com/yohawing/maya_mmd_tools/releases/latest)上的`maya_mmd_tools-*.zip`，而不是`Code > Download ZIP` |
| 不显示`MMD`菜单 | 插件管理器（Plug-in Manager）中的`mmd_tools_plugin.py`，脚本编辑器中的`Plugin initialization failed` | 勾选`Loaded`。如果刚完成安装，请按照[安装](/maya_mmd_tools/zh-CN/getting-started/installation)中的步骤重启 Maya |
| 模型导入失败并提示`PMX import requires C++ Fast Load` | Maya 版本、安装位置的`maya_mmd_tools`文件夹 | 确认使用的是 Maya 2024～2027，并从发布版 ZIP 重新安装 |
| 选择`MMD Render`后仍保持标准显示 | 脚本编辑器中的`This model has no MMD render data` | 在 DirectX 11 下，于新场景中重新导入模型 |
| `MMD Render`警告`Could not use MMD rendering`并恢复为标准显示 | 警告后面`Reason:`的内容 | 确认原因，并检查是否在 DirectX 11 下运行 |
| 纹理不显示，或模型变为透明 | 纹理路径中的非 ASCII 字符、纹理文件是否存在 | 按照[修复纹理路径](/maya_mmd_tools/zh-CN/guides/import-model#非asciiのテクスチャパスを修復する)的步骤修正图像的引用路径 |
| `Repair Texture Paths`要求选择目标模型 | MMD Editor 中的`Current Model`（当前模型） | 将目标模型设为`Current Model`后重新执行 |
| VMD 因`VMD model motion requires a current model`无法导入 | MMD Editor 中的`Current Model` | 先将要应用动作的模型选为`Current Model`，再进行导入 |
| 拖放的 VMD・VPD 因`select one MMD model before dropping`未被应用 | 场景中 MMD 模型的数量和选择状态 | 在 Maya 中只选择 1 个目标模型，然后重新拖放 |
| 导入完成但带有警告 | 警告对话框、脚本编辑器 | 确认警告内容。如果只是纹理相关的警告，可通过修复纹理解决 |
| 头发或服装不摆动 | 物理演算选项卡中的`Enable Physics`，以及导入时的`Import Physics` | 勾选`Enable Physics`。如果没有刚体，请检查[物理的导入设置](/maya_mmd_tools/zh-CN/guides/physics#剛体とジョイントを読み込む)后重新导入 |
| 部分模型或动作中网格看起来变瘦 | PMX 顶点是否为 SDEF・QDEF | 这是已知限制。SDEF・QDEF 会转换为 BDEF4 后导入 |
| 无法移动腿部或部分骨骼 | 与骨骼变形（Bone Morph）的冲突 | [创建控制绑定](/maya_mmd_tools/zh-CN/guides/control-rig#コントロールリグを作成する)，然后选择控制器进行移动 |

已知限制的列表请参阅[兼容性](/maya_mmd_tools/zh-CN/reference/compatibility)，物理和渲染的设置请参阅[物理](/maya_mmd_tools/zh-CN/guides/physics)和[渲染](/maya_mmd_tools/zh-CN/guides/rendering)。

## 报告问题 [#問題を報告する]

如果问题仍未解决，请附上以下信息，在[GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues)中报告。

- Maya 和操作系统的版本
- 复现步骤
- 错误内容（脚本编辑器的输出等）
- 如果可以，请提供模型的发布来源链接和截图

报告的写法也请参阅[参与贡献](/maya_mmd_tools/zh-CN/project/contributing)。

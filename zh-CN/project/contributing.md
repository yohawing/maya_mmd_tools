---
title: 参与贡献
description: 报告问题以及向仓库提交变更的步骤。
---
本页汇总了报告问题以及向仓库提交变更的步骤。报告时请写明能以相同步骤重现相同症状的信息。

## 报告问题 [#不具合を報告する]

请在 [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues) 中报告，并附上以下信息：

- Maya 和操作系统的版本
- 重现步骤，以及预期结果与实际结果
- 错误内容（如 Script Editor（脚本编辑器）的输出）
- 如有可能，请附上模型或动作的发布来源链接和截图

许多 MMD 模型和动作禁止二次分发。附加文件前请先确认其分发条款；如果无法附加，请提供发布来源的链接。请从报告中删除本地绝对路径和个人信息。

报告前，也请查看[故障排除](/maya_mmd_tools/zh-CN/reference/troubleshooting)和[兼容性](/maya_mmd_tools/zh-CN/reference/compatibility)中的已知限制。

## 提交变更 [#変更を提案する]

1. 按照[开发环境](/maya_mmd_tools/zh-CN/project/development)准备仓库。
2. 从 `develop` 分支创建工作分支。
3. 进行修改，并运行相关的测试和 lint。
4. 创建指向 `develop` 分支的 Pull Request。

请在 Pull Request 中说明要解决的问题、修改后的行为以及已执行的验证。对于 Pull Request，GitHub Actions 的 CI 会运行 Ruff lint、不依赖 Maya 的单元测试以及数值比较测试。

每个提交只针对一个目的，提交信息请采用带有 `fix:`、`docs:` 等前缀的 Conventional Commits 格式。涉及导入或渲染的变更，除单元测试外，还请在 Maya 中实际确认其行为。

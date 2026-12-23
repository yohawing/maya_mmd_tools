---
title: 开发环境
description: 介绍从源代码构建、运行测试、执行 lint 以及预览文档的步骤。
---
本页介绍如何从仓库源代码构建 Maya MMD Tools 并运行测试。如果只是使用该工具，请前往[安装](/getting-started/installation)。

## 准备环境 [#環境を用意する]

开发时需要使用以下工具。

- Maya 2024～2027（测试通过 `mayapy` 运行）
- [uv](https://docs.astral.sh/uv/)（通过 `uvx nox` 运行任务）
- CMake 和 Maya devkit（构建 C++ 插件时需要）
- Rust 和 Cargo（构建 `mmd-anim` 的原生库时需要）

仓库使用 Git LFS 和子模块。克隆后请初始化子模块。

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

Maya 的安装位置会依次读取环境变量 `MAYA_LOCATION_<版本>`（例如 `MAYA_LOCATION_2024`）和 `MAYA_LOCATION`；如果都未设置，则使用各操作系统的默认安装位置。

## 仓库结构 [#リポジトリの構成]

| 路径 | 内容 |
| --- | --- |
| `mmd_tools/` | Python 包主体，分为 `core`、`io`、`converters`、`ui` 等部分。 |
| `plug-ins/` | Maya 插件入口 `mmd_tools_plugin.py`，以及按 Maya 版本区分的 C++ 插件。 |
| `cpp/` | C++ 插件 `mmd_tools_cpp` 的源代码。 |
| `external/mmd-anim/` | MMD 动画求值库 [mmd-anim](https://github.com/yohawing/mmd-anim) 的子模块。 |
| `tests/` | 单元测试、集成测试和 GUI 测试的测试用例及测试数据（fixture）。 |
| `tools/` | Nox 任务实现、验证脚本等开发工具。 |
| `docs/`、`docs-site/` | 本文档的正文和站点配置。 |
| `noxfile.py` | 构建和验证任务的统一入口。 |

## 使用 Nox 运行任务 [#noxでタスクを実行する]

构建和验证任务都集中在 `noxfile.py` 中。Nox 不会创建虚拟环境，而是直接调用 `mayapy`、CMake、Cargo 等现有工具。

```sh
# 不启动 Maya 的单元测试（与 CI 相同）
uvx nox -s ci_unit

# 使用 mayapy 运行单元测试
uvx nox -s tests

# 使用 mayapy 运行集成测试
uvx nox -s tests -- --type integration

# Maya 图形界面测试
uvx nox -s gui_tests

# 构建 mmd-anim FFI 并验证 Python 能否加载
uvx nox -s ffi_build
uvx nox -s native_smoke

# 构建 C++ 插件并验证 mayapy 能否加载
uvx nox -s cpp_build -- --maya 2024 --config Debug
uvx nox -s maya_smoke -- --maya 2024 --config Debug

# 同时验证 C++ 和原生代码路径
uvx nox -s cpp_verify -- --maya 2024 --config Debug

# 使用 mayapy 离屏捕获视口画面
uvx nox -s maya_viewport_capture -- --maya 2024
```

`tests` 会话可以通过 `--test` 缩小测试范围。未指定 Maya 版本时使用 2024。可通过 `uvx nox --list` 查看可用会话列表。

## 测试类型 [#テストの種類]

| 类型 | 位置 | 内容 |
| --- | --- | --- |
| 单元测试 | `tests/unit/` | 验证各个模块的行为。不依赖 Maya 的测试也会在 CI 中运行。 |
| 集成测试 | `tests/integration/` | 在 `mayapy` 上验证导入、转换等一系列处理流程。 |
| GUI 测试 | `tests/gui/` | 启动 Maya，并通过操作 MMD Editor 等 UI 进行验证。 |

涉及导入、绑定（rig）和渲染的改动，在单元测试通过后，还请在 Maya 中实际确认其行为。

## 运行 lint [#lintを実行する]

lint 使用 Ruff。由于 `pyproject.toml` 中启用了自动修复，请只针对改动过的文件运行。

```sh
ruff check <已修改的文件>
```

CI 中会运行不改写文件的 `ruff check --no-fix .`。

## 编辑文档 [#ドキュメントを編集する]

正文位于 `docs/`，站点配置位于 `docs-site/blume.config.ts`。在 `docs-site` 中安装依赖后，运行以下命令。

```sh
cd docs-site
npm ci
npm run dev
npm run check
npm run build
```

`npm run dev` 用于启动开发服务器，`npm run check` 用于检查站点，`npm run build` 用于生成静态站点。

文档以日语（`docs/` 根目录下）为正本，英语（`docs/en/`）、简体中文（`docs/zh-CN/`）和繁体中文（`docs/zh-TW/`）的翻译由 Blume 管理。更新日语正文后，请运行以下命令检查差异并更新翻译。

```sh
cd docs-site
npm run translate:check
npm run translate
```

执行 `npm run translate` 后会自动运行 `translation-assets.mjs`，修正翻译页面中的图片路径。

## 文档截图 [#ドキュメント用スクリーンショット]

修改 UI 后，可以在后台启动 Maya，将 UI 截图批量重新拍摄到 `docs/assets/screenshots/ui/`。

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

拍摄对象在 `tools/maya_gui/docs_shots.json` 中管理。如需更换拍摄所用的模型，请通过 `--model` 指定 PMX 文件。

在各条目的 `marks` 中列出英文 UI 的显示文本（按钮名、复选框名等），即可用红框框出这些控件，并按排列顺序标注编号。在 `crop` 中列出显示文本，则只裁切出包含这些控件的区域。UI 始终以英文界面拍摄。

在 `steps` 中列出英文 UI 的显示文本，会按顺序依次点击并逐帧拍摄，保存为 `<name>.gif`。生成 GIF 需要 ffmpeg。由于点击会改变 UI 状态，`steps` 条目应排在同一窗口的静态截图之后。无法指定会打开对话框的操作。

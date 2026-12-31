---
title: Development Environment
description: How to build from source, run tests and lint, and preview the documentation.
---
This page explains how to build Maya MMD Tools from source and run its tests. If you only want to use the tools, go to [Installation](/maya_mmd_tools/en/getting-started/installation).

## Set up the environment [#環境を用意する]

Development uses the following tools:

- Maya 2024–2027 (tests run in `mayapy`)
- [uv](https://docs.astral.sh/uv/) (tasks run with `uvx nox`)
- CMake and the Maya devkit (to build the C++ plugin)
- Rust and Cargo (to build the native library for `mmd-anim`)

After cloning, fetch the Git LFS files and initialize the submodule.

```sh
git clone https://github.com/yohawing/maya_mmd_tools.git
cd maya_mmd_tools
git lfs pull
git submodule update --init external/mmd-anim
```

To find the Maya installation, the tools check the `MAYA_LOCATION_<version>` environment variable (for example, `MAYA_LOCATION_2024`) first, then `MAYA_LOCATION`. If neither is set, they use the default installation path for your OS.

## Repository layout [#リポジトリの構成]

| Path | Contents |
| --- | --- |
| `mmd_tools/` | The main Python package (`core`, `io`, `converters`, `ui`, and other modules). |
| `plug-ins/` | The Maya plugin entry point `mmd_tools_plugin.py` and the C++ plugins for each Maya version. |
| `cpp/` | Source code for the C++ plugin `mmd_tools_cpp`. |
| `external/mmd-anim/` | Submodule for [mmd-anim](https://github.com/yohawing/mmd-anim), the MMD animation evaluation library. |
| `tests/` | Unit, integration, and GUI tests and fixtures. |
| `tools/` | Development tools, such as Nox tasks and verification scripts. |
| `docs/` | The content and site configuration for this documentation. |
| `noxfile.py` | The entry point for build and verification tasks. |

## Run tasks with Nox [#noxでタスクを実行する]

Nox doesn't create virtual environments. Instead, it calls existing tools such as `mayapy`, CMake, and Cargo.

```sh
# Unit tests without Maya (same as CI)
uvx nox -s ci_unit

# Unit tests (run with mayapy, then pytest-style tests run with uvx)
uvx nox -s tests

# Integration tests with mayapy
uvx nox -s tests -- --type integration

# Maya GUI tests
uvx nox -s gui_tests

# Build the mmd-anim FFI and verify that Python can load it
uvx nox -s ffi_build
uvx nox -s native_smoke

# Build the C++ plug-in and verify that mayapy can load it
uvx nox -s cpp_build -- --maya 2024 --config Debug
uvx nox -s maya_smoke -- --maya 2024 --config Debug

# Check the C++ and native paths together
uvx nox -s cpp_verify -- --maya 2024 --config Debug

# Capture the viewport offscreen with mayapy
uvx nox -s maya_viewport_capture -- --maya 2024
```

You can narrow down the `tests` session with `--test`. If you don't specify a Maya version, 2024 is used. Run `uvx nox --list` to see all available sessions.

## Test types [#テストの種類]

| Type | Location | Description |
| --- | --- | --- |
| Unit tests | `tests/unit/` | Check the behavior of individual modules. Tests that don't use Maya also run in CI. |
| Integration tests | `tests/integration/` | Check end-to-end workflows such as importing and converting in `mayapy`. |
| GUI tests | `tests/gui/` | Launch Maya and check the UI, such as MMD Editor, by interacting with it. |

For changes that affect importing, rigs, or rendering, make sure the unit tests pass, then also check the behavior in Maya.

## Run lint [#lintを実行する]

Linting uses Ruff. Because automatic fixes are enabled in `pyproject.toml`, run it only on the files you changed.

```sh
ruff check <changed-file>
```

CI runs `ruff check --no-fix .`, which doesn't modify any files.

## Edit the documentation [#ドキュメントを編集する]

The content is in `docs/`, and the site configuration is in `docs/blume.config.ts`.

```sh
cd docs
npm ci
npm run dev
npm run check
npm run build
```

After you install the dependencies with `npm ci`, `dev` starts the development server, `check` checks the site, and `build` generates the static site.

Japanese (directly under `docs/`) is the source of truth, and the English (`docs/en/`), Simplified Chinese (`docs/zh-CN/`), and Traditional Chinese (`docs/zh-TW/`) translations are managed with Blume. After updating the Japanese pages, check the differences and update the translations.

```sh
cd docs
npm run translate:check
npm run translate
```

`npm run translate` also automatically fixes image paths inside the translated pages.

## Documentation screenshots [#ドキュメント用スクリーンショット]

When you change the UI, you can launch Maya in the background and retake all UI screenshots in `docs/assets/screenshots/ui/` at once.

```sh
uvx nox -s docs_screenshots -- --maya 2024
```

The screenshot targets are managed in `tools/maya_gui/docs_shots.json`. To use a different model, specify a PMX file with `--model`.

The UI is always captured in English, so use English UI labels (such as button or checkbox names) in each item's settings. If you list labels in `marks`, those controls are outlined in red and numbered in the order listed. If you list labels in `crop`, the screenshot is cropped to the area that contains them.

If you list labels in `steps`, the tool clicks them in that order, captures one frame per step, and saves the result as `<name>.gif` (requires ffmpeg). Because clicking changes the UI state, place `steps` items after the still images of the same window. Actions that open a dialog aren't supported.

"""Capture the MMD Tools UI screenshots used by the docs site from a real Maya GUI.

Run ``uvx nox -s docs_screenshots -- --maya 2024`` to retake every image after
the UI changes. Images are overwritten in ``docs/assets/screenshots/ui``.

The shot list lives in ``docs_shots.json`` next to this file. Each entry has:

- ``name``: image file name without ``.png``
- ``window``: window key in ``WINDOW_SIZES``
- ``page`` (editor only): tab class name, optionally ``/<category>`` for Import/Export pages
- ``click_before`` (optional): English UI texts clicked before grabbing (e.g. switch sub-tab)
- ``scroll_to`` (optional): English UI text scrolled into view inside a ``QScrollArea``
- ``mode`` (optional): mode itemData to select in ``rig_bake_dialog``
- ``model`` (optional): repo-relative PMX path to import before grabbing this shot
- ``marks`` (optional): English UI texts to outline with numbered badges 1, 2, 3...
- ``crop`` (optional): English UI texts whose combined area is cut out of the window
- ``steps`` (optional): English UI texts clicked in order; saves an animated
  ``<name>.gif`` instead of a PNG, built with ffmpeg. Steps change the UI state, so
  list them after the still shots of the same window, and never open a dialog.

UI texts match a button, check box, label, group box title or tab text, ignoring
``&`` and a trailing ``:``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
MARKER = "//-- DOCS_SCREENSHOTS_DONE --//"
IMAGE_DIR = ROOT / "docs/assets/screenshots/ui"
# Screenshots are shared by every docs language, so the UI is always captured in English.
UI_LANGUAGE = "en"
# Fixed capture size per window; ``None`` keeps the window's natural size.
WINDOW_SIZES = {
    "editor": (1600, 800),
    "animator_toolset": (420, 720),
    "animator_toolset_rig": (420, 720),
    "control_rig_manager": (720, 560),
    "humanik": (700, 420),
    "create_model_dialog": (420, 180),
    "translate_names_dialog": (560, 480),
    "texture_issue_dialog": (760, 340),
    "render_settings": None,
    "time_editor_clip": None,
    "time_editor_prompt": None,
    "rig_bake_dialog": None,
}

SHOTS = json.loads(Path(__file__).with_name("docs_shots.json").read_text(encoding="utf-8"))
MARK_COLOR = (229, 72, 77)
MARK_PADDING = 2
CROP_MARGIN = 16
BADGE_SIZE = 24
# Seconds each animation frame stays on screen: one per step, then the end state.
STEP_SECONDS = 1.5
END_SECONDS = 3.0


def _settle(seconds=0.5):
    """Let Qt run deferred layouts, timers and lazy tab loads before grabbing."""
    from mmd_tools.ui.qt_compat import QApplication

    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.02)


def _maya_window_widget(window_name):
    """Wrap a Maya cmds window as a Qt QWidget."""
    import maya.OpenMayaUI as mui
    from mmd_tools.ui.qt_compat import QWidget, wrapInstance

    ptr = mui.MQtUtil.findWindow(window_name)
    if not ptr:
        raise RuntimeError("Maya window not found: " + window_name)
    return wrapInstance(int(ptr), QWidget)


def _open_window(kind, *, root=None, windows=None):
    """Open a window the same way the MMD menu does and return its widget."""
    from maya import cmds
    from mmd_tools import plugin_main

    if kind == "editor":
        window = plugin_main.open_main_window(dockable=False)
    elif kind == "animator_toolset":
        window = plugin_main.open_animator_toolset(dockable=False)
    elif kind == "animator_toolset_rig":
        manager = (windows or {}).get("control_rig_manager") or plugin_main.open_control_rig_manager()
        _settle(0.5)
        manager.perform_action("setup")
        _settle(1.0)
        window = (windows or {}).get("animator_toolset") or plugin_main.open_animator_toolset(dockable=False)
        window.animation_presenter.refresh_for_scene_change()
        _settle(0.8)
    elif kind == "control_rig_manager":
        window = plugin_main.open_control_rig_manager()
    elif kind == "humanik":
        plugin_main._dispatch_humanik_action("open_humanik_editor")
        from mmd_tools.ui import humanik_window

        window = humanik_window._window
    elif kind == "create_model_dialog":
        from mmd_tools.core.model_template import list_model_templates
        from mmd_tools.ui.create_model_dialog import CreateModelDialog

        window = CreateModelDialog(list_model_templates())
        window.setModal(False)
        window.show()
    elif kind == "translate_names_dialog":
        from mmd_tools.tools.translate_names import NameTranslationDialog

        dialog = NameTranslationDialog(cmds_module=cmds)
        dialog.show()
        _settle(0.4)
        dialog.preview()
        window = dialog._dialog
        window._controller = dialog
    elif kind == "texture_issue_dialog":
        from mmd_tools.ui.texture_issue_dialog import TextureIssueDialog

        sample = [
            {
                "material_name": "face",
                "reason": "non_ascii_path",
                "original_path": "tex/顔.png",
                "current_path": "C:/models/sample/tex/顔.png",
                "resolvable": True,
            },
            {
                "material_name": "hair",
                "reason": "missing_file",
                "original_path": "tex/missing.png",
                "current_path": "C:/models/sample/tex/missing.png",
                "resolvable": False,
            },
        ]
        window = TextureIssueDialog(sample)
        window.setModal(False)
        window.show()
        window.table.selectRow(0)
    elif kind == "render_settings":
        from mmd_tools.converters.light_converter import (
            create_mmd_light_controller,
            ensure_mmd_light_shadow_attrs,
        )
        from mmd_tools.ui import render_settings

        lights = [
            n for n in (cmds.ls("*.mmd_light", objectsOnly=True, long=True) or [])
            if cmds.nodeType(n) == "transform" and cmds.getAttr(n + ".mmd_light")
        ]
        light = lights[0] if lights else create_mmd_light_controller()
        ensure_mmd_light_shadow_attrs(light)
        win_name = render_settings.show()
        _settle(0.4)
        window = _maya_window_widget(win_name)
    elif kind == "time_editor_clip":
        win_name = "mmdDocsTimeEditorClipWindow"
        if cmds.window(win_name, exists=True):
            cmds.deleteUI(win_name)
        cmds.window(win_name, title="Time Editor Clip", widthHeight=(400, 120), sizeable=False)
        form = cmds.formLayout()
        column = cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
        cmds.formLayout(form, edit=True, width=380, attachForm=[
            (column, side, 10) for side in ("top", "left", "right", "bottom")])
        cmds.text(label="VMD: sample_dance.vmd", align="left")
        cmds.optionMenu(label="Target")
        cmds.menuItem(label=(cmds.ls(root) or ["MMD_Model"])[0] if root else "MMD_Model")
        cmds.rowLayout(numberOfColumns=2)
        cmds.button(label="Import", width=90)
        cmds.button(label="Cancel", width=90)
        cmds.window(win_name, edit=True, resizeToFitChildren=True)
        cmds.showWindow(win_name)
        _settle(0.4)
        window = _maya_window_widget(win_name)
    elif kind == "time_editor_prompt":
        from mmd_tools.ui.presenters.list_presenter_helpers import tr_message as tr

        win_name = "mmdDocsTimeEditorPromptWindow"
        if cmds.window(win_name, exists=True):
            cmds.deleteUI(win_name)
        cmds.window(win_name, title=tr("clip_title"), widthHeight=(460, 160), sizeable=False)
        form = cmds.formLayout()
        column = cmds.columnLayout(adjustableColumn=True, rowSpacing=10)
        cmds.formLayout(form, edit=True, width=440, attachForm=[
            (column, side, 12) for side in ("top", "left", "right", "bottom")])
        cmds.text(label="facial_lip.vmd", align="left")
        cmds.optionMenu(label=tr("clip_target"))
        cmds.menuItem(label=(cmds.ls(root) or ["MMD_Model"])[0] if root else "MMD_Model")
        cmds.text(label=tr("clip_question"), align="left", wordWrap=True)
        cmds.checkBox(label=tr("clip_auto"))
        cmds.rowLayout(numberOfColumns=2)
        cmds.button(label=tr("clip_add"), width=200)
        cmds.button(label=tr("clip_cancel"), width=150)
        cmds.window(win_name, edit=True, resizeToFitChildren=True)
        cmds.showWindow(win_name)
        _settle(0.4)
        window = _maya_window_widget(win_name)
    elif kind == "rig_bake_dialog":
        from mmd_tools.ui.rig_bake_dialog import RigBakeDialog

        toolset = (windows or {}).get("animator_toolset") or plugin_main.open_animator_toolset(dockable=False)
        _settle(0.4)
        model_label = (cmds.ls(root) or ["MMD_Model"])[0] if root else "MMD_Model"
        all_limbs = ("left_arm", "right_arm", "left_leg", "right_leg")
        window = RigBakeDialog(
            toolset.animation_tab,
            [(model_label, root or "MMD_Model")],
            root or "MMD_Model",
            (0.0, 120.0),
            lambda _r: ("ATTACHED", {"to_ik": all_limbs, "to_fk": all_limbs}, True),
        )
        window.setModal(False)
        window.show()
    else:
        raise ValueError("unknown window: " + kind)
    if window is None:
        raise RuntimeError(kind + " did not open")
    size = WINDOW_SIZES.get(kind)
    if size and window.isWindow():
        window.resize(*size)
    elif size:
        # Docked panels are sized through their Maya workspaceControl.
        cmds.workspaceControl(window.WORKSPACE_CONTROL_NAME, edit=True,
                              resizeWidth=size[0], resizeHeight=size[1])
    return window


def _show_page(window, page):
    """Switch the MMD Editor or Animator Toolset to a named tab/sub-page."""
    if hasattr(window, "animation_tab") and hasattr(window.animation_tab, "picker_tabs"):
        mapping = {"body": 0, "finger": 1, "morph": 2, "display": 3}
        key = page.lower()
        window.animation_tab.picker_tabs.setCurrentIndex(mapping[key])
        if key == "display":
            tree = window.animation_tab.display_frame_tree
            for index in range(min(2, tree.topLevelItemCount())):
                tree.topLevelItem(index).setExpanded(True)
        return
    tab_name, _, category = page.partition("/")
    tab = next(tab for tab in window.tabs if type(tab).__name__ == tab_name)
    window.tab_widget.setCurrentIndex(window.tab_widget.indexOf(tab))
    if category:
        stack = getattr(tab, "import_category_stack", None) or getattr(tab, "category_stack", None)
        if stack is None:
            raise LookupError("category stack not found on " + tab_name)
        stack.set_current_category(category)
    # Select the first list row so the detail pane shows real model data.
    from mmd_tools.ui.qt_compat import QListWidget

    for view in tab.findChildren(QListWidget):
        if view.isVisible() and view.count() and view.currentRow() < 0:
            view.setCurrentRow(0)
            break


def _scroll_to(window, text):
    """Scroll the enclosing QScrollArea so the widget showing ``text`` is fully visible."""
    from mmd_tools.ui.qt_compat import QScrollArea

    widget = _find(window, text)[0]
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QScrollArea):
            parent.ensureWidgetVisible(widget, 20, 40)
            return
        parent = parent.parentWidget()


def _clean(text):
    return text.replace("&", "").strip().rstrip(":").strip()


def _find(window, text, hug=True):
    """Return ``(widget, tab_index, rect)`` for the first visible widget showing ``text``.

    ``tab_index`` is set when ``text`` is a tab of a QTabBar; ``rect`` is in window space.
    With ``hug``, ``rect`` shrinks to the text of stretched check boxes and labels.
    """
    from mmd_tools.ui.qt_compat import QtCore, QWidget

    for widget in window.findChildren(QWidget):
        if not widget.isVisible():
            continue
        if hasattr(widget, "tabRect"):  # QTabBar (not QTabWidget): match a single tab
            for index in range(widget.count()):
                if _clean(widget.tabText(index)) == text:
                    rect = widget.tabRect(index)
                    return widget, index, QtCore.QRect(widget.mapTo(window, rect.topLeft()), rect.size())
            continue
        if hasattr(widget, "isReadOnly"):  # skip editable fields whose value may match
            continue
        title = widget.title() if hasattr(widget, "title") else None
        label = widget.text() if hasattr(widget, "text") else None
        if any(isinstance(value, str) and _clean(value) == text for value in (title, label)):
            size = widget.size()
            # Check boxes and labels draw their text on the left, so hug it when stretched.
            # Push buttons (isFlat) centre their text and group boxes (title) span their contents.
            if hug and not isinstance(title, str) and not hasattr(widget, "isFlat"):
                size.setWidth(min(size.width(), widget.sizeHint().width()))
            return widget, None, QtCore.QRect(widget.mapTo(window, QtCore.QPoint(0, 0)), size)
    raise LookupError("UI text not found: " + text)


def _crop_area(window, crop, skip_missing=False):
    """Return the window-space area that holds every ``crop`` text, or None.

    With ``skip_missing``, texts not shown yet (revealed by a later step) are ignored.
    """
    rects = []
    for text in crop or []:
        try:
            rects.append(_find(window, text, hug=False)[2])
        except LookupError:
            if not skip_missing:
                raise
    if not rects:
        return None
    area = rects[0]
    for rect in rects[1:]:
        area = area.united(rect)
    margin_area = area.adjusted(-CROP_MARGIN - BADGE_SIZE, -CROP_MARGIN, CROP_MARGIN, CROP_MARGIN)
    # Inside an editor tab, keep the margin from slicing into the tab bar above.
    page = window.tab_widget.currentWidget() if hasattr(window, "tab_widget") else None
    if page is not None:
        from mmd_tools.ui.qt_compat import QtCore

        page_rect = QtCore.QRect(page.mapTo(window, QtCore.QPoint(0, 0)), page.size())
        if page_rect.contains(area):
            return margin_area.intersected(page_rect)
    return margin_area


def _click(window, text):
    """Press a button or check box, or switch to a tab, as a user would."""
    widget, tab_index, _rect = _find(window, text)
    if tab_index is not None:
        widget.setCurrentIndex(tab_index)
    else:
        widget.click()


def _annotate(window, pixmap, marks, area):
    """Draw numbered outlines for ``marks`` and cut out ``area`` (see ``_crop_area``)."""
    from mmd_tools.ui.qt_compat import QColor, QFont, QPainter, QPen, Qt, QtCore

    if marks:
        color = QColor(*MARK_COLOR)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        font = QFont()
        font.setBold(True)
        font.setPixelSize(BADGE_SIZE * 3 // 5)
        painter.setFont(font)
        for number, text in enumerate(marks, 1):
            rect = _find(window, text)[2].adjusted(-MARK_PADDING, -MARK_PADDING, MARK_PADDING, MARK_PADDING)
            painter.setPen(QPen(color, 3))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect, 6, 6)
            if len(marks) == 1:  # a lone outline needs no number
                continue
            # Badge on the left edge, kept inside the image.
            half = BADGE_SIZE // 2
            x = max(0, rect.left() - BADGE_SIZE - 4)
            y = max(0, rect.center().y() - half)
            badge = QtCore.QRect(x, y, BADGE_SIZE, BADGE_SIZE)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(badge)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(badge, Qt.AlignCenter, str(number))
        painter.end()
    if area is None:
        return pixmap
    scale = pixmap.devicePixelRatio()
    area = QtCore.QRect(area.topLeft() * scale, area.size() * scale)
    return pixmap.copy(area.intersected(pixmap.rect()))


def _capture_steps(window, shot, output):
    """Save one frame per step (target outlined) plus the end state; return the paths.

    Steps only click, so they must not open modal dialogs. Clicks may reveal or move
    parts, so every frame is cut with the union of the crop area over all frames.
    """
    folder = output / "frames" / shot["name"]
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.png"):
        old.unlink()
    grabs, area = [], None
    for text in shot["steps"] + [None]:
        grabs.append(_annotate(window, window.grab(), [text] if text else None, None))
        frame_area = _crop_area(window, shot.get("crop"), skip_missing=True)
        if frame_area is not None:
            area = frame_area if area is None else area.united(frame_area)
        if text:
            _click(window, text)
            _settle()
    frames = []
    for index, pixmap in enumerate(grabs):
        pixmap = _annotate(window, pixmap, None, area)
        path = folder / "{:02d}.png".format(index)
        if pixmap.isNull() or not pixmap.save(str(path)):
            raise RuntimeError("grab/save failed")
        frames.append(str(path))
    return frames


def run_capture(config_path):
    """Import the model, open each window and save one PNG per SHOTS entry."""
    from maya import cmds

    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    output = Path(config["out"])
    report = {"status": "fail", "model": config["model"], "shots": {}, "errors": []}
    try:
        report["maya"] = cmds.about(version=True)
        cmds.loadPlugin(str(ROOT / "mmd_tools/plugin_main.py"), quiet=True)
        from mmd_tools.core import settings_keys
        from mmd_tools.io.mmd_importer import import_mmd_file
        from mmd_tools.services.settings_service import SettingsService
        from mmd_tools.ui.translations.translator import UITranslator

        SettingsService().set(settings_keys.UI_GENERAL_LANGUAGE, UI_LANGUAGE)
        UITranslator.instance().set_language(UI_LANGUAGE)
        cmds.file(new=True, force=True)
        root = import_mmd_file(config["model"], scale=1.0)
        cmds.select(root, replace=True)

        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        only = set(config.get("only") or [])
        shots = [shot for shot in SHOTS if not only or shot["name"] in only]
        windows = {}
        for shot in shots:
            name, kind = shot["name"], shot["window"]
            path = IMAGE_DIR / (name + ".png")
            try:
                if shot.get("model"):
                    cmds.file(new=True, force=True)
                    root = import_mmd_file(str((ROOT / shot["model"]).resolve()), scale=1.0)
                    cmds.select(root, replace=True)
                    for open_win in windows.values():
                        if hasattr(open_win, "app_state"):
                            open_win.app_state.refresh_model_list()
                            open_win.app_state.set_current_model(root)
                        if hasattr(open_win, "animation_presenter"):
                            open_win.animation_presenter.refresh_for_scene_change()
                    _settle(0.8)
                if kind not in windows:
                    windows[kind] = _open_window(kind, root=root, windows=windows)
                    _settle(1.0)
                window = windows[kind]
                if shot.get("page"):
                    _show_page(window, shot["page"])
                    _settle(0.3)
                for text in shot.get("click_before") or []:
                    _click(window, text)
                    _settle(0.4)
                    # Select the first list row in newly opened sub-tabs (e.g. Physics Joints).
                    from mmd_tools.ui.qt_compat import QListWidget

                    for view in window.findChildren(QListWidget):
                        if view.isVisible() and view.count() and view.currentRow() < 0:
                            view.setCurrentRow(0)
                if shot.get("mode") and hasattr(window, "mode"):
                    idx = window.mode.findData(shot["mode"])
                    if idx < 0:
                        raise LookupError("mode not found: " + shot["mode"])
                    window.mode.setCurrentIndex(idx)
                    _settle(0.3)
                if shot.get("scroll_to"):
                    _scroll_to(window, shot["scroll_to"])
                    _settle(0.3)
                _settle()
                if hasattr(window, "status_bar"):
                    window.status_bar.clearMessage()
                if shot.get("steps"):
                    report["shots"][name] = {"pass": True, "frames": _capture_steps(window, shot, output)}
                    continue
                pixmap = _annotate(window, window.grab(), shot.get("marks"), _crop_area(window, shot.get("crop")))
                if pixmap.isNull() or not pixmap.save(str(path)):
                    raise RuntimeError("grab/save failed")
                report["shots"][name] = {"pass": True, "size": [pixmap.width(), pixmap.height()]}
            except Exception:
                report["shots"][name] = {"pass": False, "error": traceback.format_exc()}
        failed = [name for name, shot in report["shots"].items() if not shot["pass"]]
        report["status"] = "pass" if not failed else "partial"
        report["failed"] = failed
    except Exception:
        report["errors"].append(traceback.format_exc())
    finally:
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (output / "run.log").write_text(json.dumps(report, ensure_ascii=False) + "\n" + MARKER + "\n", encoding="utf-8")


def _write_gif(frames, path):
    """Join step frames into a looping GIF with ffmpeg (mayapy has no image library)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to build animated shots; install it and retry")
    listing = Path(frames[0]).with_name("frames.txt")
    lines = []
    for index, frame in enumerate(frames):
        seconds = END_SECONDS if index == len(frames) - 1 else STEP_SECONDS
        lines += ["file '{}'".format(Path(frame).as_posix()), "duration {}".format(seconds)]
    lines.append("file '{}'".format(Path(frames[-1]).as_posix()))  # concat ignores the last duration otherwise
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([
        ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
        "-vf", "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=none",
        "-loop", "0", str(path),
    ], check=True)


def main():
    """Use the shared background launcher and its normal-exit gate."""
    from tests.viewport.maya_e2e_harness import run_maya_e2e

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maya", default="2024")
    parser.add_argument("--port", type=int, default=7746)
    parser.add_argument("--model", default=str(ROOT / "tests/data/mmt_test_model.pmx"))
    parser.add_argument("--out", default=str(ROOT / "build/reports/docs-screenshots"))
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--only", action="append", default=[], help="Capture only the named shot(s), comma-separated or repeated.")
    args = parser.parse_args()
    output = Path(args.out).resolve()
    output.mkdir(parents=True, exist_ok=True)
    only = [name.strip() for item in args.only for name in item.split(",") if name.strip()]
    config = output / "config.json"
    config.write_text(
        json.dumps({"model": str(Path(args.model).resolve()), "out": str(output), "only": only}, ensure_ascii=False),
        encoding="utf-8",
    )
    command = "import sys\nsys.path.insert(0, {!r})\nfrom tools.maya_gui.docs_screenshots import run_capture\nrun_capture({!r})".format(str(ROOT), str(config))
    report = run_maya_e2e(
        project_root=ROOT, version=args.maya, out_dir=output, port=args.port,
        timeout=args.timeout, log_path=output / "run.log", report_path=output / "report.json",
        command=command, marker=MARKER, send_label="docs-screenshots",
        stale_paths=[output / "run.log", output / "report.json"],
        env_overrides={"MAYA_SKIP_USERSETUP_PY": "1"},
    )
    for name, shot in report.get("shots", {}).items():
        if shot.get("frames"):
            try:
                _write_gif(shot["frames"], IMAGE_DIR / (name + ".gif"))
            except Exception as error:
                shot.update({"pass": False, "error": str(error)})
                report["status"] = "partial"
                report.setdefault("failed", []).append(name)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

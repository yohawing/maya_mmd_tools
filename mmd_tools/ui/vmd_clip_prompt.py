"""Interactive VMD routing. Scripted imports retain the backend ownership guard."""
from pathlib import Path

from maya import cmds

from ..core import mmd_time_editor as editor
from ..core.vmd_data import VmdData
from ..services.scene_model_service import SceneModelService
from .presenters.list_presenter_helpers import tr_message as tr

_AUTO = "mmdToolsAutoClipSingleTarget"


def _choose(targets, current, filename):
    selected = [current]
    remember = False

    def build():
        form = cmds.setParent(query=True)
        column = cmds.columnLayout(adjustableColumn=True, rowSpacing=10)
        cmds.formLayout(form, edit=True, width=440, attachForm=[
            (column, side, 12) for side in ("top", "left", "right", "bottom")])
        cmds.text(label=filename, align="left")
        menu = cmds.optionMenu(label=tr("clip_target"))
        for root in targets:
            cmds.menuItem(label=(cmds.ls(root) or [root])[0] if root else "MMD Camera")
        message = cmds.text(label="", align="left", wordWrap=True)
        def toggle(value):
            nonlocal remember
            remember = value

        auto = cmds.checkBox(label=tr("clip_auto"), visible=len(targets) == 1, changeCommand=toggle)
        cmds.rowLayout(numberOfColumns=2)
        ok = cmds.button(width=200, command=lambda *_: cmds.layoutDialog(dismiss="ok"))
        cmds.button(label=tr("clip_cancel"), width=150, command=lambda *_: cmds.layoutDialog(dismiss="cancel"))

        def refresh(*_):
            root = targets[cmds.optionMenu(menu, query=True, select=True) - 1]
            selected[0] = root
            clip = editor.is_time_editor_driven(root)
            reason = editor.clip_import_blocker(root) if clip else None
            cmds.text(message, edit=True, label=reason or tr("clip_question" if clip else "clip_direct"))
            cmds.button(ok, edit=True, label=tr("clip_add" if clip else "clip_normal"), enable=not reason)
            cmds.checkBox(auto, edit=True, enable=clip and not reason)

        cmds.optionMenu(menu, edit=True, select=targets.index(current) + 1, changeCommand=refresh)
        refresh()

    accepted = cmds.layoutDialog(ui=build, title=tr("clip_title")) == "ok"
    return accepted, selected[0], remember


def route_vmd(path, options):
    """Return normal, clip or cancel. Only interactive callers opt into this route."""
    if not cmds.ls(type="timeEditorInterpolator"):
        return "normal"
    root = options.get("target_model")
    data = VmdData().parse_file(str(path))
    if data.bone_frames or data.morph_frames:
        targets = list(SceneModelService(cmds_module=cmds).list_mmd_models())
        if not any(editor.is_time_editor_driven(t) for t in targets):
            return "normal"
        if root:
            names = cmds.ls(root, long=True) or []
            if len(names) != 1 or names[0] not in targets:
                return "normal"
            root = names[0]
        elif len(targets) > 1:
            root = targets[0]
        else:
            return "normal"
    elif data.camera_frames and options.get("import_camera_animation", True) and editor.is_time_editor_driven(None):
        root, targets = None, [None]
    else:
        return "normal"

    remember = False
    if len(targets) > 1 or not (cmds.optionVar(exists=_AUTO) and cmds.optionVar(query=_AUTO)):
        accepted, root, remember = _choose(targets, root, Path(path).name)
        if not accepted:
            return "cancel"
    if root:
        if root != options.get("target_model"):
            options.pop("pmx_path", None)
        options.update(target_model=root, scene_animation_only=False)
    if not editor.is_time_editor_driven(root):
        return "normal"
    editor.import_vmd_clip(root, data, str(path), options)
    if remember:
        cmds.optionVar(intValue=(_AUTO, 1))
    return "clip"

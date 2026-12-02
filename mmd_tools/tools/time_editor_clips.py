"""Time Editor commands for the MMD Tools menu."""
import os

from mmd_tools.core.logger import get_logger

MENU_LABEL = "Time Editor"
MENU_ITEM_ID = "MMDTimeEditorMenu"
logger = get_logger(__name__)


CAMERA_LABEL = "MMD Camera"


def _choose_model(cmds, targets, default, info, action, blocker):
    """Ask which model (or the MMD camera, ``None``) gets the clip, warning when it cannot take one.

    Returns ``(True, target)`` for the chosen target, or ``(False, None)`` when the user cancels.
    """
    labels = [CAMERA_LABEL if target is None else (cmds.ls(target) or [target])[0] for target in targets]
    chosen = {"target": default}

    def build():
        form = cmds.setParent(query=True)
        column = cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
        cmds.formLayout(form, edit=True, width=380, attachForm=[
            (column, side, 10) for side in ("top", "left", "right", "bottom")])
        cmds.text(label=info, align="left")
        menu = cmds.optionMenu(label="Target")
        for label in labels:
            cmds.menuItem(label=label)
        warning = cmds.text(label="", align="left", wordWrap=True, backgroundColor=(0.55, 0.35, 0.1))
        cmds.rowLayout(numberOfColumns=2)
        ok = cmds.button(label=action, width=90, command=lambda *_: cmds.layoutDialog(dismiss="ok"))
        cmds.button(label="Cancel", width=90, command=lambda *_: cmds.layoutDialog(dismiss="cancel"))

        def refresh(*_):
            chosen["target"] = targets[cmds.optionMenu(menu, query=True, select=True) - 1]
            message = blocker(chosen["target"])
            cmds.text(warning, edit=True, label=message or "", visible=bool(message))
            cmds.button(ok, edit=True, enable=not message)

        cmds.optionMenu(menu, edit=True, select=targets.index(default) + 1, changeCommand=refresh)
        refresh()

    if cmds.layoutDialog(ui=build, title="Time Editor Clip") != "ok":
        return False, None
    return True, chosen["target"]


def _ask_target(cmds, info, action, with_camera):
    """Let the user pick the clip target; the selected model is the default."""
    from mmd_tools.core import mmd_time_editor
    from mmd_tools.services.scene_model_service import SceneModelService

    service = SceneModelService(cmds_module=cmds)
    targets = list(service.list_mmd_models())
    selected = service.resolve_model_from_selection(targets)
    if with_camera and cmds.ls("*.mmd_camera", objectsOnly=True):
        targets.append(None)
    if not targets:
        cmds.warning("Could not create Time Editor clip: the scene has no MMD model"
                     + (" or MMD camera" if with_camera else ""))
        return False, None
    if selected:
        default = selected
    elif None in targets and not cmds.ls(selection=True):
        default = None
    else:
        default = targets[0]
    return _choose_model(cmds, targets, default, info, action, mmd_time_editor.clip_import_blocker)


def _run(cmds, import_file):
    from maya.api import OpenMaya as om
    from mmd_tools.core import mmd_time_editor
    from mmd_tools.core.vmd_data import VmdData
    from mmd_tools.services.settings_service import SettingsService

    try:
        if import_file:
            paths = cmds.fileDialog2(fileMode=1, fileFilter="VMD motion (*.vmd)", caption="Import VMD as Clip")
            if not paths:
                return None
            path = paths[0]
            vmd_data = VmdData().parse_file(path)
            root = None
            if vmd_data.bone_frames or vmd_data.morph_frames:
                # A camera-only VMD always goes to the MMD camera; a model VMD asks which model.
                proceed, root = _ask_target(cmds, "VMD: " + os.path.basename(path), "Import", False)
                if not proceed:
                    return None
            options = SettingsService().build_vmd_import_options(root)
            result = mmd_time_editor.import_vmd_clip(root, vmd_data, path, options)
        else:
            proceed, root = _ask_target(cmds, "Move the target's scene animation into a clip", "Convert", True)
            if not proceed:
                return None
            result = mmd_time_editor.convert_scene_animation_to_clip(root)
        om.MGlobal.displayInfo("Time Editor clip added: " + result["clip"])
        return result
    except ValueError as exc:
        # Expected user-facing problems (nothing to convert, blocked model): no traceback.
        cmds.warning("Could not create Time Editor clip: " + str(exc))
    except Exception as exc:
        logger.error("Could not create Time Editor clip", exc_info=True)
        cmds.warning("Could not create Time Editor clip: " + str(exc))
    return None


def install_menu_item(parent, *, cmds_module, on_applied=None):
    """Install both clip commands under Tools and return their submenu."""
    menu = cmds_module.menuItem(MENU_ITEM_ID, parent=parent, label=MENU_LABEL, subMenu=True)
    cmds_module.menuItem(parent=menu, label="Import VMD as Clip...", command=lambda *_: _run(cmds_module, True))
    cmds_module.menuItem(parent=menu, label="Convert Animation to Clip", command=lambda *_: _run(cmds_module, False))
    return MENU_ITEM_ID

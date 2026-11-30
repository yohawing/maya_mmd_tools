"""Time Editor commands for the MMD Tools menu."""
import os

from mmd_tools.core.logger import get_logger

MENU_LABEL = "Time Editor"
MENU_ITEM_ID = "MMDTimeEditorMenu"
logger = get_logger(__name__)


def _choose_model(cmds, models, default, vmd_path, blocker):
    """Ask which model gets the clip, warning when it cannot take one.

    Returns the chosen model root, or None when the user cancels.
    """
    labels = [(cmds.ls(model) or [model])[0] for model in models]
    chosen = {"root": default}

    def build():
        form = cmds.setParent(query=True)
        column = cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
        cmds.formLayout(form, edit=True, width=380, attachForm=[
            (column, side, 10) for side in ("top", "left", "right", "bottom")])
        cmds.text(label="VMD: " + os.path.basename(vmd_path), align="left")
        menu = cmds.optionMenu(label="Model")
        for label in labels:
            cmds.menuItem(label=label)
        warning = cmds.text(label="", align="left", wordWrap=True, backgroundColor=(0.55, 0.35, 0.1))
        cmds.rowLayout(numberOfColumns=2)
        ok = cmds.button(label="Import", width=90, command=lambda *_: cmds.layoutDialog(dismiss="import"))
        cmds.button(label="Cancel", width=90, command=lambda *_: cmds.layoutDialog(dismiss="cancel"))

        def refresh(*_):
            chosen["root"] = models[cmds.optionMenu(menu, query=True, select=True) - 1]
            message = blocker(chosen["root"])
            cmds.text(warning, edit=True, label=message or "", visible=bool(message))
            cmds.button(ok, edit=True, enable=not message)

        cmds.optionMenu(menu, edit=True, select=models.index(default) + 1, changeCommand=refresh)
        refresh()

    if cmds.layoutDialog(ui=build, title="Import VMD as Clip") != "import":
        return None
    return chosen["root"]


def _target_for_vmd(cmds, vmd_data, path):
    """Return (proceed, root): the model a model VMD goes to, or None for a camera VMD."""
    from mmd_tools.core import mmd_time_editor
    from mmd_tools.services.scene_model_service import SceneModelService

    if not (vmd_data.bone_frames or vmd_data.morph_frames):
        return True, None
    service = SceneModelService(cmds_module=cmds)
    models = service.list_mmd_models()
    if not models:
        cmds.warning("Could not create Time Editor clip: this VMD has model motion, but the scene has no MMD model")
        return False, None
    default = service.resolve_model_from_selection(models)
    root = _choose_model(cmds, models, default if default in models else models[0], path,
                         mmd_time_editor.clip_import_blocker)
    return root is not None, root


def _run(cmds, import_file):
    from maya.api import OpenMaya as om
    from mmd_tools.core import mmd_time_editor
    from mmd_tools.core.vmd_data import VmdData
    from mmd_tools.services.scene_model_service import SceneModelService
    from mmd_tools.services.settings_service import SettingsService

    try:
        if import_file:
            paths = cmds.fileDialog2(fileMode=1, fileFilter="VMD motion (*.vmd)", caption="Import VMD as Clip")
            if not paths:
                return None
            path = paths[0]
            vmd_data = VmdData().parse_file(path)
            proceed, root = _target_for_vmd(cmds, vmd_data, path)
            if not proceed:
                return None
            options = SettingsService().build_vmd_import_options(root)
            result = mmd_time_editor.import_vmd_clip(root, vmd_data, path, options)
        else:
            root = SceneModelService(cmds_module=cmds).resolve_model_from_selection()
            if root is None and cmds.ls(selection=True):
                # Only an empty selection means the MMD camera; never guess past an ambiguous one.
                cmds.warning("Select one MMD model, or clear the selection to use the MMD camera")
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

"""Time Editor commands for the MMD Tools menu."""
from mmd_tools.core.logger import get_logger

MENU_LABEL = "Time Editor"
MENU_ITEM_ID = "MMDTimeEditorMenu"
logger = get_logger(__name__)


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
                return
        root = SceneModelService(cmds_module=cmds).resolve_model_from_selection()
        if root is None and cmds.ls(selection=True):
            # Only an empty selection means the MMD camera; never guess past an ambiguous one.
            cmds.warning("Select one MMD model, or clear the selection to use the MMD camera")
            return None
        if import_file:
            path = paths[0]
            options = SettingsService().build_vmd_import_options(root)
            result = mmd_time_editor.import_vmd_clip(root, VmdData().parse_file(path), path, options)
        else:
            result = mmd_time_editor.convert_scene_animation_to_clip(root)
        om.MGlobal.displayInfo("Time Editor clip added: " + result["clip"])
        return result
    except ValueError as exc:
        # Expected user-facing problems (nothing to convert, wrong selection): no traceback.
        cmds.warning("Could not create Time Editor clip: " + str(exc))
    except Exception as exc:
        logger.error("Could not create Time Editor clip", exc_info=True)
        cmds.warning("Could not create Time Editor clip: " + str(exc))


def install_menu_item(parent, *, cmds_module, on_applied=None):
    """Install both clip commands under Tools and return their submenu."""
    menu = cmds_module.menuItem(MENU_ITEM_ID, parent=parent, label=MENU_LABEL, subMenu=True)
    cmds_module.menuItem(parent=menu, label="Import VMD as Clip...", command=lambda *_: _run(cmds_module, True))
    cmds_module.menuItem(parent=menu, label="Convert Animation to Clip", command=lambda *_: _run(cmds_module, False))
    return MENU_ITEM_ID

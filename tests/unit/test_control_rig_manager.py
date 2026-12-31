"""Pure contracts for the UUID-authoritative Control Rig Manager surface."""

import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from tests.common.maya_stub import install_headless_ui_stubs

install_headless_ui_stubs()

# AnimatorToolsetWindow imports the legacy ``maya.OpenMayaUI`` module rather
# than the API 2.0 namespace covered by the shared headless stub.
maya_open_maya_ui = ModuleType("maya.OpenMayaUI")
maya_open_maya_ui.MQtUtil = MagicMock()
sys.modules["maya.OpenMayaUI"] = maya_open_maya_ui
import maya  # noqa: E402

maya.OpenMayaUI = maya_open_maya_ui

from mmd_tools.ui.control_rig_manager import ControlRigManagerWindow, perform_arm_ik_action  # noqa: E402
from mmd_tools.ui.animator_toolset_window import AnimatorToolsetWindow  # noqa: E402


class _Combo:
    def __init__(self, uuid="model-uuid"):
        self.uuid = uuid

    def currentIndex(self):
        return 0

    def itemData(self, _index, _role):
        return self.uuid


def _manager(*, uuid="model-uuid", root="|character|MMDModel"):
    manager = ControlRigManagerWindow.__new__(ControlRigManagerWindow)
    manager.character_combo = _Combo(uuid)
    manager._model_records = [{"root": root, "uuid": uuid, "label": "Character"}]
    manager._cmds = MagicMock()
    manager._cmds.ls.side_effect = lambda value, **_kwargs: [root] if value == uuid else [uuid]
    manager.message_label = MagicMock()
    manager._status_callback = None
    manager.state_changed = MagicMock()
    manager._set_status = MagicMock()
    manager.refresh = MagicMock()
    return manager


def test_selected_root_is_resolved_from_combo_uuid_not_display_name():
    manager = _manager()

    assert manager.selected_uuid() == "model-uuid"
    assert manager.selected_model_root() == "|character|MMDModel"
    manager._cmds.ls.assert_called_once_with("model-uuid", long=True)


def test_rig_state_enables_only_applicable_actions():
    manager = _manager()
    manager.action_buttons = {name: MagicMock() for name, _ in manager._ACTION_LABELS}
    manager._refresh_secondary_status = MagicMock()
    for state, enabled in (
        (None, {"setup"}),
        ("ATTACHED", {"delete"}),
        ("EDIT", {"restore", "delete"}),
        ("BAKED", {"restore", "delete"}),
    ):
        with patch("mmd_tools.core.mmd_control_rig_builder.read_mmd_control_rig_metadata",
                   return_value={"state": state} if state else None):
            manager._sync_selected_state()
        for action, button in manager.action_buttons.items():
            button.setEnabled.assert_called_with(action in enabled)


def test_refresh_is_read_only_and_does_not_call_lifecycle_core(monkeypatch):
    manager = _manager()
    manager._scene_model_service = MagicMock()
    manager._scene_model_service.list_model_roots.return_value = ["|character|MMDModel"]
    manager._scene_model_service.get_model_display_name.return_value = "Character"
    manager.character_combo = MagicMock()
    manager.character_combo.currentIndex.return_value = -1
    manager._sync_selected_state = MagicMock()
    del manager.refresh

    with patch("mmd_tools.core.mmd_control_rig_builder.build_mmd_control_rig") as build, patch(
        "mmd_tools.core.mmd_control_rig_motion.activate_mmd_control_rig"
    ) as enter, patch("mmd_tools.core.mmd_control_rig_motion.bake_mmd_control_rig") as bake, patch(
        "mmd_tools.core.mmd_control_rig_motion.restore_mmd_control_rig_attached"
    ) as restore, patch("mmd_tools.core.mmd_control_rig_builder.remove_mmd_control_rig") as remove:
        manager.refresh()

    manager._scene_model_service.list_model_roots.assert_called_once_with()
    build.assert_not_called()
    enter.assert_not_called()
    bake.assert_not_called()
    restore.assert_not_called()
    remove.assert_not_called()


def test_action_dispatch_uses_selected_uuid_root_and_core_transaction():
    manager = _manager()
    metadata = {"state": "EDIT", "owner": "CONTROL_OWNED"}
    with patch("mmd_tools.core.mmd_control_rig_builder.build_mmd_control_rig") as build, patch(
        "mmd_tools.core.mmd_control_rig_motion.activate_mmd_control_rig",
        return_value=metadata,
    ) as enter:
        manager.perform_action("setup")

    build.assert_called_once_with("|character|MMDModel")
    enter.assert_called_once_with("|character|MMDModel")
    manager._set_status.assert_called_once()
    manager.state_changed.emit.assert_called_once_with("|character|MMDModel", "setup")


def test_delete_restores_mmd_graph_before_removing_control_rig():
    manager = _manager()
    with patch(
        "mmd_tools.core.mmd_control_rig_motion.restore_and_remove_mmd_control_rig",
        return_value=True,
    ) as restore_and_remove, patch("mmd_tools.core.mmd_time_editor.is_time_editor_driven", return_value=False):
        manager.perform_action("delete")

    restore_and_remove.assert_called_once_with("|character|MMDModel")
    manager.state_changed.emit.assert_called_once_with("|character|MMDModel", "delete")


def test_clip_driven_model_refuses_actions_that_drop_clip_motion():
    for action, core in (("restore", "restore_mmd_control_rig_attached"),
                         ("delete", "restore_and_remove_mmd_control_rig")):
        manager = _manager()
        with patch(f"mmd_tools.core.mmd_control_rig_motion.{core}") as call, patch(
            "mmd_tools.core.mmd_time_editor.is_time_editor_driven", return_value=True
        ):
            manager.perform_action(action)
        call.assert_not_called()
        error = manager._set_status.call_args.kwargs["error"]
        assert "Time Editor clips" in str(error)


def test_setup_is_refused_while_humanik_drives_the_model():
    manager = _manager()
    with patch("mmd_tools.core.mmd_control_rig_builder.build_mmd_control_rig") as build, patch(
        "mmd_tools.core.humanik_retarget.describe_humanik_import_lock",
        return_value=SimpleNamespace(blocked="control_rig"),
    ):
        manager.perform_action("setup")
    build.assert_not_called()
    assert manager._set_status.call_args.kwargs["error"].reason_code == "rig_humanik"


def test_show_manager_reuses_one_modeless_instance(monkeypatch):
    monkeypatch.setattr(ControlRigManagerWindow, "__init__", lambda self, **_kwargs: None)
    for method in ("refresh", "show", "raise_", "activateWindow"):
        monkeypatch.setattr(
            ControlRigManagerWindow,
            method,
            lambda self: None,
            raising=False,
        )
    ControlRigManagerWindow._instance = None

    assert ControlRigManagerWindow.show_manager() is not None
    instance = ControlRigManagerWindow._instance
    assert ControlRigManagerWindow.show_manager() is instance
    ControlRigManagerWindow._instance = None


def test_status_message_stays_inside_the_manager():
    manager = ControlRigManagerWindow.__new__(ControlRigManagerWindow)
    manager._translator = MagicMock()
    manager._translator.translate.return_value = "operation complete"
    manager.message_label = MagicMock()

    manager._set_status("status_transition")

    manager.message_label.setText.assert_called_once_with("operation complete")


class BakeStatusTests(TestCase):
    def test_bake_status_only_reaches_the_selected_model(self):
        manager = _manager()
        manager._cmds.ls.side_effect = lambda root, **kwargs: [root + "-uuid"]
        manager.show_bake_status("other", "other hair")
        manager.message_label.setText.assert_not_called()
        manager.show_bake_status("model", "hair IK")
        manager.message_label.setText.assert_called_once_with("hair IK")


def test_manager_has_no_internal_metadata_or_diagnostics_surface():
    actions = {action for action, _label in ControlRigManagerWindow._ACTION_LABELS}
    assert actions == {"setup", "restore", "delete"}


def test_manager_language_change_rebuilds_model_labels():
    manager = _manager()

    manager.refresh_for_language_change()

    manager.refresh.assert_called_once_with()


def test_animator_language_change_rebuilds_presenter_names():
    window = AnimatorToolsetWindow.__new__(AnimatorToolsetWindow)
    window._cleanup_done = False
    window.animation_presenter = MagicMock()

    AnimatorToolsetWindow.refresh_for_language_change(window)

    window.animation_presenter.refresh_for_name_change.assert_called_once_with()



def test_animator_cleanup_detaches_manager_callbacks_before_presenter_teardown():
    manager = MagicMock()
    state_callback = MagicMock()
    window = AnimatorToolsetWindow.__new__(AnimatorToolsetWindow)
    window._cleanup_done = False
    window._control_rig_manager = manager
    window._control_rig_state_callback = state_callback
    window._control_rig_manager_connected = True
    window._save_window_size = MagicMock()
    window.animation_presenter = MagicMock()

    AnimatorToolsetWindow._cleanup(window)

    manager.state_changed.disconnect.assert_called_once_with(state_callback)
    window.animation_presenter.disconnect_signals.assert_called_once_with()
    assert window._control_rig_manager is None
    assert window._control_rig_state_callback is None
    assert window._control_rig_manager_connected is False


def test_secondary_status_is_query_only_and_reflects_physics_authority():
    manager = _manager()
    manager.isVisible = lambda: True
    manager.secondary_buttons = {key: MagicMock() for key in ("build", "remove")}
    manager.secondary_status = MagicMock()
    manager._translator = MagicMock()
    core = MagicMock()
    core.inspect_physics_controls.return_value = {"exists": True, "physics_enabled": True, "groups": []}
    with patch("mmd_tools.core.physics_controls", core, create=True):
        manager._refresh_secondary_status()
    manager.secondary_status.setChecked.assert_called_once_with(True)
    manager.secondary_buttons["build"].setEnabled.assert_called_once_with(False)
    manager.secondary_buttons["remove"].setEnabled.assert_called_once_with(True)
    core.inspect_physics_controls.return_value["physics_enabled"] = False
    with patch("mmd_tools.core.physics_controls", core, create=True):
        manager._refresh_secondary_status()
    manager.secondary_buttons["remove"].setEnabled.assert_called_with(True)
    core.build_physics_controls.assert_not_called()
    core.bake_physics_controls.assert_not_called()
    manager._cmds.setAttr.assert_not_called()


def test_secondary_inspection_failure_disables_mutations():
    manager = _manager()
    manager.isVisible = lambda: True
    manager.secondary_buttons = {key: MagicMock() for key in ("build", "remove")}
    manager.secondary_status = MagicMock()
    core = MagicMock()
    core.inspect_physics_controls.side_effect = ValueError("Missing physics world")
    with patch("mmd_tools.core.physics_controls", core, create=True):
        manager._refresh_secondary_status()
    for button in manager.secondary_buttons.values():
        button.setEnabled.assert_called_once_with(False)
    manager._set_status.assert_called_once()


def test_secondary_group_label_and_visibility_do_not_edit_collision_settings():
    manager = _manager()
    core = MagicMock()
    with patch("mmd_tools.core.physics_controls", core, create=True):
        manager._edit_secondary_group("|character|MMDModel", 3, label="Hair")
        manager._edit_secondary_group("|character|MMDModel", 3, visible=False)
    core.rename_group.assert_called_once_with("|character|MMDModel", 3, "Hair", cmds_module=manager._cmds)
    core.set_group_visibility.assert_called_once_with("|character|MMDModel", 3, False, cmds_module=manager._cmds)
    manager._cmds.setAttr.assert_not_called()


def test_secondary_creation_requires_control_rig_base():
    manager = _manager()
    manager.isVisible = lambda: True
    manager.secondary_buttons = {key: MagicMock() for key in ("build", "remove")}
    manager.secondary_status = MagicMock()
    manager._translator = MagicMock()
    core = MagicMock()
    core.inspect_physics_controls.return_value = {"exists": False, "can_build": False, "physics_enabled": False, "groups": []}
    with patch("mmd_tools.core.physics_controls", core, create=True):
        manager._refresh_secondary_status()
        manager.secondary_buttons["build"].setEnabled.assert_called_with(False)
        core.inspect_physics_controls.return_value["can_build"] = True
        manager._refresh_secondary_status()
        manager.secondary_buttons["build"].setEnabled.assert_called_with(True)


def test_physics_checkbox_dispatches_to_selected_model_and_refreshes():
    manager = _manager()
    manager._refresh_secondary_status = MagicMock()
    with patch("mmd_tools.core.physics.set_physics_enabled") as set_enabled:
        manager._toggle_secondary_physics(True)
    set_enabled.assert_called_once_with("|character|MMDModel", True)
    manager._refresh_secondary_status.assert_called_once_with()


def test_arm_ik_action_switches_ik_and_matches_fk():
    cmds = MagicMock()
    core = MagicMock()
    with patch("mmd_tools.core.mmd_control_rig_arm_ik", core, create=True):
        perform_arm_ik_action(cmds, "|character|MMDModel", "left", "ik")
        core.enable_arm_ik.assert_called_once_with("|character|MMDModel", "left", select_wrist=True, cmds_module=cmds)
        perform_arm_ik_action(cmds, "|character|MMDModel", "right", "fk")
        core.disable_arm_ik.assert_called_once_with(
            "|character|MMDModel", "right", match_fk=True, select_wrist=True, cmds_module=cmds,
        )

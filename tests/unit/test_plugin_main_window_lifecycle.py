"""plugin_main の MMD Tools ウィンドウ所有権管理を検証するテスト。"""

import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock

from tests.common.maya_stub import install_maya_stub

install_maya_stub()


class _FakeMainWindow:
    WINDOW_NAME = "MMDToolsMainWindow"
    WORKSPACE_CONTROL_NAME = "MMDToolsWorkspaceControl"

    instances = []

    def __init__(self):
        self.closed = False
        self.deleted = False
        self.parent = "maya"
        self.show_calls = []
        self.instances.append(self)

    def show_window(self, dockable=False):
        self.show_calls.append(dockable)

    def close(self):
        self.closed = True

    def setParent(self, parent):
        self.parent = parent

    def deleteLater(self):
        self.deleted = True


class _FakeQApplication:
    _instance = None

    def __init__(self):
        self.processed = False

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def allWidgets(self):
        return []

    def processEvents(self):
        self.processed = True


class TestPluginMainWindowLifecycle(unittest.TestCase):
    def setUp(self):
        self._saved_modules = {}
        self._saved_parent_attrs = {}
        self._injected_module_names = []
        _FakeMainWindow.instances = []
        _FakeQApplication._instance = None
        plugin_parent = importlib.import_module("mmd_tools")
        self._plugin_main_parent_state = (
            plugin_parent,
            hasattr(plugin_parent, "plugin_main"),
            getattr(plugin_parent, "plugin_main", None),
        )
        self._plugin_main_module_original = sys.modules.pop("mmd_tools.plugin_main", None)

        main_window_mod = types.ModuleType("mmd_tools.ui.main_window")
        main_window_mod.MainWindow = _FakeMainWindow
        self._inject_module("mmd_tools.ui.main_window", main_window_mod)

        qt_compat_mod = types.ModuleType("mmd_tools.ui.qt_compat")
        qt_compat_mod.QApplication = _FakeQApplication
        self._inject_module("mmd_tools.ui.qt_compat", qt_compat_mod)

        shader_mod = types.ModuleType("mmd_tools.view.shader_override")
        shader_mod.initializePlugin = MagicMock()
        shader_mod.uninitializePlugin = MagicMock()
        self._inject_module("mmd_tools.view.shader_override", shader_mod)

        drag_drop_mod = types.ModuleType("mmd_tools.ui.drag_drop_importer")
        drag_drop_mod.install_drag_drop_importer = MagicMock()
        drag_drop_mod.uninstall_drag_drop_importer = MagicMock()
        self._inject_module("mmd_tools.ui.drag_drop_importer", drag_drop_mod)

        for name in (
            "mmd_tools.nodes.mmd_append_node",
            "mmd_tools.nodes.mmd_bone_morph_accum_node",
            "mmd_tools.nodes.mmd_ccd_ik_node",
            "mmd_tools.nodes.mmd_material_morph_eval_node",
            "mmd_tools.nodes.mmd_morph_controller_node",
            "mmd_tools.nodes.mmd_rigid_body_shape",
            "mmd_tools.nodes.mmd_physics_joint_shape",
            "mmd_tools.nodes.mmd_physics_solver_node",
            "mmd_tools.nodes.mmd_physics_bone_driver_node",
            "mmd_tools.nodes.mmd_physics_world_shape",
            "mmd_tools.nodes.mmd_rigid_body_draw_override",
        ):
            mod = types.ModuleType(name)
            mod.register = MagicMock()
            mod.deregister = MagicMock()
            self._inject_module(name, mod)

        self.plugin_main = importlib.import_module("mmd_tools.plugin_main")
        self.plugin_main.mmd_shader = shader_mod
        self.plugin_main.cmds = MagicMock()
        self.plugin_main.cmds.window.return_value = False
        self.plugin_main.cmds.workspaceControl.return_value = False
        self.plugin_main.om.MFnPlugin = MagicMock(return_value=MagicMock())

    def test_plugin_main_does_not_import_main_window_eagerly(self):
        self.assertFalse(hasattr(self.plugin_main, "MainWindow"))

    def test_open_main_window_soft_fails_when_qt_is_unavailable(self):
        self.plugin_main._load_main_window_class = MagicMock(
            side_effect=ImportError("No module named PySide2")
        )

        result = self.plugin_main.open_main_window()

        self.assertIsNone(result)
        self.plugin_main.cmds.window.assert_not_called()

    def _inject_module(self, name, module):
        if name not in self._saved_modules:
            self._saved_modules[name] = sys.modules.get(name)
            self._injected_module_names.append(name)
            parent_name, _, child_name = name.rpartition(".")
            try:
                parent = importlib.import_module(parent_name)
            except Exception:
                parent = sys.modules.get(parent_name)
            if parent is not None:
                self._saved_parent_attrs[name] = (
                    parent,
                    child_name,
                    hasattr(parent, child_name),
                    getattr(parent, child_name, None),
                )
        sys.modules[name] = module
        if parent is not None:
            setattr(parent, child_name, module)

    def tearDown(self):
        for name in reversed(self._injected_module_names):
            original = self._saved_modules[name]
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
            parent_state = self._saved_parent_attrs.get(name)
            if parent_state is not None:
                parent, child_name, existed, value = parent_state
                if existed:
                    setattr(parent, child_name, value)
                elif hasattr(parent, child_name):
                    delattr(parent, child_name)
        if self._plugin_main_module_original is None:
            sys.modules.pop("mmd_tools.plugin_main", None)
        else:
            sys.modules["mmd_tools.plugin_main"] = self._plugin_main_module_original
        parent, existed, value = self._plugin_main_parent_state
        if existed:
            parent.plugin_main = value
        elif hasattr(parent, "plugin_main"):
            delattr(parent, "plugin_main")

    def test_open_main_window_deletes_previous_python_owned_window(self):
        self.plugin_main.open_main_window(dockable=False)
        first = _FakeMainWindow.instances[0]

        self.plugin_main.open_main_window(dockable=True)
        second = _FakeMainWindow.instances[1]

        self.assertTrue(first.closed)
        self.assertIsNone(first.parent)
        self.assertTrue(first.deleted)
        self.assertEqual(second.show_calls, [True])
        self.assertIs(self.plugin_main._main_window, second)

    def test_repair_texture_paths_uses_main_window_presenter(self):
        presenter = MagicMock()
        window = types.SimpleNamespace(import_export_presenter=presenter)
        self.plugin_main._main_window = window

        result = self.plugin_main.repair_current_model_texture_paths()

        presenter.fix_texture_paths.assert_called_once_with()
        self.assertIs(result, presenter.fix_texture_paths.return_value)

    def test_repair_texture_paths_first_opens_window_without_mutating(self):
        presenter = MagicMock()
        app_state = MagicMock()
        window = types.SimpleNamespace(import_export_presenter=presenter, app_state=app_state)
        self.plugin_main._main_window = None
        self.plugin_main.open_main_window = MagicMock(return_value=window)

        result = self.plugin_main.repair_current_model_texture_paths()

        self.assertIsNone(result)
        self.plugin_main.open_main_window.assert_called_once_with(dockable=False)
        presenter.fix_texture_paths.assert_not_called()
        app_state.emit_status.assert_called_once()

    def test_install_menu_adds_texture_repair_action(self):
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else [] if kwargs.get("query") else "MMD"
        )

        self.plugin_main.install_mmd_menu()

        repair_calls = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "Repair Texture Paths"
        ]
        self.assertEqual(len(repair_calls), 1)

        translate_calls = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "Translate MMD Names"
        ]
        self.assertEqual(len(translate_calls), 1)
        self.assertEqual(translate_calls[0][0], ("MMDTranslateNamesMenuItem",))
        self.assertEqual(translate_calls[0][1]["parent"], "MMDToolsSubMenu")
        self.assertTrue(callable(translate_calls[0][1]["command"]))

        tools_submenus = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[0] == ("MMDToolsSubMenu",) and call[1].get("subMenu") is True
        ]
        self.assertEqual(len(tools_submenus), 1)

        animator_calls = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "Animator Toolset"
        ]
        self.assertEqual(len(animator_calls), 1)

        manager_calls = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "Manage Control Rig"
        ]
        self.assertEqual(len(manager_calls), 1)

    def test_host_menu_has_no_individual_tool_module_dependency(self):
        source = Path(self.plugin_main.__file__).read_text(encoding="utf-8")

        self.assertNotIn("name_translation", source)
        self.assertNotIn("MMDTranslateNamesMenuItem", source)

    def test_translate_names_menu_dispatches_standalone_dialog(self):
        from mmd_tools.tools import translate_names as name_translation

        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else [] if kwargs.get("query") else "MMD"
        )
        with unittest.mock.patch.object(
            name_translation,
            "show_name_translation_dialog",
            return_value=True,
        ) as show_dialog:
            self.plugin_main.install_mmd_menu()

            menu_call = next(
                call
                for call in self.plugin_main.cmds.menuItem.call_args_list
                if call[1].get("label") == "Translate MMD Names"
            )
            self.assertTrue(menu_call[1]["command"]("menu-click"))

        show_dialog.assert_called_once_with(
            cmds_module=self.plugin_main.cmds,
            on_applied=self.plugin_main._refresh_tool_ui,
        )

    def test_name_translation_refreshes_each_open_state_once(self):
        shared_state = MagicMock()
        animator_state = MagicMock()
        manager = MagicMock()
        manager._app_state = shared_state
        self.plugin_main._main_window = types.SimpleNamespace(app_state=shared_state)
        self.plugin_main._animator_toolset_window = types.SimpleNamespace(
            app_state=animator_state,
            refresh_for_language_change=MagicMock(),
        )
        self.plugin_main._control_rig_manager_window = manager

        self.plugin_main._refresh_tool_ui(("change",))

        shared_state.refresh_model_list.assert_called_once_with(explicit=True)
        animator_state.refresh_model_list.assert_called_once_with(explicit=True)
        self.plugin_main._animator_toolset_window.refresh_for_language_change.assert_called_once_with()
        manager.refresh.assert_called_once_with()

    def test_install_menu_keeps_one_translation_item_after_reload(self):
        items = {}

        def menu(*args, **kwargs):
            if kwargs.get("deleteAllItems"):
                for name in list(items):
                    if items[name].get("parent") == args[0]:
                        items.pop(name)
                return None
            if kwargs.get("exists"):
                return bool(items) if args and args[0] == "MMD" else False
            if kwargs.get("query"):
                return list(items)
            return "MMD"

        def menu_item(name, **kwargs):
            if kwargs.get("exists"):
                return name in items
            if kwargs.get("query") and kwargs.get("label"):
                return items[name]["label"]
            items[name] = dict(kwargs)
            return name

        def delete_ui(name, **_kwargs):
            items.pop(name, None)

        self.plugin_main.cmds.menu.side_effect = menu
        self.plugin_main.cmds.menuItem.side_effect = menu_item
        self.plugin_main.cmds.deleteUI.side_effect = delete_ui

        with unittest.mock.patch("mmd_tools.ui.humanik_menu_actions.install_humanik_menu"):
            self.plugin_main.install_mmd_menu()
            self.plugin_main.install_mmd_menu()

        translation_items = [
            name for name, data in items.items() if data.get("label") == "Translate MMD Names"
        ]
        self.assertEqual(translation_items, ["MMDTranslateNamesMenuItem"])

        # Maya startup/menu rebuilding may leave the submenu without children.
        items.pop("MMDTranslateNamesMenuItem")
        on_open = items["MMDToolsSubMenu"]["postMenuCommand"]
        on_open()
        on_open()
        self.assertIn("MMDTranslateNamesMenuItem", items)
        self.assertEqual(items["MMDTranslateNamesMenuItem"]["parent"], "MMDToolsSubMenu")
        self.assertIn("MMDToolsMenuItem", items)

    def test_control_rig_manager_menu_opens_the_shared_manager(self):
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else [] if kwargs.get("query") else "MMD"
        )
        self.plugin_main.open_control_rig_manager = MagicMock(return_value="manager")

        self.plugin_main.install_mmd_menu()

        menu_call = next(
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "Manage Control Rig"
        )
        self.assertEqual(menu_call[1]["command"]("menu-click"), "manager")
        self.plugin_main.open_control_rig_manager.assert_called_once_with()

    def test_install_menu_without_module_file_binding(self):
        """Maya's scripted plug-in loader can exec plugin_main with no __file__."""
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else [] if kwargs.get("query") else "MMD"
        )
        self.assertNotIn("__file__", self.plugin_main.install_mmd_menu.__code__.co_names)

        module_file = self.plugin_main.__dict__.pop("__file__", None)
        try:
            self.plugin_main.install_mmd_menu()
        finally:
            if module_file is not None:
                self.plugin_main.__dict__["__file__"] = module_file

        editor_calls = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call[1].get("label") == "MMD Editor"
        ]
        self.assertEqual(len(editor_calls), 1)
        self.assertNotIn("image", editor_calls[0][1])

    def test_install_menu_creates_tearoff_top_menu_and_installs_humanik_item(self):
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else [] if kwargs.get("query") else "MMD"
        )
        with unittest.mock.patch(
            "mmd_tools.ui.humanik_menu_actions.install_humanik_menu"
        ) as install_humanik:
            self.plugin_main.install_mmd_menu()

        self.assertIn(
            unittest.mock.call(
                "MMD",
                label="MMD",
                parent="MayaWindow",
                tearOff=True,
            ),
            self.plugin_main.cmds.menu.call_args_list,
        )
        install_humanik.assert_called_once_with(
            parent="MMD",
            cmds_module=self.plugin_main.cmds,
            callback_dispatcher=self.plugin_main._dispatch_humanik_action,
        )

    def test_install_menu_replaces_legacy_main_window_item(self):
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else ["MMDToolsMenuItem"] if kwargs.get("query") else "MMD"
        )
        self.plugin_main.cmds.menuItem.side_effect = lambda item, **kwargs: (
            "MMD Tools" if kwargs.get("query") and kwargs.get("label") else item
        )

        with unittest.mock.patch(
            "mmd_tools.ui.humanik_menu_actions.install_humanik_menu"
        ):
            self.plugin_main.install_mmd_menu()

        self.plugin_main.cmds.deleteUI.assert_called_once_with("MMDToolsMenuItem")
        self.assertIn(
            unittest.mock.call(
                "MMDToolsMenuItem",
                label="MMD Editor",
                command=unittest.mock.ANY,
                parent="MMD",
            ),
            self.plugin_main.cmds.menuItem.call_args_list,
        )

    def test_install_menu_replaces_stale_tools_submenu(self):
        self.plugin_main.cmds.menu.side_effect = lambda *_args, **kwargs: (
            False if kwargs.get("exists") else ["MMDToolsSubMenu"] if kwargs.get("query") else "MMD"
        )
        self.plugin_main.cmds.menuItem.side_effect = lambda item, **kwargs: (
            "Tools" if kwargs.get("query") and kwargs.get("label") else item
        )

        with unittest.mock.patch(
            "mmd_tools.ui.humanik_menu_actions.install_humanik_menu"
        ):
            self.plugin_main.install_mmd_menu()

        self.plugin_main.cmds.deleteUI.assert_called_once_with("MMDToolsSubMenu")
        created_tools = [
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if not call[1].get("query") and call[1].get("label") == "Tools"
        ]
        self.assertEqual(len(created_tools), 1)
        self.assertEqual(created_tools[0][0], ("MMDToolsSubMenu",))

    def test_humanik_action_dispatch_is_lazy(self):
        with unittest.mock.patch(
            "mmd_tools.ui.humanik_menu_actions.dispatch_action", return_value="ok"
        ) as dispatch:
            self.assertEqual(self.plugin_main._dispatch_humanik_action("diagnostics"), "ok")

        dispatch.assert_called_once_with("diagnostics")

    def test_humanik_item_dispatches_editor_open_and_reinstalls(self):
        humanik = importlib.import_module("mmd_tools.ui.humanik_menu_actions")
        existing = False

        def menu_item(*args, **kwargs):
            nonlocal existing
            if kwargs.get("exists"):
                return existing
            if args and args[0] == humanik.HUMANIK_MENU_NAME:
                existing = True
            return args[0] if args else "menuItem"

        self.plugin_main.cmds.menu.return_value = False
        self.plugin_main.cmds.menuItem.side_effect = menu_item
        dispatch = MagicMock()
        humanik.install_humanik_menu(
            parent="MMD",
            cmds_module=self.plugin_main.cmds,
            callback_dispatcher=dispatch,
        )
        menu_call = next(
            call
            for call in self.plugin_main.cmds.menuItem.call_args_list
            if call.args and call.args[0] == humanik.HUMANIK_MENU_NAME and "command" in call.kwargs
        )
        menu_call.kwargs["command"]("menu-click")
        dispatch.assert_called_once_with("open_humanik_editor")

        humanik.install_humanik_menu(
            parent="MMD",
            cmds_module=self.plugin_main.cmds,
            callback_dispatcher=dispatch,
        )
        self.plugin_main.cmds.deleteUI.assert_called_once_with(humanik.HUMANIK_MENU_NAME)

    def test_teardown_restores_parent_package_module_attribute(self):
        parent, child_name, existed, original = self._saved_parent_attrs["mmd_tools.ui.main_window"]
        setattr(parent, child_name, sys.modules["mmd_tools.ui.main_window"])

        self.tearDown()

        if existed:
            self.assertIs(getattr(parent, child_name), original)
        else:
            self.assertFalse(hasattr(parent, child_name))

    def test_teardown_restores_plugin_main_parent_attribute(self):
        parent, existed, original = self._plugin_main_parent_state
        parent.plugin_main = self.plugin_main

        self.tearDown()

        if existed:
            self.assertIs(parent.plugin_main, original)
        else:
            self.assertFalse(hasattr(parent, "plugin_main"))

    def test_uninitialize_closes_python_owned_window(self):
        self.plugin_main.open_main_window(dockable=False)
        window = _FakeMainWindow.instances[0]
        reset = MagicMock(return_value=True)
        self.plugin_main._reset_humanik_menu_session = reset

        self.plugin_main.uninitializePlugin(MagicMock())

        reset.assert_called_once_with()
        self.assertTrue(window.closed)
        self.assertTrue(window.deleted)
        self.assertIsNone(self.plugin_main._main_window)

    def test_uninitialize_aborts_before_close_when_humanik_restore_fails(self):
        self.plugin_main.open_main_window(dockable=False)
        window = _FakeMainWindow.instances[0]
        self.plugin_main._reset_humanik_menu_session = MagicMock(return_value=False)
        self.plugin_main._remove_after_open_callback = MagicMock()

        with self.assertRaisesRegex(RuntimeError, "restore failed"):
            self.plugin_main.uninitializePlugin(MagicMock())

        self.assertFalse(window.closed)
        self.assertFalse(window.deleted)
        self.plugin_main._remove_after_open_callback.assert_not_called()

    def test_initialize_calls_soft_bone_morph_postcondition(self):
        """initializePlugin invokes soft postcondition after bone morph register."""
        self.plugin_main.install_mmd_menu = MagicMock()
        self.plugin_main.install_drag_drop_importer = MagicMock()
        self.plugin_main.cmds.allNodeTypes.return_value = []
        self.plugin_main.cmds.pluginInfo.return_value = []
        soft_check = MagicMock()
        self.plugin_main._soft_check_bone_morph_accum_availability = soft_check

        self.plugin_main.initializePlugin(MagicMock())

        soft_check.assert_called_once_with()

    def test_initialize_loads_cpp_plugin_before_python_rig_nodes(self):
        """The first plug-in to register mmdAppend keeps it (#216)."""
        from mmd_tools.core import cpp_plugin_locator

        cmds = self.plugin_main.cmds
        cmds.pluginInfo.return_value = []
        for loads in (True, False):
            with self.subTest(loads=loads):
                types_registered = []
                cmds.allNodeTypes.side_effect = lambda: list(types_registered)

                def load(_path, _cmds):
                    if not loads:
                        raise RuntimeError("missing DLL")
                    types_registered.extend(("mmdAppend", "mmdCcdIk"))

                with unittest.mock.patch.dict("os.environ", {"MMD_TOOLS_CPP_AUTOLOAD": "1"}), \
                        unittest.mock.patch.object(cpp_plugin_locator, "plugin_candidate_paths", return_value=[]), \
                        unittest.mock.patch.object(cpp_plugin_locator, "find_plugin_path", return_value="cpp.mll"), \
                        unittest.mock.patch.object(cpp_plugin_locator, "load_plugin", side_effect=load), \
                        unittest.mock.patch.object(self.plugin_main, "mmd_append_node") as append:
                    self.plugin_main.initializePlugin(MagicMock())
                self.assertEqual(append.register.called, not loads)
        cmds.allNodeTypes.side_effect = None

    def test_initialize_installs_menu_only_outside_batch(self):
        self.plugin_main.install_drag_drop_importer = MagicMock()
        self.plugin_main.cmds.allNodeTypes.return_value = []
        self.plugin_main.cmds.pluginInfo.return_value = []
        for batch in (True, False):
            with self.subTest(batch=batch):
                self.plugin_main.install_mmd_menu = MagicMock()
                self.plugin_main.cmds.about.return_value = batch
                self.plugin_main.initializePlugin(MagicMock())
                self.assertEqual(self.plugin_main.install_mmd_menu.called, not batch)

    def test_secondary_callbacks_reinstalled_after_read_and_cleared_on_new(self):
        """Persisted controls regain edit locks without executing scene scripts."""
        controls = types.ModuleType("mmd_tools.core.secondary_bone_controls")
        controls.install_scene_callbacks = MagicMock()
        controls.clear_callbacks = MagicMock()
        import mmd_tools.core
        with unittest.mock.patch.object(mmd_tools.core, "secondary_bone_controls", controls, create=True):
            self.plugin_main._secondary_controls_after_history()
            controls.install_scene_callbacks.assert_called_once_with()
            self.plugin_main._after_scene_new()
            controls.clear_callbacks.assert_called_once_with()

    def test_initialize_registers_missing_rig_types_while_cpp_plugin_is_loaded(self):
        """A loaded C++ plug-in does not prove that it owns the rig node types."""
        self.plugin_main.install_mmd_menu = MagicMock()
        self.plugin_main.install_drag_drop_importer = MagicMock()
        self.plugin_main.cmds.allNodeTypes.return_value = []
        self.plugin_main.cmds.pluginInfo.return_value = ["mmd_tools_cpp"]

        self.plugin_main.initializePlugin(MagicMock())

        self.plugin_main.mmd_append_node.register.assert_called_once()
        self.plugin_main.mmd_ccd_ik_node.register.assert_called_once()

    def test_initialize_while_reading_registers_after_open_without_immediate_migration(self):
        self.plugin_main.install_mmd_menu = MagicMock()
        self.plugin_main.install_drag_drop_importer = MagicMock()
        self.plugin_main.cmds.allNodeTypes.return_value = []
        self.plugin_main.cmds.pluginInfo.return_value = []
        migration = MagicMock()
        self.plugin_main._soft_sync_existing_glsl_diffuse_contracts = migration
        register_callback = MagicMock()
        self.plugin_main._register_after_open_callback = register_callback
        self.plugin_main._scene_file_is_being_read = MagicMock(return_value=True)

        self.plugin_main.initializePlugin(MagicMock())

        migration.assert_not_called()
        register_callback.assert_called_once_with()
        self.plugin_main._after_scene_open("loaded_scene.ma")
        migration.assert_called_once_with()

    def test_initialize_manual_load_migrates_complete_scene_and_registers_callback(self):
        self.plugin_main.install_mmd_menu = MagicMock()
        self.plugin_main.install_drag_drop_importer = MagicMock()
        self.plugin_main.cmds.allNodeTypes.return_value = []
        self.plugin_main.cmds.pluginInfo.return_value = []
        migration = MagicMock()
        self.plugin_main._soft_sync_existing_glsl_diffuse_contracts = migration
        register_callback = MagicMock()
        self.plugin_main._register_after_open_callback = register_callback
        self.plugin_main._scene_file_is_being_read = MagicMock(return_value=False)

        self.plugin_main.initializePlugin(MagicMock())

        migration.assert_called_once_with()
        register_callback.assert_called_once_with()

    def test_scene_read_state_query_failure_is_conservative(self):
        self.plugin_main.om = types.SimpleNamespace(
            MFileIO=types.SimpleNamespace(isReadingFile=MagicMock(side_effect=RuntimeError("unavailable")))
        )

        self.assertTrue(self.plugin_main._scene_file_is_being_read())

    def test_existing_scene_glsl_migration_noop_restores_scene_and_undo(self):
        fake_mesh = types.ModuleType("mmd_tools.converters.mesh_converter")
        fake_mesh.migrate_legacy_glsl_diffuse_contracts = MagicMock(return_value=0)
        self._inject_module("mmd_tools.converters.mesh_converter", fake_mesh)
        self.plugin_main.cmds.undoInfo.side_effect = lambda **kwargs: True if kwargs.get("query") else None

        self.plugin_main._soft_sync_existing_glsl_diffuse_contracts()

        fake_mesh.migrate_legacy_glsl_diffuse_contracts.assert_called_once_with()
        self.plugin_main.cmds.file.assert_not_called()
        self.assertIn(
            unittest.mock.call(stateWithoutFlush=False),
            self.plugin_main.cmds.undoInfo.call_args_list,
        )
        self.assertIn(
            unittest.mock.call(stateWithoutFlush=True),
            self.plugin_main.cmds.undoInfo.call_args_list,
        )

    def test_secondary_callbacks_cover_scene_read_and_history_and_remove(self):
        plugin = self.plugin_main
        plugin._secondary_history_callback_ids = []
        plugin.om = types.SimpleNamespace(
            MEventMessage=types.SimpleNamespace(addEventCallback=MagicMock(side_effect=[11, 12])),
            MSceneMessage=types.SimpleNamespace(kAfterSceneReadAndRecordEdits=99, addCallback=MagicMock(return_value=13)),
            MMessage=types.SimpleNamespace(removeCallback=MagicMock()),
        )
        plugin._sync_secondary_control_callbacks = MagicMock()
        plugin._register_secondary_history_callbacks()
        plugin._register_secondary_history_callbacks()
        plugin.om.MSceneMessage.addCallback.assert_called_once_with(99, plugin._secondary_controls_after_history)
        plugin._secondary_controls_after_history()
        plugin._sync_secondary_control_callbacks.assert_called_once_with()
        plugin._remove_secondary_history_callbacks()
        self.assertEqual(plugin._secondary_history_callback_ids, [])
        self.assertEqual(plugin.om.MMessage.removeCallback.call_args_list, [unittest.mock.call(i) for i in (11, 12, 13)])

    def test_after_open_callback_registers_once_invokes_and_removes(self):
        self.plugin_main._sync_secondary_control_callbacks = MagicMock()
        add_callback = MagicMock(side_effect=[42, 43])
        remove_callback = MagicMock()
        self.plugin_main.om = types.SimpleNamespace(
            MSceneMessage=types.SimpleNamespace(
                kAfterOpen=7,
                kAfterNew=8,
                addCallback=add_callback,
            ),
            MMessage=types.SimpleNamespace(removeCallback=remove_callback),
        )
        migrate = MagicMock()
        self.plugin_main._soft_sync_existing_glsl_diffuse_contracts = migrate
        reset = MagicMock()
        self.plugin_main._reset_humanik_session_after_scene_change = reset

        self.plugin_main._register_after_open_callback()
        self.plugin_main._register_after_open_callback()
        open_callback = add_callback.call_args_list[0].args[1]
        new_callback = add_callback.call_args_list[1].args[1]
        open_callback("scene.ma")
        new_callback()
        self.plugin_main._remove_after_open_callback()

        self.assertEqual(
            add_callback.call_args_list,
            [
                unittest.mock.call(7, self.plugin_main._after_scene_open),
                unittest.mock.call(8, self.plugin_main._after_scene_new),
            ],
        )
        migrate.assert_called_once_with()
        self.assertEqual(reset.call_count, 2)
        self.assertEqual(
            remove_callback.call_args_list,
            [unittest.mock.call(42), unittest.mock.call(43)],
        )
        self.assertIsNone(self.plugin_main._after_open_callback_id)
        self.assertIsNone(self.plugin_main._after_new_callback_id)

    def test_after_open_callback_registration_failure_is_soft(self):
        add_callback = MagicMock(side_effect=RuntimeError("callback unavailable"))
        self.plugin_main.om = types.SimpleNamespace(
            MSceneMessage=types.SimpleNamespace(kAfterOpen=7, addCallback=add_callback),
            MMessage=types.SimpleNamespace(removeCallback=MagicMock()),
        )

        self.plugin_main._register_after_open_callback()

        self.assertIsNone(self.plugin_main._after_open_callback_id)

    def test_active_view_callback_registers_once_syncs_and_removes(self):
        add_callback = MagicMock(return_value=51)
        remove_callback = MagicMock()
        self.plugin_main.om = types.SimpleNamespace(
            MEventMessage=types.SimpleNamespace(addEventCallback=add_callback),
            MMessage=types.SimpleNamespace(removeCallback=remove_callback),
        )
        sync = MagicMock()
        self.plugin_main._soft_sync_dx11_device_pixel_ratio = sync

        self.plugin_main._register_active_view_callback()
        self.plugin_main._register_active_view_callback()
        active_view_callback = add_callback.call_args.args[1]
        active_view_callback("modelPanel4")
        self.plugin_main._remove_active_view_callback()

        add_callback.assert_called_once_with("ActiveViewChanged", sync)
        self.assertEqual(
            sync.call_args_list,
            [unittest.mock.call(force=True), unittest.mock.call("modelPanel4")],
        )
        remove_callback.assert_called_once_with(51)
        self.assertIsNone(self.plugin_main._active_view_callback_id)

    def test_after_open_callback_migration_failure_is_soft(self):
        self.plugin_main._reset_humanik_session_after_scene_change = MagicMock()
        self.plugin_main._soft_sync_existing_glsl_diffuse_contracts = MagicMock(
            side_effect=RuntimeError("migration failed")
        )

        self.plugin_main._after_scene_open("scene.ma")

    def test_scene_change_drops_stale_humanik_session_and_refreshes_window(self):
        actions = types.ModuleType("mmd_tools.ui.humanik_menu_actions")
        actions.reset_humanik_session = MagicMock(return_value=True)
        window = types.ModuleType("mmd_tools.ui.humanik_window")
        window.refresh_humanik_window_for_scene_change = MagicMock(return_value=True)
        self._inject_module("mmd_tools.ui.humanik_menu_actions", actions)
        self._inject_module("mmd_tools.ui.humanik_window", window)

        self.plugin_main._reset_humanik_session_after_scene_change()

        actions.reset_humanik_session.assert_called_once_with(restore=False)
        window.refresh_humanik_window_for_scene_change.assert_called_once_with()

    def test_soft_bone_morph_postcondition_warns_without_raising(self):
        """Unavailable probe emits a warning and never aborts plugin load."""
        display_warning = MagicMock()
        fake_om = MagicMock()
        fake_om.MGlobal.displayWarning = display_warning
        self.plugin_main.om = fake_om

        unavailable = {
            "available": False,
            "code": "node_type_unavailable",
            "reason": "node_type_unavailable",
            "detail": "create_failed: simulated",
        }
        postcondition = MagicMock(return_value=unavailable)
        fake_runtime = types.ModuleType("mmd_tools.converters.bone_morph_runtime")
        fake_runtime.log_bone_morph_accum_availability_postcondition = postcondition
        self._inject_module("mmd_tools.converters.bone_morph_runtime", fake_runtime)

        # Ensure parent package exists without executing converters package import.
        converters_pkg = types.ModuleType("mmd_tools.converters")
        converters_pkg.__path__ = []
        if "mmd_tools.converters" not in sys.modules:
            self._inject_module("mmd_tools.converters", converters_pkg)

        self.plugin_main._soft_check_bone_morph_accum_availability()

        postcondition.assert_called_once_with()
        display_warning.assert_called_once()
        warning_text = display_warning.call_args[0][0]
        self.assertIn("mmdBoneMorphAccum", warning_text)
        self.assertIn("create_failed: simulated", warning_text)

    def test_soft_bone_morph_postcondition_swallows_probe_errors(self):
        """Probe import/runtime errors must not fail plugin initialization."""
        display_warning = MagicMock()
        fake_om = MagicMock()
        fake_om.MGlobal.displayWarning = display_warning
        self.plugin_main.om = fake_om

        fake_runtime = types.ModuleType("mmd_tools.converters.bone_morph_runtime")

        def _boom():
            raise RuntimeError("probe exploded")

        fake_runtime.log_bone_morph_accum_availability_postcondition = _boom
        self._inject_module("mmd_tools.converters.bone_morph_runtime", fake_runtime)
        converters_pkg = types.ModuleType("mmd_tools.converters")
        converters_pkg.__path__ = []
        if "mmd_tools.converters" not in sys.modules:
            self._inject_module("mmd_tools.converters", converters_pkg)

        # Must not raise.
        self.plugin_main._soft_check_bone_morph_accum_availability()
        display_warning.assert_not_called()


if __name__ == "__main__":
    unittest.main()

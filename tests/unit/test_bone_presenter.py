"""BonePresenterのユニットテスト"""

import unittest
from unittest.mock import MagicMock, Mock, patch
import maya.cmds as cmds

from mmd_tools.core.constants import (
    ATTR_MMD_BONE_NAME,
    ATTR_MMD_BONE_NAME_EN,
)
from mmd_tools.core.model_spec import MmdBoneSpec
from mmd_tools.core.pmx_data.bone import PmxBoneFlag
from tests.common.mock_ui import attach_mocks
from tests.common.maya_test_base import MayaTestBase
from mmd_tools.ui.presenters.bone_presenter import BonePresenter, tr_message_format
from mmd_tools.ui.tabs.bone_tab import BoneTab
from mmd_tools.ui.application_state import ApplicationState
from mmd_tools.ui.translations import UITranslator

UITranslator.instance().set_language("en")


def _set_test_bone_names(joint, name_jp, name_en):
    """Create only the Maya metadata needed by this presenter's read fixtures."""
    for attribute, value in (
        (ATTR_MMD_BONE_NAME, name_jp),
        (ATTR_MMD_BONE_NAME_EN, name_en),
    ):
        if not cmds.attributeQuery(attribute, node=joint, exists=True):
            cmds.addAttr(joint, longName=attribute, dataType="string")
        cmds.setAttr(f"{joint}.{attribute}", value, type="string")


class TestBonePresenter(MayaTestBase):
    """BonePresenterクラスのユニットテスト"""

    def setUp(self):
        """テストのセットアップ"""
        super().setUp()

        # モックビューとアプリケーションステートを作成
        self.mock_view = MagicMock(spec=BoneTab)
        self.mock_app_state = MagicMock(spec=ApplicationState)

        attach_mocks(
            self.mock_view,
            [
                "bone_list",
                "refresh_btn",
                "register_joint_btn",
                "capture_rest_btn",
                "reindex_up_btn",
                "reindex_down_btn",
                "apply_reindex_btn",
                "unregister_btn",
                "search_edit",
                "bone_name_jp_edit",
                "bone_name_en_edit",
                "parent_bone_edit",
                "deform_layer_spin",
                "rotatable_check",
                "movable_check",
                "visible_check",
                "enabled_check",
                "after_physics_check",
                "external_parent_check",
                "external_parent_key_label",
                "external_parent_key_spin",
                "ik_enabled_check",
                "ik_settings_group",
                "ik_links_group",
                "ik_target_edit",
                "ik_loop_spin",
                "ik_limit_angle_spin",
                "ik_links_table",
                "add_ik_link_btn",
                "remove_ik_link_btn",
                "move_up_btn",
                "move_down_btn",
                "rotation_grant_check",
                "move_grant_check",
                "grant_settings_group",
                "grant_parent_edit",
                "grant_rate_spin",
                "local_grant_check",
                "fixed_axis_check",
                "local_axis_check",
                "fixed_axis_group",
                "local_axis_group",
                "fixed_axis_x_spin",
                "fixed_axis_y_spin",
                "fixed_axis_z_spin",
                "local_x_axis_x_spin",
                "local_x_axis_y_spin",
                "local_x_axis_z_spin",
                "local_z_axis_x_spin",
                "local_z_axis_y_spin",
                "local_z_axis_z_spin",
                "select_parent_btn",
                "select_connection_btn",
                "select_ik_target_btn",
                "select_grant_parent_btn",
                "apply_btn",
                "reset_btn",
            ],
            mock_cls=MagicMock,
        )
        self.mock_view.bone_list.clear = MagicMock()
        self.mock_view.bone_list.addItem = MagicMock()
        self.mock_view.bone_list.selectedItems = MagicMock(return_value=[])

        # clicked属性を持つモックオブジェクトを設定
        button_attrs = [
            "select_parent_btn",
            "select_connection_btn",
            "select_ik_target_btn",
            "select_grant_parent_btn",
            "apply_btn",
            "reset_btn",
            "register_joint_btn",
            "capture_rest_btn",
            "reindex_up_btn",
            "reindex_down_btn",
            "apply_reindex_btn",
            "unregister_btn",
        ]
        for attr in button_attrs:
            if hasattr(self.mock_view, attr):
                getattr(self.mock_view, attr).clicked = MagicMock()

        # その他のウィジェットのシグナル
        self.mock_view.bone_list.currentItemChanged = MagicMock()
        self.mock_view.bone_list.itemSelectionChanged = MagicMock()
        self.mock_view.search_edit.textChanged = MagicMock()
        self.mock_view.ik_enabled_check.toggled = MagicMock()
        self.mock_view.rotation_grant_check.toggled = MagicMock()
        self.mock_view.move_grant_check.toggled = MagicMock()
        self.mock_view.fixed_axis_check.toggled = MagicMock()
        self.mock_view.local_axis_check.toggled = MagicMock()
        self.mock_view.external_parent_check.toggled = MagicMock()

        # IKリンクテーブルのモック設定
        self.mock_view.ik_links_table.rowCount.return_value = 0
        self.mock_view.ik_links_table.insertRow = MagicMock()
        self.mock_view.ik_links_table.setItem = MagicMock()
        self.mock_view.ik_links_table.setCellWidget = MagicMock()
        self.mock_view.ik_links_table.currentRow.return_value = -1
        self.mock_view.ik_links_table.removeRow = MagicMock()
        self.mock_view.ik_links_table.columnCount.return_value = 8
        self.mock_view.ik_links_table.item = MagicMock(return_value=None)
        self.mock_view.ik_links_table.cellWidget = MagicMock(return_value=None)
        self.mock_view.ik_links_table.setCurrentCell = MagicMock()

        # デフォルト値を設定
        self.mock_view.ik_enabled_check.isChecked.return_value = False
        self.mock_view.rotation_grant_check.isChecked.return_value = False
        self.mock_view.move_grant_check.isChecked.return_value = False
        self.mock_view.fixed_axis_check.isChecked.return_value = False
        self.mock_view.local_axis_check.isChecked.return_value = False
        self.mock_view.external_parent_check.isChecked.return_value = False

        # スピンボックスのvalue関数
        spin_attrs = [
            "deform_layer_spin",
            "grant_rate_spin",
            "external_parent_key_spin",
            "fixed_axis_x_spin",
            "fixed_axis_y_spin",
            "fixed_axis_z_spin",
            "local_x_axis_x_spin",
            "local_x_axis_y_spin",
            "local_x_axis_z_spin",
            "local_z_axis_x_spin",
            "local_z_axis_y_spin",
            "local_z_axis_z_spin",
            "ik_loop_spin",
            "ik_limit_angle_spin",
        ]
        for attr in spin_attrs:
            if hasattr(self.mock_view, attr):
                spin = getattr(self.mock_view, attr)
                spin.value = MagicMock(return_value=0.0)
                spin.setValue = MagicMock()

        # エディットのtext関数
        edit_attrs = [
            "bone_name_jp_edit",
            "bone_name_en_edit",
            "parent_bone_edit",
            "ik_target_edit",
            "rotation_grant_parent_edit",
            "move_grant_parent_edit",
            "search_edit",
        ]
        for attr in edit_attrs:
            if hasattr(self.mock_view, attr):
                edit = getattr(self.mock_view, attr)
                edit.text = MagicMock(return_value="")
                edit.setText = MagicMock()

        # チェックボックスのsetChecked関数
        check_attrs = [
            "rotatable_check",
            "movable_check",
            "visible_check",
            "enabled_check",
            "ik_enabled_check",
            "rotation_grant_check",
            "move_grant_check",
            "fixed_axis_check",
            "local_axis_check",
            "after_physics_check",
            "external_parent_check",
            "local_grant_check",
        ]
        for attr in check_attrs:
            if hasattr(self.mock_view, attr):
                check = getattr(self.mock_view, attr)
                check.setChecked = MagicMock()
                check.isChecked.return_value = False

        # QTimerをモック
        with patch("mmd_tools.ui.presenters.bone_presenter.QTimer"):
            # プレゼンターを作成
            self.presenter = BonePresenter(self.mock_view, self.mock_app_state)

        # テスト用のモデルとボーンを作成
        self.test_model = cmds.group(empty=True, name="test_model")
        # app_stateのcurrent_model_rootを設定
        self.mock_app_state.current_model_root = self.test_model

        # ジョイントは作成時に階層構造を作る
        cmds.select(clear=True)
        self.test_bone1 = cmds.joint(name="test_bone1", position=[0, 0, 0])
        self.test_bone2 = cmds.joint(name="test_bone2", position=[0, 5, 0])
        self.test_bone3 = cmds.joint(name="test_bone3", position=[0, 10, 0])
        # test_bone1をtest_modelの子にする
        cmds.select(clear=True)
        cmds.parent(self.test_bone1, self.test_model)

        _set_test_bone_names(self.test_bone1, "テストボーン1", "test_bone1")
        _set_test_bone_names(self.test_bone2, "テストボーン2", "test_bone2")
        _set_test_bone_names(self.test_bone3, "テストボーン3", "test_bone3")

    def tearDown(self):
        """テスト後のクリーンアップ"""
        if cmds.objExists(self.test_model):
            cmds.delete(self.test_model)
        super().tearDown()

    def test_init(self):
        """初期化のテスト"""
        self.assertIsNone(self.presenter.current_bone)
        self.assertEqual(self.presenter.bone_data, {})
        self.assertEqual(self.presenter.bone_list_items, {})
        self.assertEqual(self.presenter.all_bones, [])
        self.assertFalse(self.presenter.is_updating)

    def test_presenter_has_no_direct_metadata_writer(self):
        """Bone metadata writes stay behind the injected authoring coordinator."""
        self.assertFalse(hasattr(BonePresenter, "_ensure_mmd_attributes"))

    def test_refresh_pending_detects_axis_vector_edit(self):
        presenter = BonePresenter.__new__(BonePresenter)
        presenter.view = self.mock_view
        presenter.current_bone = "joint"
        presenter._reindex_dirty = False
        presenter._reset_plan = None
        presenter.bone_data = {
            "name_jp": "",
            "name_en": "",
            "deform_layer": 0.0,
            "flags": 0,
            "structural": {},
            "fixed_axis": (0.0, 0.0, 0.0),
            "local_axis_x": (0.0, 0.0, 0.0),
            "local_axis_z": (0.0, 0.0, 0.0),
        }
        self.mock_view.fixed_axis_x_spin.value.return_value = 1.0
        presenter._get_bone_flags = Mock(side_effect=AssertionError("pending check must not read Maya"))

        self.assertTrue(presenter._has_pending_refresh_work())
        presenter._get_bone_flags.assert_not_called()

    def test_refresh_pending_is_fail_closed_when_control_read_fails(self):
        presenter = BonePresenter.__new__(BonePresenter)
        presenter.view = self.mock_view
        presenter.current_bone = "joint"
        presenter._reindex_dirty = False
        presenter._reset_plan = None
        presenter.bone_data = {"name_jp": "", "name_en": "", "deform_layer": 0.0, "flags": 0}
        self.mock_view.bone_name_jp_edit.text.side_effect = RuntimeError("control unavailable")

        self.assertTrue(presenter._has_pending_refresh_work())

    def test_dirty_same_generation_reactivation_does_not_reload_graph(self):
        presenter = BonePresenter.__new__(BonePresenter)
        presenter._pending_refresh_generation = 3
        presenter._last_refresh_generation = None
        presenter._reindex_dirty = True
        presenter._reset_plan = None
        presenter.load_bones = Mock()

        self.assertTrue(presenter.refresh_for_generation(3))
        self.assertTrue(presenter.refresh_for_generation(3))
        presenter.load_bones.assert_not_called()
        self.assertEqual(presenter._last_refresh_generation, 3)

    def test_initial_timer_does_not_bypass_pending_refresh(self):
        presenter = BonePresenter.__new__(BonePresenter)
        presenter.app_state = self.mock_app_state
        presenter.app_state.refresh_generation = 3
        presenter._pending_refresh_generation = 3
        presenter._last_refresh_generation = None
        presenter.load_bones = Mock()

        presenter._load_initial_bones()

        presenter.load_bones.assert_not_called()

    def test_load_bones(self):
        """ボーン読み込みのテスト"""
        # モデルルートを設定
        self.mock_app_state.current_model_root = self.test_model

        # ボーンを読み込み
        with patch("mmd_tools.ui.presenters.bone_presenter.logger") as mock_logger:
            self.presenter.load_bones()

        # リストがクリアされたことを確認
        self.mock_view.bone_list.clear.assert_called()

        # ボーンが読み込まれたことを確認
        self.assertEqual(len(self.presenter.bone_list_items), 3)
        long_bones = set(cmds.ls((self.test_bone1, self.test_bone2, self.test_bone3), long=True))
        self.assertEqual(set(self.presenter.bone_list_items), long_bones)

        # 一覧ロード詳細は DEBUG のみ（INFO には出さない）
        expected = f"Loaded 3 bones for model: {self.test_model}"
        debug_messages = [call[0][0] for call in mock_logger.debug.call_args_list if call[0]]
        info_messages = [call[0][0] for call in mock_logger.info.call_args_list if call[0]]
        self.assertIn(expected, debug_messages)
        self.assertNotIn(expected, info_messages)

    def test_bone_flag_calculation(self):
        """ボーンフラグ計算のテスト"""
        # 各フラグを設定
        self.mock_view.rotatable_check.isChecked.return_value = True
        self.mock_view.movable_check.isChecked.return_value = True
        self.mock_view.visible_check.isChecked.return_value = True
        self.mock_view.enabled_check.isChecked.return_value = True
        self.mock_view.ik_enabled_check.isChecked.return_value = True
        self.mock_view.after_physics_check.isChecked.return_value = True

        # フラグを計算
        flags = self.presenter._calculate_bone_flags(PmxBoneFlag.CONNECT_BONE)

        # 期待値を確認
        expected_flags = (
            PmxBoneFlag.CONNECT_BONE
            | PmxBoneFlag.ROTATABLE
            | PmxBoneFlag.MOVABLE
            | PmxBoneFlag.DISPLAY
            | PmxBoneFlag.OPERATABLE
            | PmxBoneFlag.IK
            | PmxBoneFlag.DEFORM_AFTER_PHYSICS
        )
        self.assertEqual(flags, expected_flags)

    def test_on_bone_selected(self):
        """ボーン選択時: current_bone / details / property load と DEBUG ログ境界。"""
        mock_item = MagicMock()
        mock_item.data = MagicMock(return_value=self.test_bone1)

        with patch("mmd_tools.ui.presenters.bone_presenter.logger") as mock_logger, patch.object(
            self.presenter, "load_bone_properties"
        ) as mock_load:
            self.presenter.on_bone_selected(mock_item, None)

        self.assertEqual(self.presenter.current_bone, self.test_bone1)
        self.mock_view.set_bone_details_enabled.assert_called_with(True)
        mock_load.assert_called_once_with()

        expected = f"Selected bone: {self.test_bone1}"
        # Python 3.7 互換: call[0] で位置引数タプルを取る（_Call.args は使わない）
        debug_messages = [call[0][0] for call in mock_logger.debug.call_args_list if call[0]]
        info_messages = [call[0][0] for call in mock_logger.info.call_args_list if call[0]]
        self.assertIn(expected, debug_messages)
        self.assertNotIn(expected, info_messages)

    def test_on_selection_changed_maya(self):
        """リスト選択時のMaya選択テスト"""
        # モックアイテムを作成
        mock_item = MagicMock()
        mock_item.data = MagicMock(return_value=self.test_bone1)
        self.mock_view.bone_list.selectedItems.return_value = [mock_item]

        # 選択変更を実行
        self.presenter.on_selection_changed_maya()

        # Mayaで選択されたことを確認
        selected = cmds.ls(selection=True)
        self.assertEqual(selected, [self.test_bone1])

    def test_ik_settings_toggle(self):
        """IK設定のトグルテスト"""
        # IKを有効化
        self.presenter.on_ik_enabled_toggled(True)
        self.mock_view.ik_settings_group.setVisible.assert_called_with(True)
        self.mock_view.ik_links_group.setVisible.assert_called_with(True)

        # IKを無効化
        self.presenter.on_ik_enabled_toggled(False)
        self.mock_view.ik_settings_group.setVisible.assert_called_with(False)
        self.mock_view.ik_links_group.setVisible.assert_called_with(False)

    def test_apply_changes(self):
        """Apply routes value metadata through the authoring coordinator."""
        self.presenter.current_bone = self.test_bone1
        self.presenter.current_bone_index = 0
        existing = MmdBoneSpec(
            "テストボーン1",
            name_english="test_bone1",
            index=0,
            maya_node=self.test_bone1,
        )
        coordinator = Mock()
        coordinator.read_bone_value.return_value = existing
        coordinator.update_bone.side_effect = lambda _root, bone: bone
        self.presenter.authoring_coordinator = coordinator
        self.presenter.bone_data = {
            "structural": self.presenter._structural_ui_state(existing.flags)
        }

        self.mock_view.bone_name_jp_edit.text.return_value = "新しい名前"
        self.mock_view.bone_name_en_edit.text.return_value = "new_name"
        self.mock_view.deform_layer_spin.value.return_value = 2

        self.presenter.apply_changes()

        coordinator.read_bone_value.assert_called_once_with(
            self.test_model, 0, self.test_bone1
        )
        root, replacement = coordinator.update_bone.call_args[0]
        self.assertEqual(root, self.test_model)
        self.assertEqual(replacement.name, "新しい名前")
        self.assertEqual(replacement.name_english, "new_name")
        self.assertEqual(replacement.transform_layer, 2)


    def test_apply_says_when_the_rig_needs_a_reimport(self):
        """A grant change that the live rig cannot follow is named in the status."""
        self.presenter.current_bone, self.presenter.current_bone_index = self.test_bone1, 0
        existing = MmdBoneSpec("テストボーン1", index=0, maya_node=self.test_bone1)
        coordinator = Mock()
        coordinator.read_bone_value.return_value = existing
        coordinator.read_bone_for_edit.return_value = (existing, ())
        coordinator.update_bone.side_effect = lambda _root, bone: bone
        self.presenter.authoring_coordinator = coordinator
        self.mock_view.bone_name_jp_edit.text.return_value = existing.name
        self.mock_view.bone_name_en_edit.text.return_value = ""
        self.mock_view.rotation_grant_check.isChecked.return_value = True
        self.mock_view.deform_layer_spin.value.return_value = 0
        self.mock_view.grant_rate_spin.value.return_value = 0.5
        with patch.object(self.presenter, "_resolve_bone_reference", return_value=1), patch.object(
            self.presenter, "load_bone_properties"
        ), patch.object(self.presenter.app_state, "emit_status") as status:
            for matches, expected in ((True, "bone_changes_applied"), (False, "bone_changes_need_reimport")):
                coordinator.bone_matches_live_rig.return_value = matches
                self.presenter.bone_data = {"structural": None}
                self.presenter.apply_changes()
                status.assert_called_with(tr_message_format(expected, bone=self.test_bone1))

    def test_grant_settings_toggle(self):
        """付与設定のトグルテスト"""
        # 付与を有効化
        self.mock_view.rotation_grant_check.isChecked.return_value = True
        self.presenter.on_grant_toggled()
        self.mock_view.grant_settings_group.setVisible.assert_called_with(True)

        # 付与を無効化
        self.mock_view.rotation_grant_check.isChecked.return_value = False
        self.mock_view.move_grant_check.isChecked.return_value = False
        self.presenter.on_grant_toggled()
        self.mock_view.grant_settings_group.setVisible.assert_called_with(False)

    def test_filter_bones(self):
        """ボーン検索フィルタのテスト"""
        # リストアイテムのモックを作成
        mock_item1 = MagicMock()
        mock_item1.text.return_value = "1:テストボーン1（test_bone1） [test_bone1]"
        mock_item1.setHidden = MagicMock()

        mock_item2 = MagicMock()
        mock_item2.text.return_value = "2:テストボーン2（test_bone2） [test_bone2]"
        mock_item2.setHidden = MagicMock()

        self.presenter.bone_list_items = {
            self.test_bone1: mock_item1,
            self.test_bone2: mock_item2,
        }

        # "ボーン1"で検索
        self.presenter.filter_bones("ボーン1")

        # 1つ目は表示、2つ目は非表示
        mock_item1.setHidden.assert_called_with(False)
        mock_item2.setHidden.assert_called_with(True)

        # 空文字で検索（全て表示）
        self.presenter.filter_bones("")

        # 両方とも表示
        mock_item1.setHidden.assert_called_with(False)
        mock_item2.setHidden.assert_called_with(False)


if __name__ == "__main__":
    unittest.main()

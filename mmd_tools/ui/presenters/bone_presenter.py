import math
import struct
from collections.abc import Sequence
from dataclasses import replace
from typing import Protocol

from mmd_tools.adapters import MayaCmdsAdapter
from mmd_tools.core.bone_authoring import BoneResetPlan
from mmd_tools.core.model_authoring_spec import MmdBoneSpec
from ...core.logger import get_logger
from ...core.maya_attribute_utils import get_attribute
from ...core.maya_scene_utils import object_exists
from ...core.constants import (
    ATTR_MMD_BONE_NAME,
    ATTR_MMD_BONE_NAME_EN,
    ATTR_MMD_BONE_FLAGS,
    ATTR_MMD_DEFORM_LAYER,
    ATTR_MMD_IK_TARGET_INDEX,
    ATTR_MMD_IK_LOOP,
    ATTR_MMD_IK_LIMIT_ANGLE,
    ATTR_MMD_IK_LINKS,
    ATTR_MMD_GRANT_PARENT,
    ATTR_MMD_GRANT_PARENT_INDEX,
    ATTR_MMD_GRANT_RATE,
    ATTR_MMD_FIXED_AXIS,
    ATTR_MMD_LOCAL_X_AXIS,
    ATTR_MMD_LOCAL_Z_AXIS,
    ATTR_MMD_EXTERNAL_PARENT_KEY,
    ATTR_MMD_BONE_INDEX,
)
from ...core.pmx_data.bone import PmxBoneFlag
from ..qt_compat import (
    QListWidgetItem,
    Qt,
    QCheckBox,
    QTableWidgetItem,
    QTimer,
)
from .list_presenter_helpers import (
    apply_list_filter,
    format_indexed_node_label,
    maya_node_leaf_name,
    reload_for_current_model_change,
    select_existing_user_role_nodes,
    tr_message,
    tr_message_format,
)

logger = get_logger(__name__)


class BoneAuthoringCoordinator(Protocol):
    """Transactional semantic/binding boundary for Bone Tab registration."""

    def register_bone(self, model_root: str, bone: MmdBoneSpec) -> object: ...

    def capture_rest(self, model_root: str, bone_index: int, joint: str) -> MmdBoneSpec: ...

    def read_spec(self, model_root: str) -> object: ...

    def read_bone_value(self, model_root: str, bone_index: int, binding: str) -> MmdBoneSpec: ...

    def apply_bone_value_patch(self, model_root: str, bone: MmdBoneSpec) -> MmdBoneSpec: ...

    def replace_bone(
        self,
        model_root: str,
        bone: MmdBoneSpec,
        world_position: Sequence[float],
    ) -> object: ...

    def replace_bone_semantic(self, model_root: str, bone: MmdBoneSpec) -> object: ...

    def reindex_bones(self, model_root: str, ordered_indices: Sequence[int]) -> object: ...

    def unregister_bone(self, model_root: str, bone_index: int) -> object: ...

    def plan_bone_reset(self, model_root: str, requested_order=None) -> BoneResetPlan: ...

    def reset_bones(self, model_root: str, plan: BoneResetPlan, requested_order=None) -> object: ...


def _pmx_float(value):
    """Round to the single precision PMX stores.

    Imported scenes keep these values in float attributes, so an unrounded
    value would not read back equal and the edit would be rejected.
    """
    return struct.unpack("<f", struct.pack("<f", value))[0]


class BonePresenter:
    def __init__(
        self,
        view,
        app_state,
        maya_adapter=None,
        authoring_coordinator=None,
    ):
        self.view = view
        self.app_state = app_state
        self.maya_adapter = maya_adapter or MayaCmdsAdapter()
        self.authoring_coordinator = authoring_coordinator
        self.current_bone = None
        self.current_bone_index = None
        self._model_root_valid = False
        self._registered_indices = {}
        self._reindex_dirty = False
        self._pending_order = []
        self._reset_plan = None
        self._pending_refresh_generation = None
        self._last_refresh_generation = None
        self.bone_data = {}  # Store original bone data for reset
        self.bone_list_items = {}  # Map bone name to list item
        self.all_bones = []  # All bones list
        self.is_updating = False  # Prevent feedback loops
        self.connect_signals()
        self._update_authoring_actions()

        # 既に選択されているモデルがある場合はロード
        if self.app_state.current_model_root:
            # Qt のイベントループが安定してから実行
            QTimer.singleShot(100, self._load_initial_bones)

    def connect_signals(self):
        # ApplicationStateのシグナル
        self.app_state.current_model_changed.connect(self.on_current_model_changed)
        refresh_signal = getattr(self.app_state, "model_refresh_completed", None)
        if refresh_signal is not None and hasattr(refresh_signal, "connect"):
            refresh_signal.connect(self.on_model_refresh)

        # リストビューのシグナル
        self.view.bone_list.currentItemChanged.connect(self.on_bone_selected)
        self.view.bone_list.itemSelectionChanged.connect(self.on_selection_changed_maya)
        sync_button = getattr(self.view, "refresh_btn", None)
        if sync_button is None:
            # Keep injected pre-refresh test/integration views usable while
            # the production BoneTab exposes the canonical refresh entrypoint.
            sync_button = getattr(self.view, "sync_btn", None)
        if sync_button is not None:
            sync_button.clicked.connect(self.sync_bones)
        for button_name, handler in (
            ("reindex_up_btn", lambda: self.move_reindex(-1)),
            ("reindex_down_btn", lambda: self.move_reindex(1)),
        ):
            button = getattr(self.view, button_name, None)
            if button is not None:
                button.clicked.connect(handler)
        # Older injected views may still expose a separate reset button.  Do
        # not connect it when it aliases the unified sync button, otherwise a
        # single click would run two authoring entrypoints.
        if sync_button is None:
            legacy_reset = getattr(self.view, "reset_authoring_btn", None)
            if legacy_reset is not None:
                legacy_reset.clicked.connect(self.reset_authoring)
        self.view.search_edit.textChanged.connect(self.filter_bones)

        # ボーン選択ボタン
        self.view.select_ik_target_btn.clicked.connect(lambda: self.select_bone_dialog("ik_target"))
        self.view.select_grant_parent_btn.clicked.connect(lambda: self.select_bone_dialog("grant_parent"))

        # フラグチェックボックス
        self.view.ik_enabled_check.toggled.connect(self.on_ik_enabled_toggled)
        self.view.rotation_grant_check.toggled.connect(self.on_grant_toggled)
        self.view.move_grant_check.toggled.connect(self.on_grant_toggled)
        self.view.fixed_axis_check.toggled.connect(self.on_axis_toggled)
        self.view.local_axis_check.toggled.connect(self.on_axis_toggled)
        self.view.external_parent_check.toggled.connect(self.on_external_parent_toggled)
        # IKリンクテーブル
        self.view.add_ik_link_btn.clicked.connect(self.add_ik_link)
        self.view.remove_ik_link_btn.clicked.connect(self.remove_ik_link)
        self.view.move_up_btn.clicked.connect(lambda: self.move_ik_link(-1))
        self.view.move_down_btn.clicked.connect(lambda: self.move_ik_link(1))

        # 適用/リセットボタン
        self.view.apply_btn.clicked.connect(self.apply_changes)
        self.view.reset_btn.clicked.connect(self.reset_changes)

    def disconnect_signals(self):
        """Release presenter-owned resources when the owning window closes."""

    def on_current_model_changed(self, model_root):
        """現在のモデルが変更されたときの処理"""
        if getattr(self.app_state, "refreshing", False) is True:
            self.on_model_refresh(getattr(self.app_state, "refresh_generation", 0))
            return
        self._pending_refresh_generation = None
        self.current_bone = None
        self.current_bone_index = None
        self._model_root_valid = False
        self._registered_indices.clear()
        self._reindex_dirty = False
        self._pending_order = []
        self._reset_plan = None
        self._update_authoring_actions()
        reload_for_current_model_change(logger, "BonePresenter", model_root, self.load_bones)

    def on_model_refresh(self, generation):
        """Mark the list stale without replacing pending Bone UI work."""
        self._pending_refresh_generation = generation

    def _has_pending_refresh_work(self):
        if self._reindex_dirty or self._reset_plan is not None:
            return True
        return self._has_pending_detail_edit()

    def _has_pending_detail_edit(self):
        """Return whether the selected detail form contains unapplied edits."""
        if not self.current_bone or not self.bone_data:
            return False
        # The controls are a local work copy; comparing them is Maya-free.
        try:
            if self.view.bone_name_jp_edit.text() != self.bone_data.get("name_jp", ""):
                return True
            if self.view.bone_name_en_edit.text() != self.bone_data.get("name_en", ""):
                return True
            if self.view.deform_layer_spin.value() != self.bone_data.get("deform_layer"):
                return True
            if int(self._calculate_bone_flags(self.bone_data.get("flags", 0))) != int(
                self.bone_data.get("flags", 0)
            ):
                return True
            for key, names in (
                ("fixed_axis", ("fixed_axis_x_spin", "fixed_axis_y_spin", "fixed_axis_z_spin")),
                ("local_axis_x", ("local_x_axis_x_spin", "local_x_axis_y_spin", "local_x_axis_z_spin")),
                ("local_axis_z", ("local_z_axis_x_spin", "local_z_axis_y_spin", "local_z_axis_z_spin")),
            ):
                expected = self.bone_data.get(key)
                if expected is None:
                    continue
                values = tuple(getattr(self.view, name).value() for name in names)
                if values != tuple(expected):
                    return True
            return self._structural_ui_state(existing_flags=self.bone_data.get("flags", 0)) != self.bone_data.get(
                "structural"
            )
        except Exception:
            # If a local control cannot be inspected, retain the work copy
            # rather than risking a destructive refresh.
            return True

    def refresh_for_generation(self, generation):
        """Reload a visible tab once per generation when its work copy is clean."""
        if self._pending_refresh_generation != generation:
            if self._last_refresh_generation == generation:
                return True
            self.load_bones()
            self._last_refresh_generation = generation
            return True
        if self._has_pending_refresh_work():
            self._last_refresh_generation = generation
            return True
        self.load_bones()
        self._pending_refresh_generation = None
        self._last_refresh_generation = generation
        return True

    def load_bones(self):
        """ボーンリストをロード"""
        if self._pending_refresh_generation is not None and self._has_pending_refresh_work():
            return
        self._last_refresh_generation = getattr(self.app_state, "refresh_generation", 0)
        self._pending_refresh_generation = None
        self.view.bone_list.clear()
        self.bone_list_items.clear()
        self.all_bones.clear()
        self.current_bone = None
        self.current_bone_index = None
        self._model_root_valid = False
        self._registered_indices.clear()
        self._reindex_dirty = False
        self._pending_order = []
        self._reset_plan = None
        self.view.set_bone_details_enabled(False)

        current_model_root = self.app_state.current_model_root
        logger.debug(f"Current model root: {current_model_root}")

        if not current_model_root or not self.maya_adapter.object_exists(current_model_root):
            logger.warning(f"Model root does not exist: {current_model_root}")
            self._update_authoring_actions()
            return
        self._model_root_valid = True
        self._update_authoring_actions()

        # ジョイントを検索する複数の方法を試す
        # Store canonical DAG paths in rows.  Short joint names can differ from
        # the coordinator's binding identity and make a valid UI selection
        # fail its narrow selected-bone transaction.
        joints = self.maya_adapter.list_relatives(
            current_model_root,
            allDescendents=True,
            type="joint",
            fullPath=True,
        ) or []
        logger.debug(f"Found {len(joints)} joints using listRelatives")

        # もしジョイントが見つからない場合、別の方法を試す
        if not joints:
            # ルートノードの子を確認
            children = self.maya_adapter.list_relatives(
                current_model_root, children=True, fullPath=True
            ) or []
            logger.debug(f"Direct children of root: {children}")

            # 全ての子孫を取得してジョイントをフィルタ
            all_descendants = self.maya_adapter.list_relatives(
                current_model_root, allDescendents=True, fullPath=True
            ) or []
            joints = [node for node in all_descendants if self.maya_adapter.node_type(node) == "joint"]
            logger.debug(f"Found {len(joints)} joints using nodeType filter from {len(all_descendants)} descendants")

        if not joints:
            logger.info("No bones found in the model")
            return

        # mmd_bone_indexでソート
        joints_with_index = []
        for joint in joints:
            bone_index = get_attribute(joint, ATTR_MMD_BONE_INDEX)
            if type(bone_index) is int and bone_index >= 0:
                self._registered_indices[joint] = bone_index
            joints_with_index.append((joint, bone_index))

        # インデックスでソート（インデックスがない場合は最後に）
        joints_with_index.sort(key=lambda x: x[1] if x[1] is not None and x[1] >= 0 else float("inf"))

        # ソートされたジョイントリストを作成
        sorted_joints = [joint for joint, _ in joints_with_index]

        # ボーンをリストに追加
        self.all_bones = sorted_joints
        self._pending_order = [joint for joint in sorted_joints if joint in self._registered_indices]
        for idx, joint in enumerate(sorted_joints):
            # ボーン情報を取得
            name_jp = get_attribute(joint, ATTR_MMD_BONE_NAME)
            name_en = get_attribute(joint, ATTR_MMD_BONE_NAME_EN)
            bone_index = get_attribute(joint, ATTR_MMD_BONE_INDEX)

            index_label = bone_index if bone_index is not None and bone_index >= 0 else "-"
            display_text = format_indexed_node_label(index_label, name_jp, joint, name_en)

            item = QListWidgetItem(display_text)
            item.setData(Qt.UserRole, joint)  # 実際のジョイント名を保存
            item.setToolTip(display_text)
            self.view.bone_list.addItem(item)
            self.bone_list_items[joint] = item
        self._update_authoring_actions()

        logger.debug(f"Loaded {len(joints)} bones for model: {current_model_root}")

    def _load_initial_bones(self):
        """Load the deferred constructor projection unless activation did it first."""
        if self._pending_refresh_generation is not None:
            return
        generation = getattr(self.app_state, "refresh_generation", 0)
        if self._last_refresh_generation == generation:
            return
        self.load_bones()

    def _get_bone_type(self, joint):
        """ボーンのタイプを判定"""
        flags = self._get_bone_flags(joint)

        if flags & PmxBoneFlag.IK:
            return "IK"
        elif flags & PmxBoneFlag.GRANT_PARENT_ROTATE or flags & PmxBoneFlag.GRANT_PARENT_MOVE:
            return "付与"
        elif flags & PmxBoneFlag.DEFORM_AFTER_PHYSICS:
            return "物理後"
        else:
            return "通常"

    def _get_bone_flags(self, joint):
        """Return a safe PMX flag value for a joint.

        Imported or user-created joints can exist briefly without the custom
        ``mmd_bone_flags`` attribute.  The UI should treat that state as a
        normal, unflagged bone instead of raising while a row is selected.
        """
        raw_flags = get_attribute(joint, ATTR_MMD_BONE_FLAGS)
        if raw_flags is None:
            return PmxBoneFlag(0)
        try:
            return PmxBoneFlag(int(raw_flags))
        except (TypeError, ValueError):
            logger.warning(f"Invalid bone flags on {joint!r}: {raw_flags!r}; using 0")
            return PmxBoneFlag(0)

    def filter_bones(self, text):
        """ボーンを検索フィルタリング"""
        apply_list_filter(
            self.bone_list_items.values(),
            text,
            self._bone_filter_terms,
        )

    def _bone_filter_terms(self, item):
        """Return searchable terms for a bone list item."""
        joint = item.data(Qt.UserRole)
        return (
            item.text(),
            joint,
            get_attribute(joint, ATTR_MMD_BONE_NAME) if joint else "",
            get_attribute(joint, ATTR_MMD_BONE_NAME_EN) if joint else "",
        )

    def on_bone_selected(self, current, previous):
        """ボーンが選択されたときの処理"""
        if not current:
            self.current_bone = None
            self.current_bone_index = None
            self.view.set_bone_details_enabled(False)
            self._update_authoring_actions()
            return

        self.current_bone = current.data(Qt.UserRole)
        if not self.current_bone or not object_exists(self.current_bone):
            self.current_bone_index = None
            self.view.set_bone_details_enabled(False)
            self._update_authoring_actions()
            return

        self.current_bone_index = self._registered_indices.get(self.current_bone)

        logger.debug(f"Selected bone: {self.current_bone}")
        self.view.set_bone_details_enabled(True)
        self._update_authoring_actions()
        self.load_bone_properties()

    def _update_authoring_actions(self):
        available = self._authoring_available() and self._model_root_valid
        registered = available and type(self.current_bone_index) is int
        translate = getattr(self.view, "tr", None)
        if callable(translate):
            reason_unavailable = translate("authoring_unavailable", "tooltips")
            reason_selection = translate("authoring_selection_required", "tooltips")
        else:
            reason_unavailable = "Authoring coordinator is not available"
            reason_selection = "Select an item first"
        for button_name, enabled, reason, reason_key in (
            ("reindex_up_btn", registered, "" if registered else (reason_selection if available else reason_unavailable), "" if registered else ("authoring_selection_required" if available else "authoring_unavailable")),
            ("reindex_down_btn", registered, "" if registered else (reason_selection if available else reason_unavailable), "" if registered else ("authoring_selection_required" if available else "authoring_unavailable")),
            # Compatibility for injected legacy views; BoneTab no longer
            # creates these individual-operation buttons.
            ("register_joint_btn", False, reason_unavailable, "authoring_unavailable"),
            ("capture_rest_btn", False, reason_unavailable, "authoring_unavailable"),
            ("apply_reindex_btn", False, reason_unavailable, "authoring_unavailable"),
            ("unregister_btn", False, reason_unavailable, "authoring_unavailable"),
        ):
            button = getattr(self.view, button_name, None)
            if button is not None:
                set_reason = getattr(button, "set_disabled_reason", None)
                if callable(set_reason):
                    set_reason(reason, reason_key)
                button.setEnabled(bool(enabled))
        sync_button = getattr(self.view, "refresh_btn", None)
        if sync_button is None:
            sync_button = getattr(self.view, "sync_btn", None)
        if sync_button is not None:
            set_reason = getattr(sync_button, "set_disabled_reason", None)
            if callable(set_reason):
                set_reason(
                    "" if available else reason_unavailable,
                    "" if available else "authoring_unavailable",
                )
            sync_button.setEnabled(bool(available))
        for legacy_name in ("sync_btn", "reset_authoring_btn"):
            button = getattr(self.view, legacy_name, None)
            if button is None or button is sync_button:
                continue
            button.setEnabled(bool(available))

    def _authoring_available(self):
        if self.authoring_coordinator is None:
            return False
        if not all(
            callable(getattr(self.authoring_coordinator, method, None))
            for method in ("read_spec", "replace_bone_semantic")
        ):
            return False
        return all(
            callable(getattr(self.authoring_coordinator, method, None))
            for method in ("plan_bone_reset", "reset_bones")
        ) or all(
            callable(getattr(self.authoring_coordinator, method, None))
            for method in ("register_bone", "capture_rest", "reindex_bones", "unregister_bone")
        )

    def _authoring_root(self):
        root = self.app_state.current_model_root
        if not root or not self.maya_adapter.object_exists(root):
            self._model_root_valid = False
            self._update_authoring_actions()
            self.app_state.emit_status(tr_message("bone_authoring_root_missing"))
            return None
        if not self._authoring_available():
            self.app_state.emit_status(tr_message("bone_authoring_unavailable"))
            return None
        self._model_root_valid = True
        return root

    def _run_authoring(self, operation, *args):
        root = self._authoring_root()
        if root is None:
            return False
        try:
            getattr(self.authoring_coordinator, operation)(root, *args)
        except Exception as exc:
            logger.error("Bone authoring %s failed", operation, exc_info=True)
            self.app_state.emit_status(
                tr_message_format("bone_authoring_failed", operation=operation, error=str(exc))
            )
            return False
        self.load_bones()
        self.app_state.emit_status(tr_message(f"bone_{operation}_succeeded"))
        return True

    def register_selected_joint(self):
        """Register exactly one selected Maya joint and append its row."""
        try:
            selected = tuple(
                self.maya_adapter.ls(selection=True, type="joint", long=True) or ()
            )
        except Exception:
            selected = ()
        if len(selected) != 1:
            self.app_state.emit_status(tr_message("bone_register_selection_required"))
            return False
        joint = selected[0]
        root = self._authoring_root()
        if root is None:
            return False
        try:
            result = self.authoring_coordinator.register_selected_joint(root, joint)
        except Exception as exc:
            logger.error("Bone authoring register_selected_joint failed", exc_info=True)
            self.app_state.emit_status(
                tr_message_format(
                    "bone_authoring_failed", operation="register_selected_joint", error=str(exc)
                )
            )
            return False
        if not isinstance(result, MmdBoneSpec) or not result.binding_identity:
            self.app_state.emit_status(
                tr_message_format(
                    "bone_authoring_failed",
                    operation="register_selected_joint",
                    error="invalid registered bone result",
                )
            )
            return False
        binding = result.binding_identity
        item = QListWidgetItem(
            format_indexed_node_label(result.index, result.name, binding, result.name_english)
        )
        item.setData(Qt.UserRole, binding)
        item.setToolTip(binding)
        self.view.bone_list.addItem(item)
        self.bone_list_items[binding] = item
        self.all_bones.append(binding)
        self._registered_indices[binding] = result.index
        self._pending_order.append(binding)
        self.current_bone = binding
        self.current_bone_index = result.index
        self.view.bone_list.setCurrentItem(item)
        self.view.set_bone_details_enabled(True)
        self._update_authoring_actions()
        self.app_state.emit_status(tr_message("bone_register_selected_joint_succeeded"))
        return result

    def capture_rest(self):
        """Capture rest separately for the currently registered bone."""
        if type(self.current_bone_index) is not int or not self.current_bone:
            self.app_state.emit_status(tr_message("bone_registered_selection_required"))
            return False
        root = self._authoring_root()
        if root is None:
            return False
        try:
            result = self.authoring_coordinator.capture_rest(
                root, self.current_bone_index, self.current_bone
            )
        except Exception as exc:
            logger.error("Bone authoring capture_rest failed", exc_info=True)
            self.app_state.emit_status(
                tr_message_format("bone_authoring_failed", operation="capture_rest", error=str(exc))
            )
            return False
        self._update_selected_row_after_patch(result)
        self.app_state.emit_status(tr_message("bone_capture_rest_succeeded"))
        return result

    def move_reindex(self, direction):
        """Move one registered row in the explicit pending reindex order."""
        if type(self.current_bone_index) is not int or direction not in (-1, 1):
            return False
        row = self.view.bone_list.currentRow()
        target = row + direction
        if row < 0 or target < 0 or target >= len(self.all_bones):
            return False
        target_bone = self.all_bones[target]
        if target_bone not in self._registered_indices:
            return False
        item = self.view.bone_list.takeItem(row)
        self.view.bone_list.insertItem(target, item)
        self.view.bone_list.setCurrentItem(item)
        bone = self.all_bones.pop(row)
        self.all_bones.insert(target, bone)
        self._pending_order = [item for item in self.all_bones if item in self._registered_indices]
        self._reindex_dirty = True
        self._update_authoring_actions()
        self.app_state.emit_status(tr_message("bone_reindex_pending"))
        return True

    def sync_bones(self):
        """Refresh or apply a scene-authoritative bone synchronization plan."""
        root = self._authoring_root()
        if root is None:
            return False
        if self._has_pending_detail_edit():
            self.app_state.emit_status(tr_message("bone_sync_pending_edits"))
            return False
        requested = tuple(self._pending_order or [item for item in self.all_bones if item in self._registered_indices])
        try:
            if not callable(getattr(self.authoring_coordinator, "plan_bone_reset", None)):
                # Legacy injected presenters are kept operational for external
                # integrations. Production BoneTab always takes the planner
                # path above and therefore has a no-write refresh branch.
                ordered_indices = tuple(self._registered_indices[item] for item in requested)
                return bool(self.authoring_coordinator.reindex_bones(root, ordered_indices))
            self._reset_plan = None
            plan = self._plan_reset(root)
            if plan is None:
                return False
            if plan.blockers:
                self.app_state.emit_status(
                    tr_message_format("bone_reset_blocked", blockers="; ".join(plan.blockers))
                )
                return False
            diff = plan.diff
            if not any(diff.values()):
                selected = self.current_bone
                self._reset_plan = None
                self.load_bones()
                self._restore_bone_selection(selected)
                self.app_state.emit_status(tr_message("bone_sync_no_changes"))
                return True
            if not self._confirm_bone_sync(plan):
                self._reset_plan = None
                self.app_state.emit_status(tr_message("bone_sync_cancelled"))
                return False
            selected = self.current_bone
            result = self.authoring_coordinator.reset_bones(root, plan)
        except Exception as exc:
            logger.error("Bone authoring reset failed", exc_info=True)
            self.app_state.emit_status(
                tr_message_format("bone_authoring_failed", operation="reset", error=str(exc))
            )
            return False
        self._reindex_dirty = False
        self._reset_plan = None
        self.load_bones()
        self._restore_bone_selection(selected)
        diff = plan.diff
        self.app_state.emit_status(
            tr_message_format(
                "bone_reset_succeeded",
                added=diff["added"], removed=diff["removed"], rest=diff["rest_updated"],
            )
        )
        return result

    def reset_authoring(self):
        """Compatibility alias for the unified Bone Tab synchronization action."""

        return self.sync_bones()

    def _plan_reset(self, root=None):
        """Build and display the immutable reset diff without applying it."""
        root = root or self._authoring_root()
        if root is None:
            return None
        requested = tuple(self._pending_order or [item for item in self.all_bones if item in self._registered_indices])
        plan = self.authoring_coordinator.plan_bone_reset(root, requested_order=requested)
        self._reset_plan = plan
        warning_text = "; ".join(plan.warnings)
        label = getattr(self.view, "animation_warning_label", None)
        if label is not None:
            label.setText(warning_text)
            label.setVisible(bool(warning_text))
        return plan

    def _confirm_bone_sync(self, plan):
        """Ask for explicit confirmation only when the plan mutates the scene."""
        from ..qt_compat import QMessageBox

        diff = plan.diff
        details = (
            f"added={diff['added']}, removed={diff['removed']}, "
            f"rest={diff['rest_updated']}, reindexed={diff['reindexed']}"
        )
        if plan.added_bindings:
            details += "\nadded bindings: " + ", ".join(plan.added_bindings)
        if plan.removed_bindings:
            details += "\nremoved bindings: " + ", ".join(plan.removed_bindings)
        if plan.rest_updated_indices:
            details += "\nrest indices: " + ", ".join(
                str(index) for index in plan.rest_updated_indices
            )
        if plan.warnings:
            details += "\nwarnings: " + "; ".join(plan.warnings)
        reply = QMessageBox.question(
            self.view,
            tr_message("bone_sync_confirm_title"),
            tr_message_format("bone_sync_confirm", details=details),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def _restore_bone_selection(self, binding):
        """Restore a still-existing canonical binding, or clear it safely."""
        if not binding:
            return
        item = self.bone_list_items.get(binding)
        if item is not None:
            self.view.bone_list.setCurrentItem(item)
            return
        clear = getattr(self.view.bone_list, "clearSelection", None)
        if callable(clear):
            clear()
        self.current_bone = None
        self.current_bone_index = None
        self.view.set_bone_details_enabled(False)


    def unregister_bone(self):
        """Confirm and unregister the current semantic bone."""
        if type(self.current_bone_index) is not int:
            self.app_state.emit_status(tr_message("bone_registered_selection_required"))
            return False
        from ..qt_compat import QMessageBox

        reply = QMessageBox.question(
            self.view,
            tr_message("bone_unregister_title"),
            tr_message("bone_unregister_confirm"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False
        return self._run_authoring("unregister_bone", self.current_bone_index)

    def on_selection_changed_maya(self):
        """リスト選択が変更されたときにMayaでも選択する"""
        if self.is_updating:
            return

        select_existing_user_role_nodes(
            self.view.bone_list,
            self.maya_adapter,
            Qt.UserRole,
            exists=object_exists,
            logger=logger,
            label="joints",
        )

    def load_bone_properties(self):
        """選択されたボーンのプロパティをロード"""
        if not self.current_bone:
            return

        self.is_updating = True
        try:
            # 基本情報
            self.view.bone_name_jp_edit.setText(get_attribute(self.current_bone, ATTR_MMD_BONE_NAME))
            self.view.bone_name_en_edit.setText(get_attribute(self.current_bone, ATTR_MMD_BONE_NAME_EN))

            # 親ボーン
            parent = self.maya_adapter.list_relatives(
                self.current_bone,
                parent=True,
                type="joint",
                fullPath=True,
            )
            self._set_reference_edit(self.view.parent_bone_edit, parent[0] if parent else "")

            # 変形階層
            self.view.deform_layer_spin.setValue(get_attribute(self.current_bone, ATTR_MMD_DEFORM_LAYER))

            # ボーンフラグ
            flags = self._get_bone_flags(self.current_bone)

            # 基本フラグ
            self.view.rotatable_check.setChecked(bool(flags & PmxBoneFlag.ROTATABLE))
            self.view.movable_check.setChecked(bool(flags & PmxBoneFlag.MOVABLE))
            self.view.visible_check.setChecked(bool(flags & PmxBoneFlag.DISPLAY))
            self.view.enabled_check.setChecked(bool(flags & PmxBoneFlag.OPERATABLE))

            # 特殊フラグ
            self.view.after_physics_check.setChecked(bool(flags & PmxBoneFlag.DEFORM_AFTER_PHYSICS))
            self.view.external_parent_check.setChecked(bool(flags & PmxBoneFlag.EXTERNAL_PARENT_DEFORM))

            # IK設定
            self.view.ik_enabled_check.setChecked(bool(flags & PmxBoneFlag.IK))
            self._load_ik_settings()

            # 付与設定
            self.view.rotation_grant_check.setChecked(bool(flags & PmxBoneFlag.GRANT_PARENT_ROTATE))
            self.view.move_grant_check.setChecked(bool(flags & PmxBoneFlag.GRANT_PARENT_MOVE))
            self._load_grant_settings()

            # 軸制限
            self.view.fixed_axis_check.setChecked(bool(flags & PmxBoneFlag.AXIS_FIXED))
            self.view.local_axis_check.setChecked(bool(flags & PmxBoneFlag.LOCAL_AXIS))
            self._load_axis_settings()

            # 外部親
            if flags & PmxBoneFlag.EXTERNAL_PARENT_DEFORM:
                key = get_attribute(self.current_bone, ATTR_MMD_EXTERNAL_PARENT_KEY)
                self.view.external_parent_key_spin.setValue(key)

            # 初期状態の表示/非表示を設定
            self.on_grant_toggled()
            self.on_axis_toggled()
            self.on_external_parent_toggled(self.view.external_parent_check.isChecked())

            # データを保存（リセット用）
            self._store_bone_data()

        finally:
            self.is_updating = False

    def _load_ik_settings(self):
        """IK設定をロード"""
        if not self.view.ik_enabled_check.isChecked():
            self.view.ik_settings_group.setVisible(False)
            self.view.ik_links_group.setVisible(False)
            self._set_reference_edit(self.view.ik_target_edit, "")
            return

        self.view.ik_settings_group.setVisible(True)
        self.view.ik_links_group.setVisible(True)

        # IKターゲット
        ik_target_index = get_attribute(self.current_bone, ATTR_MMD_IK_TARGET_INDEX)
        ik_target = (
            self.all_bones[ik_target_index]
            if isinstance(ik_target_index, int) and 0 <= ik_target_index < len(self.all_bones)
            else ""
        )
        self._set_reference_edit(self.view.ik_target_edit, ik_target)

        # IKループ回数
        ik_loop = get_attribute(self.current_bone, ATTR_MMD_IK_LOOP)
        self.view.ik_loop_spin.setValue(ik_loop)

        # 制限角度（ラジアンから度に変換）
        ik_limit_rad = get_attribute(self.current_bone, ATTR_MMD_IK_LIMIT_ANGLE)
        ik_limit_deg = math.degrees(ik_limit_rad)
        self.view.ik_limit_angle_spin.setValue(ik_limit_deg)

        # IKリンクをロード
        self._load_ik_links()

    def _load_ik_links(self):
        """IKリンクをロード"""
        self.view.ik_links_table.setRowCount(0)

        # IKリンクデータを取得
        ik_links = self._get_attr_safe(self.current_bone, ATTR_MMD_IK_LINKS, [])
        logger.debug(f"Loading IK links for {self.current_bone}: {ik_links}")

        for link_data in ik_links:
            if isinstance(link_data, dict):
                bone_index = link_data.get("bone", "")
                logger.debug(f"Processing IK link with bone index: {bone_index}")

                # ボーンインデックスから実際のボーン名を取得
                if isinstance(bone_index, int) and bone_index < len(self.all_bones):
                    bone_name = self.all_bones[bone_index]
                else:
                    bone_name = str(bone_index)

                self._add_ik_link_row(
                    bone_name,
                    link_data.get("limit_enabled", False),
                    link_data.get("lower_limit", [0.0, 0.0, 0.0]),
                    link_data.get("upper_limit", [0.0, 0.0, 0.0]),
                )

    def _add_ik_link_row(self, bone_name, limit_enabled, lower_limit, upper_limit):
        """IKリンクテーブルに行を追加"""
        row = self.view.ik_links_table.rowCount()
        self.view.ik_links_table.insertRow(row)

        # ボーン名
        identity = bone_name if bone_name and object_exists(bone_name) else None
        bone_item = QTableWidgetItem(self._get_bone_display_name(bone_name))
        bone_item.setData(Qt.UserRole, identity)
        bone_item.setToolTip(str(identity or ""))
        self.view.ik_links_table.setItem(row, 0, bone_item)

        # 角度制限チェックボックス
        limit_check = QCheckBox()
        limit_check.setChecked(limit_enabled)
        self.view.ik_links_table.setCellWidget(row, 1, limit_check)

        # 下限
        for i, value in enumerate(lower_limit[:3]):
            item = QTableWidgetItem(f"{math.degrees(value):.1f}")
            self.view.ik_links_table.setItem(row, 2 + i, item)

        # 上限
        for i, value in enumerate(upper_limit[:3]):
            item = QTableWidgetItem(f"{math.degrees(value):.1f}")
            self.view.ik_links_table.setItem(row, 5 + i, item)

    def _load_grant_settings(self):
        """付与設定をロード"""
        grant_enabled = self.view.rotation_grant_check.isChecked() or self.view.move_grant_check.isChecked()
        self.view.grant_settings_group.setVisible(grant_enabled)

        if not grant_enabled:
            self._set_reference_edit(self.view.grant_parent_edit, "")
            return

        # 付与親
        grant_parent_index = get_attribute(self.current_bone, ATTR_MMD_GRANT_PARENT_INDEX)
        grant_parent = (
            self.all_bones[grant_parent_index]
            if isinstance(grant_parent_index, int)
            and 0 <= grant_parent_index < len(self.all_bones)
            else get_attribute(self.current_bone, ATTR_MMD_GRANT_PARENT)
        )
        self._set_reference_edit(self.view.grant_parent_edit, grant_parent)

        # 付与率
        grant_rate = get_attribute(self.current_bone, ATTR_MMD_GRANT_RATE)
        self.view.grant_rate_spin.setValue(grant_rate)

        # ローカル付与
        flags = self._get_bone_flags(self.current_bone)
        self.view.local_grant_check.setChecked(bool(flags & 0x0080))

    def _load_axis_settings(self):
        """軸制限設定をロード"""
        # 軸固定
        self.view.fixed_axis_group.setVisible(self.view.fixed_axis_check.isChecked())
        if self.view.fixed_axis_check.isChecked():
            fixed_axis = self._get_attr_safe(self.current_bone, ATTR_MMD_FIXED_AXIS, [0.0, 0.0, 1.0])
            # リストまたはタプルであることを確認
            if isinstance(fixed_axis, (list, tuple)) and len(fixed_axis) >= 3:
                self.view.fixed_axis_x_spin.setValue(float(fixed_axis[0]))
                self.view.fixed_axis_y_spin.setValue(float(fixed_axis[1]))
                self.view.fixed_axis_z_spin.setValue(float(fixed_axis[2]))
            else:
                # デフォルト値を使用
                self.view.fixed_axis_x_spin.setValue(0.0)
                self.view.fixed_axis_y_spin.setValue(0.0)
                self.view.fixed_axis_z_spin.setValue(1.0)

        # ローカル軸
        self.view.local_axis_group.setVisible(self.view.local_axis_check.isChecked())
        if self.view.local_axis_check.isChecked():
            local_x = get_attribute(self.current_bone, ATTR_MMD_LOCAL_X_AXIS)
            if local_x is None:
                local_x = [1.0, 0.0, 0.0]

            local_z = get_attribute(self.current_bone, ATTR_MMD_LOCAL_Z_AXIS)
            if local_z is None:
                local_z = [0.0, 0.0, 1.0]

            # リストまたはタプルであることを確認し、リストに変換
            if isinstance(local_x, (list, tuple)):
                local_x = list(local_x)
            else:
                logger.warning(f"local_x is not a list or tuple: {type(local_x)}")
                local_x = [1.0, 0.0, 0.0]

            if isinstance(local_z, (list, tuple)):
                local_z = list(local_z)
            else:
                logger.warning(f"local_z is not a list or tuple: {type(local_z)}")
                local_z = [0.0, 0.0, 1.0]

            # 各要素を個別に取得して型を確認
            x_val = float(local_x[0]) if len(local_x) > 0 else 1.0
            y_val = float(local_x[1]) if len(local_x) > 1 else 0.0
            z_val = float(local_x[2]) if len(local_x) > 2 else 0.0

            self.view.local_x_axis_x_spin.setValue(x_val)
            self.view.local_x_axis_y_spin.setValue(y_val)
            self.view.local_x_axis_z_spin.setValue(z_val)

            x_val = float(local_z[0]) if len(local_z) > 0 else 0.0
            y_val = float(local_z[1]) if len(local_z) > 1 else 0.0
            z_val = float(local_z[2]) if len(local_z) > 2 else 1.0

            self.view.local_z_axis_x_spin.setValue(x_val)
            self.view.local_z_axis_y_spin.setValue(y_val)
            self.view.local_z_axis_z_spin.setValue(z_val)

    def _store_bone_data(self):
        """現在のボーンデータを保存（リセット用）"""
        if not self.current_bone:
            return

        self.bone_data = {
            "name_jp": self.view.bone_name_jp_edit.text(),
            "name_en": self.view.bone_name_en_edit.text(),
            "deform_layer": self.view.deform_layer_spin.value(),
            "flags": int(self._get_bone_flags(self.current_bone)),
            "structural": self._structural_ui_state(),
            "all_settings": self._gather_all_settings(),
            "fixed_axis": self._axis_values("fixed_axis_x_spin", "fixed_axis_y_spin", "fixed_axis_z_spin"),
            "local_axis_x": self._axis_values("local_x_axis_x_spin", "local_x_axis_y_spin", "local_x_axis_z_spin"),
            "local_axis_z": self._axis_values("local_z_axis_x_spin", "local_z_axis_y_spin", "local_z_axis_z_spin"),
        }

    def _axis_values(self, *names):
        """Capture one axis vector from controls without querying Maya."""
        try:
            return tuple(getattr(self.view, name).value() for name in names)
        except Exception:
            return None

    def select_bone_dialog(self, target_type):
        """ボーン選択ダイアログを表示"""
        # 簡易的な実装：現在のMaya選択を使用
        selected = self.maya_adapter.ls(selection=True, type="joint", long=True)
        if not selected:
            self.app_state.emit_status(tr_message("select_joint"))
            return

        bone = selected[0]
        if target_type == "ik_target":
            self._set_reference_edit(self.view.ik_target_edit, bone)
        elif target_type == "grant_parent":
            self._set_reference_edit(self.view.grant_parent_edit, bone)

    def _is_descendant(self, parent, child):
        """childがparentの子孫かどうかをチェック"""
        if not parent or not child:
            return False

        descendants = self.maya_adapter.list_relatives(parent, allDescendents=True, type="joint") or []
        return child in descendants

    def on_ik_enabled_toggled(self, checked):
        """IK有効化トグル時の処理"""
        self.view.ik_settings_group.setVisible(checked)
        self.view.ik_links_group.setVisible(checked)

    def on_grant_toggled(self):
        """付与設定トグル時の処理"""
        enabled = self.view.rotation_grant_check.isChecked() or self.view.move_grant_check.isChecked()
        self.view.grant_settings_group.setVisible(enabled)

    def on_axis_toggled(self):
        """軸制限トグル時の処理"""
        self.view.fixed_axis_group.setVisible(self.view.fixed_axis_check.isChecked())
        self.view.local_axis_group.setVisible(self.view.local_axis_check.isChecked())

    def on_external_parent_toggled(self, checked):
        """外部親変形トグル時の処理"""
        self.view.external_parent_key_label.setVisible(checked)
        self.view.external_parent_key_spin.setVisible(checked)

    def add_ik_link(self):
        """IKリンクを追加"""
        selected = self.maya_adapter.ls(selection=True, type="joint", long=True)
        if not selected:
            self.app_state.emit_status(tr_message("select_joint_for_ik_link"))
            return

        bone = selected[0]
        self._add_ik_link_row(bone, False, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0])

    def remove_ik_link(self):
        """選択されたIKリンクを削除"""
        current_row = self.view.ik_links_table.currentRow()
        if current_row >= 0:
            self.view.ik_links_table.removeRow(current_row)

    def move_ik_link(self, direction):
        """IKリンクの順序を変更"""
        current_row = self.view.ik_links_table.currentRow()
        if current_row < 0:
            return

        new_row = current_row + direction
        if new_row < 0 or new_row >= self.view.ik_links_table.rowCount():
            return

        # 行データを保存
        row_data = []
        for col in range(self.view.ik_links_table.columnCount()):
            if col == 1:  # チェックボックス
                widget = self.view.ik_links_table.cellWidget(current_row, col)
                row_data.append(widget.isChecked() if widget else False)
            else:
                item = self.view.ik_links_table.item(current_row, col)
                row_data.append(
                    (
                        item.text() if item else "",
                        item.data(Qt.UserRole) if item else None,
                        item.toolTip() if item else "",
                    )
                )

        # 行を削除して新しい位置に挿入
        self.view.ik_links_table.removeRow(current_row)
        self.view.ik_links_table.insertRow(new_row)

        # データを復元
        for col, data in enumerate(row_data):
            if col == 1:  # チェックボックス
                check = QCheckBox()
                check.setChecked(data)
                self.view.ik_links_table.setCellWidget(new_row, col, check)
            else:
                text, identity, tooltip = data
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, identity)
                item.setToolTip(tooltip)
                self.view.ik_links_table.setItem(new_row, col, item)

        # 選択を維持
        self.view.ik_links_table.setCurrentCell(new_row, 0)

    def apply_changes(self):
        """Apply selected value edits narrowly; keep structural edits on full route."""
        if not self.current_bone or not self.maya_adapter.object_exists(self.current_bone):
            return

        try:
            root = self._authoring_root()
            if root is None or type(self.current_bone_index) is not int:
                return
            selected_reader = getattr(self.authoring_coordinator, "read_bone_value", None)
            selected_writer = getattr(self.authoring_coordinator, "apply_bone_value_patch", None)
            if callable(selected_reader) and callable(selected_writer):
                existing = selected_reader(root, self.current_bone_index, self.current_bone)
                if not isinstance(existing, MmdBoneSpec):
                    existing = None
            if callable(selected_reader) and callable(selected_writer) and isinstance(existing, MmdBoneSpec):
                ui_flags = self._calculate_bone_flags(existing.flags)
                structural_mask = int(
                    PmxBoneFlag.CONNECT_BONE
                    | PmxBoneFlag.IK
                    | PmxBoneFlag.LOCAL
                    | PmxBoneFlag.GRANT_PARENT_ROTATE
                    | PmxBoneFlag.GRANT_PARENT_MOVE
                    | PmxBoneFlag.EXTERNAL_PARENT_DEFORM
                )
                value_mask = int(
                    PmxBoneFlag.ROTATABLE
                    | PmxBoneFlag.MOVABLE
                    | PmxBoneFlag.DISPLAY
                    | PmxBoneFlag.OPERATABLE
                    | PmxBoneFlag.AXIS_FIXED
                    | PmxBoneFlag.LOCAL_AXIS
                    | PmxBoneFlag.DEFORM_AFTER_PHYSICS
                )
                structural_changed = (
                    (int(existing.flags) ^ int(ui_flags)) & structural_mask
                ) or (
                    (int(existing.flags) ^ int(ui_flags)) & ~(structural_mask | value_mask)
                ) or self._structural_ui_state() != self.bone_data.get("structural")
                if not structural_changed:
                    flags = (int(existing.flags) & ~value_mask) | (int(ui_flags) & value_mask)
                    replacement = replace(
                        existing,
                        name=self.view.bone_name_jp_edit.text(),
                        name_english=self.view.bone_name_en_edit.text(),
                        transform_layer=self.view.deform_layer_spin.value(),
                        flags=flags,
                        **self._axis_fields_from_view(flags, existing),
                    )
                    result = selected_writer(root, replacement)
                    self._update_selected_row_after_patch(result)
                    logger.info("Applied narrow value changes to bone '%s'", self.current_bone)
                    self.app_state.emit_status(
                        tr_message_format("bone_changes_applied", bone=self.current_bone)
                    )
                    return

            spec = self.authoring_coordinator.read_spec(root)
            existing = next(
                (bone for bone in spec.bones if bone.index == self.current_bone_index),
                None,
            )
            if existing is None or existing.binding_identity != self.current_bone:
                raise ValueError("selected bone is not the current registered binding")

            # Position, connect target, and tail offset are derived/restored by
            # Reset and persisted authoring metadata.  Normal Apply only edits
            # the explicitly semantic UI fields and carries those values over.
            flags = self._calculate_bone_flags(existing.flags)
            loaded = self.bone_data.get("structural") or {}

            grant_enabled = bool(
                flags & (PmxBoneFlag.GRANT_PARENT_ROTATE | PmxBoneFlag.GRANT_PARENT_MOVE)
            )
            grant_parent_index = (
                self._resolve_bone_reference(
                    spec,
                    self.view.grant_parent_edit.text(),
                    "grant parent",
                    self.view.grant_parent_edit.property("mmdBindingIdentity"),
                )
                if grant_enabled
                else None
            )

            ik_target_index = None
            ik_links = ()
            ik_loop_count = 0
            ik_limit_radian = None
            if flags & PmxBoneFlag.IK:
                ik_target_index = self._resolve_bone_reference(
                    spec,
                    self.view.ik_target_edit.text(),
                    "IK target",
                    self.view.ik_target_edit.property("mmdBindingIdentity"),
                )
                ik_loop_count = self.view.ik_loop_spin.value()
                ik_limit_radian = existing.ik_limit_radian
                limit_degrees = self.view.ik_limit_angle_spin.value()
                if ik_limit_radian is None or limit_degrees != loaded.get("ik_limit"):
                    ik_limit_radian = _pmx_float(math.radians(limit_degrees))
                # Cells the user did not touch keep their stored value, because
                # the table shows only one decimal of a degree.
                zero = (0.0, 0.0, 0.0)
                stored_links = {
                    row[0]: (row, (*link.get("lower_limit", zero), *link.get("upper_limit", zero)))
                    for row, link in zip(loaded.get("ik_links", ()), existing.ik_links)
                }
                links = []
                for row in range(self.view.ik_links_table.rowCount()):
                    bone_item = self.view.ik_links_table.item(row, 0)
                    if bone_item is None:
                        continue
                    limit_widget = self.view.ik_links_table.cellWidget(row, 1)
                    texts, radians = stored_links.get(bone_item.text(), ((), ()))
                    limits = []
                    for col in range(2, 8):
                        text = self.view.ik_links_table.item(row, col).text()
                        limits.append(
                            radians[col - 2]
                            if texts and text == texts[col]
                            else _pmx_float(math.radians(float(text)))
                        )
                    links.append(
                        {
                            "bone": self._resolve_bone_reference(
                                spec,
                                bone_item.text(),
                                f"IK link {row}",
                                bone_item.data(Qt.UserRole),
                            ),
                            "limit_enabled": limit_widget.isChecked() if limit_widget else False,
                            "lower_limit": limits[:3],
                            "upper_limit": limits[3:],
                        }
                    )
                ik_links = tuple(links)

            grant_ratio = 0.0
            if grant_enabled:
                grant_ratio = _pmx_float(self.view.grant_rate_spin.value())
                if (
                    existing.grant_parent_index is not None
                    and self.view.grant_rate_spin.value() == loaded.get("grant_rate")
                ):
                    grant_ratio = existing.grant_ratio

            replacement = replace(
                existing,
                name=self.view.bone_name_jp_edit.text(),
                name_english=self.view.bone_name_en_edit.text(),
                transform_layer=self.view.deform_layer_spin.value(),
                flags=int(flags),
                connect_bone_index=existing.connect_bone_index,
                tail_offset=existing.tail_offset,
                grant_parent_index=grant_parent_index,
                grant_ratio=grant_ratio,
                grant_local=bool(flags & PmxBoneFlag.LOCAL),
                **self._axis_fields_from_view(flags, existing),
                external_parent_key=(
                    self.view.external_parent_key_spin.value()
                    if flags & PmxBoneFlag.EXTERNAL_PARENT_DEFORM
                    else None
                ),
                ik_target_index=ik_target_index,
                ik_loop_count=ik_loop_count,
                ik_limit_radian=ik_limit_radian,
                ik_links=ik_links,
            )
            self.authoring_coordinator.replace_bone_semantic(root, replacement)
            self.load_bones()

            logger.info(f"Applied changes to bone '{self.current_bone}'")
            self.app_state.emit_status(tr_message_format("bone_changes_applied", bone=self.current_bone))

        except Exception as e:
            logger.error(f"Failed to apply bone changes: {e}", exc_info=True)
            self.app_state.emit_status(tr_message_format("bone_changes_failed", error=str(e)))

    def _axis_fields_from_view(self, flags, existing) -> dict:
        """Read the axis spin boxes, or None when the flag is off.

        The spin boxes round to their display digits, so an axis the user did
        not touch keeps its stored value.
        """
        fields = {}
        for key, prefix, flag in (
            ("fixed_axis", "fixed_axis", PmxBoneFlag.AXIS_FIXED),
            ("local_axis_x", "local_x_axis", PmxBoneFlag.LOCAL_AXIS),
            ("local_axis_z", "local_z_axis", PmxBoneFlag.LOCAL_AXIS),
        ):
            value = tuple(getattr(self.view, f"{prefix}_{axis}_spin").value() for axis in "xyz")
            stored = getattr(existing, key)
            if stored is not None and value == self.bone_data.get(key):
                value = stored
            fields[key] = value if flags & flag else None
        return fields

    def _structural_ui_state(self, existing_flags=None):
        """Return only controls that require reference/topology resolution."""
        if existing_flags is None:
            existing_flags = self._get_bone_flags(self.current_bone) if self.current_bone else 0
        flags = self._calculate_bone_flags(existing_flags)
        links = []
        for row in range(self.view.ik_links_table.rowCount()):
            values = []
            for col in range(self.view.ik_links_table.columnCount()):
                if col == 1:
                    widget = self.view.ik_links_table.cellWidget(row, col)
                    values.append(bool(widget.isChecked()) if widget else False)
                else:
                    item = self.view.ik_links_table.item(row, col)
                    values.append(item.text() if item else "")
            links.append(tuple(values))
        return {
            "flags": int(flags)
            & int(
                PmxBoneFlag.CONNECT_BONE
                | PmxBoneFlag.IK
                | PmxBoneFlag.LOCAL
                | PmxBoneFlag.GRANT_PARENT_ROTATE
                | PmxBoneFlag.GRANT_PARENT_MOVE
                | PmxBoneFlag.EXTERNAL_PARENT_DEFORM
            ),
            "grant_parent": self.view.grant_parent_edit.text(),
            "grant_rate": self.view.grant_rate_spin.value(),
            "ik_target": self.view.ik_target_edit.text(),
            "ik_loop": self.view.ik_loop_spin.value(),
            "ik_limit": self.view.ik_limit_angle_spin.value(),
            "ik_links": tuple(links),
            "external_parent_key": self.view.external_parent_key_spin.value(),
            "parent": self.view.parent_bone_edit.text(),
        }

    def _update_selected_row_after_patch(self, result):
        """Refresh only the selected row/state after a narrow value patch."""
        if isinstance(result, MmdBoneSpec):
            bone = result
        else:
            bone = None
        item = self.bone_list_items.get(self.current_bone)
        if item is not None and bone is not None:
            item.setText(
                format_indexed_node_label(
                    bone.index, bone.name, self.current_bone, bone.name_english
                )
            )
        self._registered_indices[self.current_bone] = self.current_bone_index
        self._store_bone_data()

    def _resolve_bone_reference(self, spec, display_name, field, binding_identity=None):
        """Resolve one UI label to a unique registered semantic bone index."""
        if binding_identity:
            exact = [
                bone.index
                for bone in spec.bones
                if bone.binding_identity == binding_identity
            ]
            if len(exact) == 1:
                return exact[0]
            raise ValueError(f"{field} no longer identifies a registered bone")
        matches = []
        for bone in spec.bones:
            binding = bone.binding_identity
            labels = {bone.name, bone.name_english}
            if binding:
                labels.update((binding, self._get_bone_display_name(binding)))
            if display_name in labels:
                matches.append(bone.index)
        if len(matches) != 1:
            raise ValueError(f"{field} must identify exactly one registered bone")
        return matches[0]

    def reset_changes(self):
        """変更をリセット"""
        if self.current_bone and self.bone_data:
            self.load_bone_properties()
            self.app_state.emit_status(tr_message("changes_reset"))

    def _calculate_bone_flags(self, existing_flags=0):
        """UIの状態からボーンフラグを計算"""
        # CONNECT_BONE is persisted PMX tail semantics, not a normal-form
        # toggle. Preserve it from the loaded spec while rebuilding the
        # remaining editable flags from visible controls.
        flags = int(existing_flags) & int(PmxBoneFlag.CONNECT_BONE)

        # 基本フラグ
        if self.view.rotatable_check.isChecked():
            flags |= PmxBoneFlag.ROTATABLE
        if self.view.movable_check.isChecked():
            flags |= PmxBoneFlag.MOVABLE
        if self.view.visible_check.isChecked():
            flags |= PmxBoneFlag.DISPLAY
        if self.view.enabled_check.isChecked():
            flags |= PmxBoneFlag.OPERATABLE

        # IK
        if self.view.ik_enabled_check.isChecked():
            flags |= PmxBoneFlag.IK

        # 付与
        if self.view.local_grant_check.isChecked():
            flags |= PmxBoneFlag.LOCAL
        if self.view.rotation_grant_check.isChecked():
            flags |= PmxBoneFlag.GRANT_PARENT_ROTATE
        if self.view.move_grant_check.isChecked():
            flags |= PmxBoneFlag.GRANT_PARENT_MOVE

        # 軸制限
        if self.view.fixed_axis_check.isChecked():
            flags |= PmxBoneFlag.AXIS_FIXED
        if self.view.local_axis_check.isChecked():
            flags |= PmxBoneFlag.LOCAL_AXIS

        # 特殊
        if self.view.after_physics_check.isChecked():
            flags |= PmxBoneFlag.DEFORM_AFTER_PHYSICS
        if self.view.external_parent_check.isChecked():
            flags |= PmxBoneFlag.EXTERNAL_PARENT_DEFORM

        return flags

    def _gather_all_settings(self):
        """全ての設定を収集"""
        # 現在のUI状態を辞書として返す
        return {
            # ここに全ての設定を追加（必要に応じて）
        }

    def _get_bone_display_name(self, bone_name):
        """ボーンの表示名を取得（Maya名:日本語名）"""
        if not bone_name or not object_exists(bone_name):
            return bone_name or ""

        leaf_name = maya_node_leaf_name(bone_name)
        # MMD日本語名を取得
        name_jp = get_attribute(bone_name, ATTR_MMD_BONE_NAME)
        if name_jp and name_jp != leaf_name:
            return f"{leaf_name}:{name_jp}"
        return leaf_name

    def _set_reference_edit(self, edit, bone_name):
        """Show a compact label while retaining the canonical Maya identity."""
        identity = bone_name if bone_name and object_exists(bone_name) else None
        edit.setText(self._get_bone_display_name(bone_name))
        edit.setProperty("mmdBindingIdentity", identity)
        edit.setToolTip(str(identity or ""))

    def _extract_bone_name(self, display_name):
        """表示名から実際のボーン名を抽出"""
        if not display_name:
            return ""

        # "Maya名:日本語名"形式の場合、Maya名を抽出
        if ":" in display_name:
            return display_name.split(":")[0]
        return display_name

    def _get_attr_safe(self, node, attr, default):
        """属性を安全に取得"""
        try:
            if self.maya_adapter.attribute_exists(attr, node):
                value = get_attribute(node, attr)
                # IKリンクの場合、JSON文字列をパース
                if attr == ATTR_MMD_IK_LINKS and isinstance(value, str):
                    import json

                    try:
                        parsed_value = json.loads(value)
                        logger.debug(f"Successfully parsed JSON for {attr}: {parsed_value}")
                        return parsed_value
                    except Exception as e:
                        logger.warning(f"Failed to parse JSON for {attr}: {e}, value: {value}")
                        return default
                return value if value is not None else default
        except Exception as e:
            logger.debug(f"Failed to get attribute {attr} from {node}: {e}")
            pass
        return default

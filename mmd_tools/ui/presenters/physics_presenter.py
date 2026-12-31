"""Presenter for the Physics tab — loads rigid body / joint data from scene."""

from __future__ import annotations

from maya import cmds

from ...adapters.maya_cmds_adapter import MayaCmdsAdapter
from ...core import physics_authoring
from ...core.collider_authoring import migrate_legacy_collider_authoring_pose
from ...core.constants import CONSTRAINTS_GROUP, PHYSICS_GROUP, RIGID_BODIES_GROUP
from ...core.logger import get_logger
from ...core.name_display import preferred_pmx_display_name
from ...core.physics_dag_descriptor import find_group, find_shapes, get_attr
from ...core.physics_form_validation import (
    PhysicsFormValidationError,
    parse_joint_form,
    parse_rigid_body_form,
)
from ...core.visibility_state import get_visibility_category, set_visibility_category, sync_visibility_connections
from ..qt_compat import Qt
from ..translations import UITranslator
from .list_presenter_helpers import (
    apply_list_filter,
    format_indexed_name_label,
    maya_node_leaf_name,
    reload_for_current_model_change,
    select_existing_user_role_nodes,
)

logger = get_logger(__name__)


def _format_vector(values, digits=4):
    return ", ".join(f"{value:.{digits}f}" for value in values)


def _format_validation_error(error):
    translator = UITranslator.instance()
    field = translator.translate(error.field_key, "fields").rstrip(" :：")
    reason = translator.translate(error.message_key, "messages").format(**error.params)
    return translator.translate("physics_validation_error", "messages").format(field=field, reason=reason)


def _candidate_display(index, name_jp, name_en, node, prefix=""):
    leaf = maya_node_leaf_name(node)
    return format_indexed_name_label(
        index,
        name_jp,
        name_en,
        prefix=prefix,
        fallback=leaf,
    ).replace(":", ": ", 1)


def _related_bone_display(name_jp, name_en, node):
    """Return a locale-safe related-bone label for rigid-body list rows."""

    return preferred_pmx_display_name(
        name_jp,
        name_en,
        fallback=maya_node_leaf_name(node),
        language=UITranslator.instance().get_language(),
    )


class PhysicsPresenter:
    """Load rigid bodies / joints from the Physics DAG and drive the tab view."""

    def __init__(self, view, app_state, maya_adapter=None, **_kwargs):
        self.view = view
        self.app_state = app_state
        self.maya_adapter = maya_adapter or MayaCmdsAdapter()
        self._current_kind = None
        self._current_shape = None
        self._pending_refresh_generation = None
        self._last_refresh_generation = None
        self._form_dirty = False
        self._loading_form = False
        self._connect_signals()

        if self.app_state.current_model_root:
            self.refresh_physics(force=True)

    def _connect_signals(self):
        current_model_changed = getattr(self.app_state, "current_model_changed", None)
        if current_model_changed is not None and hasattr(current_model_changed, "connect"):
            current_model_changed.connect(self.on_current_model_changed)
        refresh_signal = getattr(self.app_state, "model_refresh_completed", None)
        if refresh_signal is not None and hasattr(refresh_signal, "connect"):
            refresh_signal.connect(self.on_model_refresh)

        refresh_btn = getattr(self.view, "refresh_btn", None)
        if refresh_btn is not None:
            refresh_btn.clicked.connect(self._on_refresh_requested)

        rb_list = getattr(self.view, "rigid_body_list", None)
        if rb_list is not None:
            rb_list.currentItemChanged.connect(self._on_rigid_body_selected)
            rb_list.itemSelectionChanged.connect(self._on_rb_selection_changed_maya)

        jt_list = getattr(self.view, "joint_list", None)
        if jt_list is not None:
            jt_list.currentItemChanged.connect(self._on_joint_selected)
            jt_list.itemSelectionChanged.connect(self._on_jt_selection_changed_maya)

        rb_search = getattr(self.view, "rigid_body_search_edit", None)
        if rb_search is not None:
            rb_search.textChanged.connect(self.filter_rigid_bodies)

        jt_search = getattr(self.view, "joint_search_edit", None)
        if jt_search is not None:
            jt_search.textChanged.connect(self.filter_joints)

        collider_check = getattr(self.view, "collider_visible_check", None)
        if collider_check is not None:
            collider_check.stateChanged.connect(lambda state: self._on_collider_visibility_changed(state != 0))

        physics_enable_check = getattr(self.view, "physics_enable_check", None)
        if physics_enable_check is not None:
            physics_enable_check.stateChanged.connect(
                lambda state: self._on_physics_enable_changed(state != 0)
            )

        create_btn = getattr(self.view, "create_btn", None)
        if create_btn is not None:
            create_btn.clicked.connect(self.create_item)

        duplicate_btn = getattr(self.view, "duplicate_btn", None)
        if duplicate_btn is not None:
            duplicate_btn.clicked.connect(self.duplicate_item)

        delete_btn = getattr(self.view, "delete_btn", None)
        if delete_btn is not None:
            delete_btn.clicked.connect(self.delete_item)

        list_tabs = getattr(self.view, "list_tabs", None)
        if list_tabs is not None:
            list_tabs.currentChanged.connect(self._on_list_tab_changed)

        apply_btn = getattr(self.view, "apply_btn", None)
        if apply_btn is not None:
            apply_btn.clicked.connect(self.apply_changes)

        reset_btn = getattr(self.view, "reset_btn", None)
        if reset_btn is not None:
            reset_btn.clicked.connect(self.reset_changes)

        # PhysicsTab blocks these signals while populating a form.  Tracking
        # them here gives Refresh a Maya-free pending-work predicate.
        for editor in getattr(self.view, "_physics_editors", {}).values():
            editor = editor[1] if isinstance(editor, tuple) else editor
            # Connect only the editor's highest-level semantic signal.  A
            # QSpinBox emits both textChanged and valueChanged for one
            # committed edit, which would otherwise dispatch this Action
            # twice.
            for signal_name in ("currentIndexChanged", "valueChanged", "textChanged"):
                signal = getattr(editor, signal_name, None)
                if signal is not None and hasattr(signal, "connect"):
                    signal.connect(self._mark_form_dirty)
                    break

    def _mark_form_dirty(self, *_args):
        if not self._loading_form:
            self._form_dirty = True


    def on_current_model_changed(self, model_root):
        if getattr(self.app_state, "refreshing", False) is True:
            self.on_model_refresh(getattr(self.app_state, "refresh_generation", 0))
            return
        self._pending_refresh_generation = None
        self._form_dirty = False
        reload_for_current_model_change(logger, "PhysicsPresenter", model_root, lambda: self.refresh_physics(force=True))

    def on_model_refresh(self, generation):
        """Mark physics data stale without touching hidden Maya graphs."""
        self._pending_refresh_generation = generation

    def refresh_for_generation(self, generation):
        """Reload a visible tab once per generation when its form is clean."""
        if self._pending_refresh_generation != generation:
            if self._last_refresh_generation == generation:
                return True
            self.refresh_physics(force=True)
            self._last_refresh_generation = generation
            return True
        if self._form_dirty:
            self._last_refresh_generation = generation
            return True
        self.refresh_physics(force=True)
        self._pending_refresh_generation = None
        self._last_refresh_generation = generation
        return True

    def refresh_physics(self, force=False):
        if self._pending_refresh_generation is not None and self._form_dirty:
            return
        self._last_refresh_generation = getattr(self.app_state, "refresh_generation", 0)
        self._pending_refresh_generation = None
        self._form_dirty = False
        self._clear_view()
        self._sync_physics_enable_checkbox()
        root = self.app_state.current_model_root
        if not root or not self.maya_adapter.object_exists(root):
            return

        create_btn = getattr(self.view, "create_btn", None)
        if create_btn is not None:
            create_btn.setEnabled(True)

        physics_group = find_group(root, PHYSICS_GROUP)
        if not physics_group:
            return

        rb_group = find_group(physics_group, RIGID_BODIES_GROUP)
        jt_group = find_group(physics_group, CONSTRAINTS_GROUP)

        self._refresh_binding_candidates(root, rb_group)

        self._migrate_legacy_collider_poses(rb_group)
        self._populate_rigid_body_list(rb_group)
        self._populate_joint_list(jt_group)
        self.view.set_physics_details_enabled(True)
        self._sync_collider_visibility_checkbox(root)

    def _on_refresh_requested(self, *_args):
        root = getattr(self.app_state, "current_model_root", None)
        world = physics_authoring.find_physics_world_shape(root)
        repairs = physics_authoring.solvers_requiring_world_settings_version_repair(root, world)
        if repairs:
            cmds.undoInfo(openChunk=True, chunkName="Repair MMD Physics Settings")
            try:
                physics_authoring.repair_world_settings_version_connections(world, repairs)
            finally:
                cmds.undoInfo(closeChunk=True)
        self.refresh_physics(force=True)

    def _sync_physics_enable_checkbox(self):
        checkbox = getattr(self.view, "physics_enable_check", None)
        if checkbox is None:
            return
        root = getattr(self.app_state, "current_model_root", None)
        world = physics_authoring.find_physics_world_shape(root)
        has_physics_data = False
        if world:
            try:
                has_physics_data = bool(physics_authoring.world_solvers(root, world))
                enabled = bool(cmds.getAttr(f"{world}.enable")) if has_physics_data else False
            except Exception:
                has_physics_data = False
                enabled = False
        else:
            enabled = False
        checkbox.blockSignals(True)
        checkbox.setChecked(enabled)
        checkbox.setEnabled(bool(world and has_physics_data))
        checkbox.blockSignals(False)

    def _on_physics_enable_changed(self, enabled):
        try:
            physics_authoring.set_physics_enabled(getattr(self.app_state, "current_model_root", None), enabled)
        except Exception as exc:
            logger.warning(
                "event=mmd_physics_toggle_failed enabled=%s detail=%s",
                bool(enabled),
                exc,
            )
            cmds.warning(f"MMD Physics {'enable' if enabled else 'disable'} failed")
        self._sync_physics_enable_checkbox()

    def load_physics(self):
        self.refresh_physics(force=True)

    def filter_rigid_bodies(self, text):
        rb_list = self.view.rigid_body_list
        apply_list_filter(
            [rb_list.item(i) for i in range(rb_list.count())],
            text,
            lambda item: [item.text(), item.data(Qt.UserRole) or ""],
        )

    def filter_joints(self, text):
        jt_list = self.view.joint_list
        apply_list_filter(
            [jt_list.item(i) for i in range(jt_list.count())],
            text,
            lambda item: [item.text(), item.data(Qt.UserRole) or ""],
        )

    # -- internal --

    def _refresh_binding_candidates(self, root, rigid_body_group):
        bones = []
        for node in cmds.listRelatives(root, allDescendents=True, fullPath=True, type="joint") or []:
            if not cmds.attributeQuery("mmd_bone_index", node=node, exists=True):
                continue
            index = int(get_attr(node, "mmd_bone_index", -1))
            bones.append((
                _candidate_display(
                    index,
                    get_attr(node, "mmd_bone_name", "") or "",
                    get_attr(node, "mmd_bone_name_en", "") or "",
                    node,
                ),
                node,
                index,
            ))
        bones.sort(key=lambda candidate: candidate[2])
        rigids = []
        for transform, shape in find_shapes(rigid_body_group, "mmdRigidBodyShape"):
            index = int(get_attr(shape, "pmxIndex", -1))
            rigids.append((
                _candidate_display(
                    index,
                    get_attr(shape, "nameJp", "") or "",
                    get_attr(shape, "nameEn", "") or "",
                    transform,
                ),
                transform,
                index,
            ))
        setter = getattr(self.view, "set_binding_options", None)
        if setter:
            setter("rigid_related_bone", bones)
            setter("joint_body_a", rigids)
            setter("joint_body_b", rigids)

    def _migrate_legacy_collider_poses(self, rigid_body_group):
        if not rigid_body_group:
            return
        cmds.undoInfo(openChunk=True, chunkName="Migrate Collider Authoring Pose")
        try:
            for transform, shape in find_shapes(
                rigid_body_group, "mmdRigidBodyShape"
            ):
                try:
                    display_scale = float(get_attr(transform, "scaleX", 1.0) or 1.0)
                    if migrate_legacy_collider_authoring_pose(
                        transform, shape, display_scale
                    ):
                        logger.info("Migrated legacy collider authoring pose '%s'", transform)
                except Exception:
                    logger.warning(
                        "Failed to migrate legacy collider authoring pose '%s'",
                        transform,
                        exc_info=True,
                    )
        finally:
            cmds.undoInfo(closeChunk=True)

    def _populate_rigid_body_list(self, rb_group):
        from ..qt_compat import QListWidgetItem
        rb_list = self.view.rigid_body_list
        rb_list.clear()
        for transform, shape in find_shapes(rb_group, "mmdRigidBodyShape"):
            index = int(get_attr(shape, "pmxIndex", -1))
            name_jp = get_attr(shape, "nameJp", "") or ""
            name_en = get_attr(shape, "nameEn", "") or ""
            group = max(0, min(15, int(get_attr(shape, "collisionGroup", 0)))) + 1
            bone = physics_authoring.connected_node(shape, "relatedBone")
            bone_name = ""
            if bone:
                bone_name = _related_bone_display(
                    get_attr(bone, "mmd_bone_name", "") or "",
                    get_attr(bone, "mmd_bone_name_en", "") or "",
                    bone,
                )
            display = _candidate_display(
                index,
                name_jp,
                name_en,
                transform,
                prefix=f"G{group} ",
            )
            display += f" - [{bone_name or '-'}]"
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, shape)
            rb_list.addItem(item)

    def _populate_joint_list(self, jt_group):
        from ..qt_compat import QListWidgetItem
        jt_list = self.view.joint_list
        jt_list.clear()
        for transform, shape in find_shapes(jt_group, "mmdPhysicsJointShape"):
            index = int(get_attr(shape, "pmxIndex", -1))
            name_jp = get_attr(shape, "nameJp", "") or ""
            name_en = get_attr(shape, "nameEn", "") or ""
            display = _candidate_display(
                index,
                name_jp,
                name_en,
                transform,
            )
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, shape)
            jt_list.addItem(item)

    def _on_rigid_body_selected(self, current, _previous):
        self._select_item("rigid", current)

    def _on_joint_selected(self, current, _previous):
        self._select_item("joint", current)

    def _select_item(self, kind, current):
        if current is None:
            self._current_kind = None
            self._current_shape = None
            self._set_apply_reset_enabled(False)
            return
        shape = current.data(Qt.UserRole)
        if not shape or not cmds.objExists(shape):
            return
        self._current_kind = kind
        self._current_shape = shape
        self._loading_form = True
        try:
            self._load_form()
        finally:
            self._loading_form = False
        self._set_apply_reset_enabled(True)

    def _set_apply_reset_enabled(self, enabled):
        for btn_name in ("apply_btn", "reset_btn", "delete_btn", "duplicate_btn"):
            btn = getattr(self.view, btn_name, None)
            if btn is not None:
                btn.setEnabled(enabled)

    def _on_rb_selection_changed_maya(self):
        select_existing_user_role_nodes(
            self.view.rigid_body_list,
            self.maya_adapter,
            Qt.UserRole,
            cmds.objExists,
            logger=logger,
            label="rigid bodies",
        )

    def _on_jt_selection_changed_maya(self):
        select_existing_user_role_nodes(
            self.view.joint_list,
            self.maya_adapter,
            Qt.UserRole,
            cmds.objExists,
            logger=logger,
            label="joints",
        )

    def _read_current(self):
        """Read the selected rigid body or joint from the scene."""
        root = self.app_state.current_model_root
        node = cmds.listRelatives(self._current_shape, parent=True, fullPath=True)[0]
        if self._current_kind == "rigid":
            return physics_authoring.read_rigid_body(root, node)
        return physics_authoring.read_joint(root, node)

    def _load_form(self):
        to_form = self._rigid_body_form if self._current_kind == "rigid" else self._joint_form
        self.view.set_physics_form(self._current_kind, to_form(self._read_current()))
        self._form_dirty = False

    @staticmethod
    def _rigid_body_form(body):
        return {
            "name": body.name,
            "name_english": body.name_english,
            "shape": body.shape,
            "physics_mode": body.physics_mode,
            "related_bone": (body.related_bone, -1),
            "shape_size": _format_vector(body.shape_size),
            "pmx_position": _format_vector(body.pmx_position),
            "pmx_rotation_degrees": _format_vector(body.pmx_rotation_degrees, 2),
            "collision_group": body.collision_group,
            "collision_mask": f"0x{body.collision_mask:04X}",
            "mass": f"{body.mass:.4f}",
            "linear_damping": f"{body.linear_damping:.4f}",
            "angular_damping": f"{body.angular_damping:.4f}",
            "restitution": f"{body.restitution:.4f}",
            "friction": f"{body.friction:.4f}",
        }

    @staticmethod
    def _joint_form(joint):
        return {
            "name": joint.name,
            "name_english": joint.name_english,
            "joint_type": joint.joint_type,
            "rigid_body_a": (joint.rigid_body_a, -1),
            "rigid_body_b": (joint.rigid_body_b, -1),
            "pmx_position": _format_vector(joint.pmx_position),
            "pmx_rotation_degrees": _format_vector(joint.pmx_rotation_degrees, 2),
            "translation_limit_min": _format_vector(joint.translation_limit_min),
            "translation_limit_max": _format_vector(joint.translation_limit_max),
            "rotation_limit_min_degrees": _format_vector(joint.rotation_limit_min_degrees, 2),
            "rotation_limit_max_degrees": _format_vector(joint.rotation_limit_max_degrees, 2),
            "spring_translation": _format_vector(joint.spring_translation),
            "spring_rotation": _format_vector(joint.spring_rotation),
        }

    def apply_changes(self):
        shape = self._current_shape
        if not shape or not cmds.objExists(shape) or self._current_kind not in ("rigid", "joint"):
            return
        root = self.app_state.current_model_root
        try:
            current = self._read_current()
            if self._current_kind == "rigid":
                body = parse_rigid_body_form(self._collect_rigid_body_form_values(current))
                physics_authoring.update_rigid_body(root, body)
                try:
                    cmds.refresh(force=True)
                except RuntimeError:
                    logger.debug("Collider viewport refresh is unavailable", exc_info=True)
            else:
                joint = parse_joint_form(self._collect_joint_form_values(current))
                physics_authoring.update_joint(root, joint)
            self._form_dirty = False
            self.app_state.emit_status(f"Applied physics changes: {shape}")
            logger.info("Applied physics changes to '%s'", shape)
        except PhysicsFormValidationError as e:
            self._report_validation_error(e)
        except Exception:
            logger.error("Failed to apply physics changes to '%s'", shape, exc_info=True)

    def _report_validation_error(self, error):
        message = _format_validation_error(error)
        self.app_state.emit_status(message)
        cmds.warning(message)
        return message

    def reset_changes(self):
        shape = self._current_shape
        if not shape or not cmds.objExists(shape):
            return
        if self._current_kind:
            self._load_form()

    def _collect_rigid_body_form_values(self, body):
        """Collect form values for rigid body validation."""
        v = self.view
        mask_text = v.rigid_collision_mask_spin.text().strip()
        try:
            mask_int = int(mask_text, 0)
        except ValueError:
            mask_int = mask_text
        return {
            "name": v.rigid_name_edit.text(),
            "name_english": v.rigid_name_english_edit.text(),
            "shape": v.rigid_shape_combo.currentIndex(),
            "physics_mode": v.rigid_physics_mode_combo.currentIndex(),
            "related_bone": self._selected_binding("rigid_related_bone", body.related_bone),
            "shape_size": v.rigid_shape_size_edit.text(),
            "pmx_position": v.rigid_position_edit.text(),
            "pmx_rotation_degrees": v.rigid_rotation_edit.text(),
            "collision_group": v.rigid_collision_group_spin.value(),
            "collision_mask": mask_int,
            "mass": v.rigid_mass_edit.text(),
            "linear_damping": v.rigid_linear_damping_edit.text(),
            "angular_damping": v.rigid_angular_damping_edit.text(),
            "restitution": v.rigid_restitution_edit.text(),
            "friction": v.rigid_friction_edit.text(),
            "binding_identity": body.binding_identity,
        }

    def _collect_joint_form_values(self, joint):
        """Collect form values for joint validation."""
        v = self.view
        return {
            "name": v.joint_name_edit.text(),
            "name_english": v.joint_name_english_edit.text(),
            "joint_type": v.joint_type_combo.currentIndex(),
            "rigid_body_a": self._selected_binding("joint_body_a", joint.rigid_body_a),
            "rigid_body_b": self._selected_binding("joint_body_b", joint.rigid_body_b),
            "pmx_position": v.joint_position_edit.text(),
            "pmx_rotation_degrees": v.joint_rotation_edit.text(),
            "translation_limit_min": v.joint_translation_min_edit.text(),
            "translation_limit_max": v.joint_translation_max_edit.text(),
            "rotation_limit_min_degrees": v.joint_rotation_min_edit.text(),
            "rotation_limit_max_degrees": v.joint_rotation_max_edit.text(),
            "spring_translation": v.joint_spring_translation_edit.text(),
            "spring_rotation": v.joint_spring_rotation_edit.text(),
            "binding_identity": joint.binding_identity,
        }

    def _selected_binding(self, editor_key, current):
        getter = getattr(self.view, "binding_selection", None)
        return getter(editor_key)[0] if getter else current

    def _on_collider_visibility_changed(self, visible):
        root = self.app_state.current_model_root
        if not root or not self.maya_adapter.object_exists(root):
            return
        try:
            set_visibility_category(self.maya_adapter, root, "colliders", visible)
            sync_visibility_connections(self.maya_adapter, root, "colliders")
        except Exception:
            logger.debug("Collider visibility toggle failed", exc_info=True)

    def _sync_collider_visibility_checkbox(self, root):
        collider_check = getattr(self.view, "collider_visible_check", None)
        if collider_check is None:
            return
        try:
            sync_visibility_connections(self.maya_adapter, root, "colliders")
            visible = get_visibility_category(self.maya_adapter, root, "colliders")
            collider_check.blockSignals(True)
            collider_check.setChecked(visible)
            collider_check.blockSignals(False)
        except Exception:
            logger.debug("Failed to sync collider visibility checkbox", exc_info=True)

    def _on_list_tab_changed(self, index):
        """Enable create/delete when a physics list tab is active."""
        has_model = bool(self.app_state.current_model_root)
        create_btn = getattr(self.view, "create_btn", None)
        if create_btn is not None:
            create_btn.setEnabled(has_model)

    def create_item(self):
        root = self.app_state.current_model_root
        if not root or not cmds.objExists(root):
            return
        list_tabs = getattr(self.view, "list_tabs", None)
        tab_index = list_tabs.currentIndex() if list_tabs else 0
        try:
            if tab_index == 0:
                physics_authoring.create_rigid_body(root)
            else:
                physics_authoring.create_joint(root)
        except Exception:
            logger.error("Failed to create physics item", exc_info=True)
        self.refresh_physics(force=True)

    def duplicate_item(self):
        shape = self._current_shape
        if not shape or not cmds.objExists(shape):
            return
        root = self.app_state.current_model_root
        if not root or not cmds.objExists(root):
            return
        try:
            if self._current_kind == "rigid":
                physics_authoring.duplicate_rigid_body(root, self._read_current())
            elif self._current_kind == "joint":
                physics_authoring.duplicate_joint(root, self._read_current())
        except Exception:
            logger.error("Failed to duplicate physics item", exc_info=True)
        self.refresh_physics(force=True)

    def delete_item(self):
        shape = self._current_shape
        if not shape or not cmds.objExists(shape):
            return
        root = self.app_state.current_model_root
        try:
            if self._current_kind == "rigid":
                physics_authoring.delete_rigid_body(root, self._read_current())
            elif self._current_kind == "joint":
                physics_authoring.delete_joint(root, self._read_current())
        except Exception:
            logger.error("Failed to delete physics item", exc_info=True)
        self._current_shape = None
        self._current_kind = None
        self.refresh_physics(force=True)

    def _clear_view(self):
        self._current_kind = None
        self._current_shape = None
        self._set_apply_reset_enabled(False)
        for name in ("rigid_body_list", "joint_list"):
            widget = getattr(self.view, name, None)
            if widget is not None and hasattr(widget, "clear"):
                widget.clear()
        set_enabled = getattr(self.view, "set_physics_details_enabled", None)
        if callable(set_enabled):
            set_enabled(False)

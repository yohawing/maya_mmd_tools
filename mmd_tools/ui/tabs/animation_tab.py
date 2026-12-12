"""Animator Toolset tab with picker tools and the MMD Control Rig manager."""

from pathlib import Path

from ..qt_compat import (
    QIcon,
    QSize,
    QComboBox,
    QSizePolicy,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
    Qt,
)
from ..base_tab import BaseTab
from ..widgets.body_picker_widget import BodyPickerWidget
from ..widgets.finger_picker_widget import FingerPickerWidget
from ..components.symbol_tool_button import SymbolToolButton
from ...services.settings_service import SettingsService


class AnimationTab(BaseTab):
    """Anim Picker tab with Body / Finger / Morph / Display sub-tabs."""

    TAB_BODY = 0
    TAB_FINGER = 1
    TAB_MORPH = 2
    TAB_DISPLAY = 3
    TAB_OTHER = TAB_DISPLAY  # Compatibility for existing presenter tests/extensions.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AnimationTab")
        self.setMinimumWidth(150)

        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QVBoxLayout.SetNoConstraint)
        main_layout.setContentsMargins(4, 4, 4, 4)

        # --- Model selector ---
        selector_layout = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        selector_layout.addWidget(self.model_combo, 1)
        self.refresh_btn = SymbolToolButton("refresh", "Refresh")
        selector_layout.addWidget(self.refresh_btn)
        main_layout.addLayout(selector_layout)

        visibility_layout = QHBoxLayout()
        visibility_layout.setContentsMargins(0, 0, 0, 0)
        self.visibility_label = QLabel("Visibility:")
        visibility_layout.addWidget(self.visibility_label)
        self.vis_checkboxes = {}
        for key, symbol in (
            ("mesh", "view_in_ar"),
            ("joints", "bone"),
            ("colliders", "capsule"),
            ("control_rig", "controlrig"),
        ):
            button = SymbolToolButton(symbol, key, tri_state=True)
            button.setVisibilityState("visible")
            if key == "control_rig":
                button._control_rig_available = False
                button.setVisibilityAvailable(False)
            visibility_layout.addWidget(button)
            self.vis_checkboxes[key] = button
        visibility_layout.addStretch(1)
        main_layout.addLayout(visibility_layout)

        # --- Picker sub-tabs ---
        self.picker_tabs = QTabWidget()
        self.picker_tabs.setObjectName("PickerTabs")

        self.body_page = QWidget()
        body_layout = QVBoxLayout(self.body_page)
        body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_picker = BodyPickerWidget()
        body_layout.addWidget(self.body_picker, 0, Qt.AlignTop)
        body_layout.addStretch(1)
        self.picker_tabs.addTab(self.body_page, "Body")

        self.finger_page = QWidget()
        finger_layout = QVBoxLayout(self.finger_page)
        finger_layout.setContentsMargins(0, 0, 0, 0)
        self.finger_picker = FingerPickerWidget()
        finger_layout.addWidget(self.finger_picker, 0, Qt.AlignTop)
        finger_layout.addStretch(1)
        self.picker_tabs.addTab(self.finger_page, "Finger")

        self.morph_page = QWidget()
        morph_outer = QVBoxLayout(self.morph_page)
        morph_outer.setContentsMargins(8, 10, 8, 8)
        morph_outer.setSpacing(8)
        morph_view_layout = QHBoxLayout()
        morph_view_layout.setSpacing(8)
        self.morph_view = QComboBox()
        self.morph_view.addItems(["Normal", "Display frames"])
        self.morph_view.setMinimumHeight(28)
        morph_view_layout.addWidget(self.morph_view, 1)
        morph_outer.addLayout(morph_view_layout)
        self.morph_filter_toggle = SymbolToolButton("search", checkable=True)
        self.morph_filter_toggle.setFixedSize(28, 28)
        self.morph_filter_toggle.setIconSize(QSize(20, 20))
        self.morph_filter_toggle.setStyleSheet(
            "QPushButton { border: 1px solid #585858; background: #414141; } "
            "QPushButton:checked { background: #4b555b; border-color: #6d8a97; } "
            "QPushButton:hover { background: #505050; }"
        )
        self._morph_search_icon = self.morph_filter_toggle.icon()
        self._morph_search_active_icon = QIcon(str(
            Path(__file__).resolve().parents[1] / "assets/symbols/search_active.svg"
        ))
        morph_view_layout.addWidget(self.morph_filter_toggle)
        self.morph_filter_panel = QWidget()
        filter_layout = QVBoxLayout(self.morph_filter_panel)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        morph_outer.addWidget(self.morph_filter_panel)
        self.morph_filter_panel.hide()
        self.morph_filter_toggle.toggled.connect(self.morph_filter_panel.setVisible)
        self.morph_filter = QLineEdit()
        self.morph_filter.setMinimumHeight(28)
        self.morph_filter.setClearButtonEnabled(True)
        self.morph_filter.setStyleSheet(
            "QLineEdit { padding: 3px 7px; border: 1px solid #555555; background: #303030; } "
            "QLineEdit:focus { border-color: #6699aa; }"
        )
        self.morph_filter.textChanged.connect(self._update_morph_search_icon)
        filter_layout.addWidget(self.morph_filter)
        morph_scroll = QScrollArea()
        morph_scroll.setObjectName("MorphPickerScroll")
        morph_scroll.setWidgetResizable(True)
        morph_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        morph_scroll.setStyleSheet(
            "QScrollArea#MorphPickerScroll { border: none; background: #303030; }"
        )
        self.morph_scroll_content = QWidget()
        self.morph_groups_layout = QVBoxLayout(self.morph_scroll_content)
        self.morph_groups_layout.setContentsMargins(0, 4, 0, 4)
        self.morph_groups_layout.setSpacing(10)
        self.morph_groups_layout.addStretch()
        morph_scroll.setWidget(self.morph_scroll_content)
        morph_outer.addWidget(morph_scroll)
        self.picker_tabs.addTab(self.morph_page, "Morph")

        self.other_page = QWidget()
        other_layout = QVBoxLayout(self.other_page)
        self.display_frame_tree = QTreeWidget()
        self.display_frame_tree.setHeaderHidden(True)
        other_layout.addWidget(self.display_frame_tree)
        self.picker_tabs.addTab(self.other_page, "Display")

        main_layout.addWidget(self.picker_tabs, 1)

        # --- Common Body/Finger actions ---------------------------------
        # Keep one action-bar instance outside both picker pages.  The
        # presenter connects these buttons once, so switching Body/Finger
        # cannot duplicate callbacks or transaction state.
        self.common_action_bar = QWidget(self)
        self.common_action_bar.setObjectName("CommonPickerActionBar")
        common_layout = QHBoxLayout(self.common_action_bar)
        common_layout.setContentsMargins(0, 2, 0, 2)
        common_layout.setSpacing(4)
        self.common_action_buttons: dict[str, QPushButton] = {}
        for key, symbol in (
            ("reset", "restart_alt"),
            ("mirror", "flip"),
        ):
            button = SymbolToolButton(symbol, key)
            button.setObjectName(f"CommonPickerAction_{key}")
            common_layout.addWidget(button)
            self.common_action_buttons[key] = button
        self.tools_group = QWidget()
        tools_layout = QHBoxLayout(self.tools_group)
        tools_layout.setContentsMargins(4, 0, 0, 0)
        tools_layout.setSpacing(4)
        self.tool_buttons = {}
        for key, symbol in (("copy", "content_copy"), ("paste", "content_paste"),
                            ("clean", "cleaning_services"), ("bake", "animation")):
            button = SymbolToolButton(symbol, key)
            tools_layout.addWidget(button)
            self.tool_buttons[key] = button
        common_layout.addWidget(self.tools_group)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.common_action_bar)
        toolbar.addStretch(1)
        self.control_rig_manager_btn = QPushButton()
        self.control_rig_manager_btn.setObjectName("ControlRigManagerButton")
        toolbar.addWidget(self.control_rig_manager_btn)
        main_layout.addLayout(toolbar)

        self.arm_bake_bar = QWidget()
        bake_layout = QHBoxLayout(self.arm_bake_bar)
        bake_layout.setContentsMargins(0, 0, 0, 0)
        bake_layout.setSpacing(4)
        self.arm_bake_label = QLabel()
        self.arm_bake_label.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.arm_bake_side = QComboBox()
        self.arm_bake_side.setMinimumWidth(78)
        for side in ("left", "right"):
            self.arm_bake_side.addItem("", side)
        self.arm_bake_btn = QPushButton()
        self.arm_bake_btn.setObjectName("ArmFkToIkBake")
        self.arm_bake_btn.setMinimumWidth(82)
        self.arm_bake_btn.setEnabled(False)
        self.arm_bake_btn.setStyleSheet(
            "QPushButton:enabled { background-color: #365f7c; color: white; }"
            "QPushButton:hover:enabled { background-color: #42779c; }"
            "QPushButton:pressed { background-color: #274860; }"
        )
        bake_layout.addWidget(self.arm_bake_label)
        bake_layout.addWidget(self.arm_bake_side, 1)
        bake_layout.addWidget(self.arm_bake_btn, 1)
        main_layout.addWidget(self.arm_bake_bar)

        self.status_label = QLabel("")
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status_label.setMinimumHeight(22)
        main_layout.addWidget(self.status_label)
        # Selection actions live in the Body picker artwork.
        self.select_all_btn = QPushButton("Select All", self)
        self.select_all_btn.hide()
        self.clear_btn = QPushButton("Clear", self)
        self.clear_btn.hide()
        self.picker_tabs.currentChanged.connect(self.refresh_development_mode_visibility)
        self.refresh_development_mode_visibility()
        self.retranslateUi()

    def refresh_development_mode_visibility(self):
        """Refresh visibility for legacy tools and the public rig controls.

        Pose authoring helpers are still Development Mode-only.  The MMD
        Control Rig itself graduated to the normal Animator Toolset in 0.6.1,
        so it must not disappear when Development Mode is disabled.
        """

        development_mode = SettingsService().is_development_mode()
        picker_tab = self.picker_tabs.currentIndex() in (self.TAB_BODY, self.TAB_FINGER)
        self.tools_group.setVisible(picker_tab and development_mode)
        self.arm_bake_bar.setVisible(self.picker_tabs.currentIndex() == self.TAB_BODY)
        common_action_bar = getattr(self, "common_action_bar", None)
        if common_action_bar is not None:
            common_action_bar.setVisible(picker_tab)
        # Third-party/headless views from pre-manager releases may still
        # expose ``control_rig_group``.  Keep their visibility contract
        # harmlessly alive while the production view uses the footer launcher.
        legacy_group = getattr(self, "control_rig_group", None)
        if legacy_group is not None:
            legacy_group.setVisible(True)
            legacy_group.setEnabled(True)
        control_rig_visibility = self.vis_checkboxes.get("control_rig")
        if control_rig_visibility is not None:
            control_rig_visibility.setVisible(True)
            control_rig_visibility.setEnabled(
                bool(getattr(control_rig_visibility, "_control_rig_available", False))
            )

    def current_language(self) -> str:
        """Return the active UI locale for presenter-owned dynamic text."""

        return self._translator.get_language()

    def _update_morph_search_icon(self, *_args):
        """Indicate an active query even while the search field is collapsed."""
        query = self.morph_filter.text().strip()
        label = self.tr("morph_search", "animation_toolset")
        self.morph_filter_toggle.setText(label)
        self.morph_filter_toggle.setIcon(
            self._morph_search_active_icon if query else self._morph_search_icon
        )
        self.morph_filter_toggle.setToolTip(f"{label}: {query}" if query else label)
        self.morph_filter_toggle.setAccessibleDescription(query)

    def retranslateUi(self):
        """Update static Animator Toolset text without rebuilding picker state."""
        def tr(key):
            return self.tr(key, "animation_toolset")

        self.refresh_btn.setText(tr("refresh"))
        self._update_morph_search_icon()
        self.morph_view.setAccessibleName(tr("morph_view"))
        self.morph_view.setToolTip(tr("morph_view"))
        for index, key in enumerate(("morph_view_normal", "morph_view_frames")):
            self.morph_view.setItemText(index, tr(key))
        self.morph_filter.setPlaceholderText(tr("morph_search"))
        for index, key in enumerate(("body", "finger", "morph", "display")):
            self.picker_tabs.setTabText(index, tr(key))
        self.select_all_btn.setText(tr("select_all"))
        self.select_all_btn.setToolTip(tr("select_all_tooltip"))
        self.clear_btn.setText(tr("clear"))
        self.visibility_label.setText(f"{tr('visibility')}：")
        self.body_picker.update_region_texts(
            labels={
                "select_all": "ALL",
                "clear_selection": tr("clear"),
                "reset_pose": tr("reset"),
            },
            tooltips={
                "select_all": tr("select_all_tooltip"),
                "clear_selection": tr("clear_tooltip"),
                "reset_pose": tr("reset_pose_tooltip"),
                "fingers_left": tr("finger_picker_tooltip"),
                "fingers_right": tr("finger_picker_tooltip"),
                "ik_enable_left": self.tr("ik_enable_side_tooltip"),
                "ik_enable_right": self.tr("ik_enable_side_tooltip"),
                "arm_ik_enable_left": self.tr("arm_ik_enable_side_tooltip"),
                "arm_ik_enable_right": self.tr("arm_ik_enable_side_tooltip"),
            },
        )
        self.finger_picker.update_region_texts(
            labels={"back_to_body": f"‹  {tr('back_to_body')}"},
            tooltips={"back_to_body": tr("back_to_body_tooltip")},
        )
        for key in ("mesh", "joints", "colliders", "control_rig"):
            button = self.vis_checkboxes[key]
            button.setText(tr(key))
            if hasattr(button, "setVisibilityLabels"):
                button.setVisibilityLabels(
                    {
                        "visible": tr("visibility_state_visible"),
                        "reference": tr("visibility_state_reference"),
                        "hidden": tr("visibility_state_hidden"),
                    },
                    tr("visibility_unavailable"),
                )
        self.arm_bake_label.setText(tr("arm_bake_label"))
        self.arm_bake_side.setAccessibleName(tr("arm_bake_label"))
        self.arm_bake_side.setItemText(0, tr("arm_bake_left"))
        self.arm_bake_side.setItemText(1, tr("arm_bake_right"))
        self.arm_bake_btn.setText(tr("bake") + "…")
        self.arm_bake_bar.setToolTip(tr("arm_bake_tooltip"))
        common_action_buttons = getattr(self, "common_action_buttons", {})
        if common_action_buttons:
            common_labels = {
                "reset": tr("reset"),
                "mirror": tr("mirror"),
            }
            common_tooltips = {
                "reset": tr("reset_pose_tooltip"),
                "mirror": tr("mirror_pose_tooltip"),
            }
            for key, button in common_action_buttons.items():
                button.setText(common_labels[key])
                button.setToolTip(common_tooltips[key])
        manager_button = getattr(self, "control_rig_manager_btn", None)
        if manager_button is not None:
            manager_button.setText(tr("control_rig_manager"))
            manager_button.setToolTip(tr("control_rig_manager_tooltip"))
        legacy_group = getattr(self, "control_rig_group", None)
        if legacy_group is not None:
            legacy_group.setTitle(tr("control_rig_group_title"))
            for key, button in getattr(self, "control_rig_buttons", {}).items():
                translation_key = f"control_rig_{key}"
                button.setText(tr(translation_key))
                button.setToolTip(tr(f"{translation_key}_tooltip"))
        for key, button in self.tool_buttons.items():
            button.setText(tr(key))

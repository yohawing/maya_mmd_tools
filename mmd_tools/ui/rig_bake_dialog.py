"""One model-scoped entry point for animator bakes."""

from typing import NamedTuple

from .qt_compat import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget, Qt,
)


class BakeRequest(NamedTuple):
    root: str
    mode: str
    targets: tuple[str, ...]
    span: tuple
    jump: bool


def timeline_range(cmds, slider):
    """Read a fresh inclusive range. Maya's highlighted right edge is exclusive."""
    if slider and cmds.timeControl(slider, query=True, rangeVisible=True):
        start, edge = cmds.timeControl(slider, query=True, rangeArray=True)
        return start, max(start, edge - 1.0)
    return cmds.playbackOptions(query=True, minTime=True), cmds.playbackOptions(query=True, maxTime=True)


class _FrameField(QDoubleSpinBox):
    def textFromValue(self, value):
        return str(int(value)) if value.is_integer() else super().textFromValue(value)


class RigBakeDialog(QDialog):
    def __init__(self, parent, models, current, span, inspect):
        super().__init__(parent)
        self.setObjectName("RigBakeDialog")
        self.setFixedWidth(460)
        self.inspect = inspect
        self.text = lambda key: parent.tr(key, "animation_toolset")
        self.setWindowTitle(self.text("bake"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        self.model = QComboBox()
        for label, root in models:
            self.model.addItem(label, root)
            self.model.setItemData(self.model.count() - 1, root, Qt.ToolTipRole)
        if current:
            self.model.setCurrentIndex(self.model.findData(current))
        layout.addWidget(self.model)
        self.mode = QComboBox()
        for key, label in (
            ("to_ik", "FK → IK"),
            ("to_fk", "IK → FK"),
            ("physics", self.text("bake_physics")),
            ("bake_control", parent.tr("bake_control", "control_rig_manager")),
            ("bake_mmd", parent.tr("bake_mmd", "control_rig_manager")),
        ):
            self.mode.addItem(label, key)
        layout.addWidget(self.mode)
        self.limbs = QWidget()
        sides = QHBoxLayout(self.limbs)
        sides.setContentsMargins(0, 0, 0, 0)
        label = QLabel(self.text("bake_target"))
        label.setMinimumWidth(65)
        sides.addWidget(label)
        self.buttons = {}
        for side in ("left_arm", "right_arm", "left_leg", "right_leg"):
            button = QPushButton(self.text("bake_" + side))
            button.setFixedHeight(36)
            button.setCheckable(True)
            button.setStyleSheet(
                "QPushButton:checked:enabled { background-color: #365f7c; color: white; "
                "border: 1px solid #6b99b6; border-radius: 3px; }"
            )
            button.clicked.connect(self._validate)
            self.buttons[side] = button
            sides.addWidget(button, 1)
        layout.addWidget(self.limbs)
        self.range_group = QWidget()
        options = QVBoxLayout(self.range_group)
        options.setContentsMargins(0, 0, 0, 0)
        fields = QHBoxLayout()
        self.start, self.end = _FrameField(), _FrameField()
        for key, field, value in zip(("start", "end"), (self.start, self.end), span):
            field.setDecimals(3)
            field.setRange(-1e9, 1e9)
            field.setValue(value)
            field.setAccessibleName(self.text("arm_bake_" + key))
            fields.addWidget(QLabel(field.accessibleName()))
            fields.addWidget(field, 1)
            field.valueChanged.connect(self._validate)
        options.addLayout(fields)
        self.jump = QCheckBox(self.text("arm_bake_jump"))
        options.addWidget(self.jump)
        layout.addWidget(self.range_group)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton(self.text("arm_bake_cancel"))
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.apply = QPushButton(self.text("bake"))
        self.apply.setDefault(True)
        self.apply.setMinimumWidth(110)
        self.apply.setStyleSheet("QPushButton:enabled { background-color: #365f7c; color: white; }")
        self.apply.clicked.connect(self.accept)
        actions.addWidget(self.apply)
        layout.addLayout(actions)
        self.model.currentIndexChanged.connect(self._sync_model)
        self.mode.currentIndexChanged.connect(self._sync_mode)
        self._sync_model()

    def _sync_model(self):
        root = self.model.currentData()
        state, self.available, physics = self.inspect(root) if root else (None, {}, False)
        enabled = {
            "to_ik": bool(self.available.get("to_ik")),
            "to_fk": bool(self.available.get("to_fk")),
            "physics": physics,
            "bake_control": state in ("ATTACHED", "BAKED"),
            "bake_mmd": state == "EDIT",
        }
        for index in range(self.mode.count()):
            key = self.mode.itemData(index)
            item = self.mode.model().item(index)
            item.setEnabled(enabled[key])
            if not enabled[key]:
                tip = self.text(key + "_requires")
            elif key in ("to_ik", "to_fk", "physics"):
                tip = self.text(key + "_hint")
            else:
                tip = self.parent().tr(key + "_tooltip", "control_rig_manager")
            item.setToolTip(tip)
        if not enabled.get(self.mode.currentData()):
            self.mode.setCurrentIndex(next((i for i in range(self.mode.count())
                                            if enabled[self.mode.itemData(i)]), 0))
        self._sync_mode()

    def _sync_mode(self):
        mode = self.mode.currentData()
        self.limbs.setVisible(mode in ("to_ik", "to_fk"))
        available = self.available.get(mode, ())
        for target, button in self.buttons.items():
            button.setEnabled(target in available)
            if target not in available:
                button.setChecked(False)
            button.setToolTip(self.text(mode + ("_hint" if target in available else "_requires")))
        if available and not any(b.isChecked() for b in self.buttons.values()):
            next(b for b in self.buttons.values() if b.isEnabled()).setChecked(True)
        self.mode.setToolTip(self.mode.currentData(Qt.ToolTipRole))
        self.range_group.setToolTip(self.mode.toolTip())
        self._validate()
        self.layout().activate()
        self.adjustSize()

    def _validate(self):
        valid = self.start.value() <= self.end.value()
        chosen = self.limbs.isHidden() or any(b.isChecked() and b.isEnabled() for b in self.buttons.values())
        self.apply.setEnabled(valid and chosen and self.mode.model().item(self.mode.currentIndex()).isEnabled())
        self.apply.setToolTip(self.mode.toolTip() if valid else self.text("bake_invalid"))

    def request(self):
        targets = tuple(k for k, b in self.buttons.items() if b.isEnabled() and b.isChecked())
        span = self.start.value(), self.end.value()
        return BakeRequest(self.model.currentData(), self.mode.currentData(), targets, span, self.jump.isChecked())


def ask_bake_options(parent, current, cmds, inspect):
    from maya import mel
    from ..services.scene_model_service import SceneModelService
    from .translations import UITranslator

    service = SceneModelService(cmds_module=cmds)
    language = UITranslator.instance().get_language()
    roots = service.list_mmd_models() or []
    identities = {root: cmds.ls(root, uuid=True) for root in roots}
    labels = [service.get_model_display_name(root, language=language) or root for root in roots]
    models = [(label if labels.count(label) == 1 else f"{label} ({root})", root)
              for label, root in zip(labels, roots)]
    span = timeline_range(cmds, mel.eval("$tmp = $gPlayBackSlider"))
    dialog = RigBakeDialog(parent, models, current, span, inspect)
    try:
        if not dialog.exec_():
            return None
        request = dialog.request()
        if not identities.get(request.root) or cmds.ls(request.root, uuid=True) != identities[request.root]:
            raise RuntimeError(parent.tr("status_no_character", "control_rig_manager"))
        return request
    finally:
        dialog.deleteLater()

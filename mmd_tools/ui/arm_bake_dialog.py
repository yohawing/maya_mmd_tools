"""Range selection for a single arm FK-to-IK bake."""

from .qt_compat import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout,
)


def timeline_ranges(cmds, slider):
    """Return inclusive ranges. Maya's highlighted right edge is exclusive."""
    playback = (cmds.playbackOptions(query=True, minTime=True), cmds.playbackOptions(query=True, maxTime=True))
    selected = None
    if slider and cmds.timeControl(slider, query=True, rangeVisible=True):
        start, edge = cmds.timeControl(slider, query=True, rangeArray=True)
        selected = (start, max(start, edge - 1.0))
    return selected, playback


class ArmBakeDialog(QDialog):
    """Review the frame span before changing a model's IK ownership."""

    def __init__(self, parent, selected, playback, keys):
        super().__init__(parent)
        self.setObjectName("ArmBakeDialog")
        self.setMinimumWidth(350)

        def tr(key):
            return parent.tr("arm_bake_" + key, "animation_toolset")

        self.setWindowTitle(tr("title").format(side=parent.arm_bake_side.currentText()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        self.mode = QComboBox()
        for key, span in (("selected", selected), ("playback", playback), ("keys", keys), ("custom", None)):
            self.mode.addItem(tr(key), span)
        if selected is None:
            self.mode.model().item(0).setEnabled(False)
            self.mode.setCurrentIndex(1)
        layout.addWidget(self.mode)
        fields = QHBoxLayout()
        self.start, self.end = QDoubleSpinBox(), QDoubleSpinBox()
        for key, field in (("start", self.start), ("end", self.end)):
            field.setDecimals(3)
            field.setRange(-1e9, 1e9)
            field.setAccessibleName(tr(key))
            fields.addWidget(QLabel(tr(key)))
            fields.addWidget(field, 1)
            field.valueChanged.connect(self._validate)
        layout.addLayout(fields)
        self.jump = QCheckBox(tr("jump"))
        layout.addWidget(self.jump)
        self.note = QLabel(tr("note"))
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #c5c5c5;")
        layout.addWidget(self.note)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton(tr("cancel"))
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.apply = QPushButton(parent.tr("bake", "animation_toolset"))
        self.apply.setDefault(True)
        self.apply.setMinimumWidth(100)
        self.apply.setStyleSheet("QPushButton:enabled { background-color: #365f7c; color: white; }")
        self.apply.clicked.connect(self.accept)
        actions.addWidget(self.apply)
        layout.addLayout(actions)
        self.mode.currentIndexChanged.connect(self._sync_range)
        self._sync_range()

    def _sync_range(self):
        span = self.mode.currentData()
        for index, field in enumerate((self.start, self.end)):
            field.setReadOnly(span is not None)
            if span is not None:
                field.setValue(span[index])
        self._validate()

    def _validate(self):
        self.apply.setEnabled(self.start.value() <= self.end.value())

    def frame_range(self):
        return self.mode.currentData() or (self.start.value(), self.end.value())


def ask_arm_bake_options(parent, root, cmds):
    from maya import mel
    from ..core.mmd_control_rig_arm_bake import arm_fk_frame_range

    selected, playback = timeline_ranges(cmds, mel.eval("$tmp = $gPlayBackSlider"))
    keys = arm_fk_frame_range(root, cmds_module=cmds)
    dialog = ArmBakeDialog(parent, selected, playback, keys)
    try:
        if dialog.exec_():
            return dialog.frame_range(), dialog.jump.isChecked()
        return None
    finally:
        dialog.deleteLater()

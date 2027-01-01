"""Common Body/Finger action-bar signal and state contracts."""

from __future__ import annotations

from unittest.mock import patch

from tests.unit.test_animation_presenter import (
    _FakeAdapter,
    _FakeAppState,
    _FakeButton,
    _FakeView,
)

from mmd_tools.ui.presenters.animation_presenter import AnimationPresenter


def _presenter_with_common_actions():
    view = _FakeView()
    view.common_action_buttons = {
        key: _FakeButton() for key in ("reset", "mirror")
    }
    adapter = _FakeAdapter(
        joints_by_index={0: "left_arm_jnt", 1: "right_arm_jnt"},
        bone_names={"left_arm_jnt": "左腕", "right_arm_jnt": "右腕"},
    )
    presenter = AnimationPresenter(
        view,
        _FakeAppState(model_root="test_model"),
        maya_adapter=adapter,
    )
    return presenter, view, adapter


def test_common_buttons_are_connected_to_completed_presenter_handlers():
    presenter, view, adapter = _presenter_with_common_actions()
    adapter.selected = ["left_arm_jnt"]

    for key, function in (("mirror", "mirror_pose"), ("reset", "reset_pose")):
        with patch(f"mmd_tools.ui.presenters.animation_presenter.{function}", return_value=1) as action:
            view.common_action_buttons[key].clicked.emit()
        action.assert_called_once()

    assert view.common_action_buttons["reset"].text == "Reset Pose"

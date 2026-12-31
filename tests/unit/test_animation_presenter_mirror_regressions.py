"""Focused regression for Maya-path Mirror Pose errors."""

from types import SimpleNamespace
from unittest.mock import patch

from tests.common.maya_stub import install_headless_ui_stubs

install_headless_ui_stubs()

from mmd_tools.core import mirror_actions  # noqa: E402
from mmd_tools.core.mirror_actions import MirrorEntry  # noqa: E402
from mmd_tools.ui.presenters.animation_presenter import AnimationPresenter  # noqa: E402


class _NamespacedSelectionAdapter:
    """Minimal Maya-path adapter that exposes a short selected name."""

    _cmds = object()

    def __init__(self):
        self.selected = ["left_arm"]

    def ls(self, nodes=None, *, selection=False, long=False, **_kwargs):
        if selection:
            return list(self.selected)
        if not long:
            return [nodes] if nodes is not None else []
        paths = {
            "left_arm": "|char:Hero|Skeleton|left_arm",
            "right_arm": "|char:Hero|Skeleton|right_arm",
            "|char:Hero|Skeleton|left_arm": "|char:Hero|Skeleton|left_arm",
            "|char:Hero|Skeleton|right_arm": "|char:Hero|Skeleton|right_arm",
        }
        path = paths.get(str(nodes))
        return [path] if path else []


def test_mirror_pose_real_maya_error_keeps_original_exception():
    adapter = _NamespacedSelectionAdapter()
    presenter = AnimationPresenter.__new__(AnimationPresenter)
    presenter.maya_adapter = adapter
    presenter.app_state = SimpleNamespace(current_model_root="|char:Hero|MMDModel")
    presenter.status_by_test = []
    presenter._set_status = lambda key, **values: presenter.status_by_test.append(
        (key, values)
    )

    with patch(
        "mmd_tools.ui.presenters.animation_presenter.mirror_pose",
        side_effect=RuntimeError("blocked by incoming writer"),
    ) as mirror:
        presenter._on_mirror_pose()

    assert mirror.call_args.args == ("|char:Hero|MMDModel", ["|char:Hero|Skeleton|left_arm"])
    assert presenter.status_by_test[0][0] == "mirror_failed"
    assert isinstance(presenter.status_by_test[0][1]["error"], RuntimeError)


def test_control_identity_basis_mirror_does_not_require_bind_context():
    entries = [
        MirrorEntry("left", "|model|left_ik", "|model|left_joint", ("左足ＩＫ",)),
        MirrorEntry("right", "|model|right_ik", "|model|right_joint", ("右足ＩＫ",)),
    ]
    cmds = SimpleNamespace(ls=lambda node, long: [node])
    with patch.object(mirror_actions, "_mirror_entries", return_value=entries), patch.object(
        mirror_actions, "_joint_contexts", side_effect=AssertionError("identity controls must keep the direct mirror path")
    ):
        mappings = mirror_actions.resolve_mirror_mappings(
            "|model", ["|model|left_ik"], {"owner": "CONTROL_OWNED"}, cmds
        )

    assert [(mapping.source.identity, mapping.target.identity) for mapping in mappings] == [
        ("left", "right")
    ]

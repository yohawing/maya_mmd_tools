"""Startup capability scans tolerate legacy and partially generated plugs."""

from unittest.mock import patch

from tests.common.maya_stub import install_headless_ui_stubs

install_headless_ui_stubs()

from mmd_tools.core.physics_authoring import connected_node  # noqa: E402


def test_missing_physics_message_attribute_is_unbound_without_querying_connections():
    with (
        patch("mmd_tools.core.physics_authoring.cmds.objExists", return_value=False),
        patch("mmd_tools.core.physics_authoring.cmds.listConnections") as connections,
    ):
        assert connected_node("legacyRigidShape", "relatedBone") == ""

    connections.assert_not_called()


def test_invalid_physics_message_plug_is_unbound_during_startup_scan():
    with (
        patch("mmd_tools.core.physics_authoring.cmds.objExists", return_value=True),
        patch(
            "mmd_tools.core.physics_authoring.cmds.listConnections",
            side_effect=RuntimeError("No object matches name"),
        ),
    ):
        assert connected_node("partialRigidShape", "relatedBone") == ""

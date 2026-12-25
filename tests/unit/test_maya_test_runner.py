"""Verify the mayapy runner restores only the plugin instance it loaded."""

from unittest import TestCase, TestLoader
from unittest.mock import MagicMock, patch

from tests import maya_test_runner


class TestGlobalTestPluginLifecycle(TestCase):
    """Test runner-owned plugin setup and cleanup."""

    def setUp(self):
        self.cmds = MagicMock()
        self.original_cmds = maya_test_runner.cmds
        maya_test_runner.cmds = self.cmds

    def tearDown(self):
        maya_test_runner.cmds = self.original_cmds

    def test_load_returns_name_when_runner_loads_plugin(self):
        self.cmds.pluginInfo.return_value = False
        self.cmds.loadPlugin.return_value = ["plugin_main"]

        plugin_name = maya_test_runner._load_global_test_plugin()

        self.assertEqual(plugin_name, "plugin_main")
        self.cmds.loadPlugin.assert_called_once_with(
            str(maya_test_runner.ROOT_DIR / "mmd_tools" / "plugin_main.py"), quiet=True
        )

    def test_load_does_not_claim_preloaded_plugin(self):
        self.cmds.pluginInfo.return_value = True

        self.assertIsNone(maya_test_runner._load_global_test_plugin())
        self.cmds.loadPlugin.assert_not_called()

    def test_cleanup_resets_scene_and_unloads_runner_owned_plugin(self):
        maya_test_runner._unload_global_test_plugin("plugin_main")

        self.cmds.file.assert_called_once_with(new=True, force=True)
        self.cmds.unloadPlugin.assert_called_once_with("plugin_main", force=True)

    def test_cleanup_preserves_preloaded_plugin(self):
        maya_test_runner._unload_global_test_plugin(None)

        self.cmds.file.assert_not_called()
        self.cmds.unloadPlugin.assert_not_called()

    def test_run_tests_activates_qsettings_before_discovery(self):
        events = []
        empty_suite = MagicMock()
        empty_suite.countTestCases.return_value = 0

        with patch(
            "tests.common.qsettings_isolation.activate_qsettings_isolation",
            side_effect=lambda: events.append("settings"),
        ), patch.object(
            maya_test_runner,
            "discover_tests",
            side_effect=lambda *_args: events.append("discovery") or empty_suite,
        ), self.assertRaises(SystemExit):
            maya_test_runner.run_tests("gui")

        self.assertEqual(["settings", "discovery"], events)


class TestShardSelection(TestCase):
    """Test how a parallel run divides the suite."""

    def test_shards_cover_every_test_once_in_order(self):
        suite = TestLoader().loadTestsFromTestCase(TestGlobalTestPluginLifecycle)
        expected = [test.id() for test in maya_test_runner.get_all_tests(suite)]

        shards = [
            [test.id() for test in maya_test_runner.select_shard(suite, index, 3)] for index in range(3)
        ]

        self.assertEqual(sorted(sum(shards, [])), sorted(expected))
        self.assertEqual(shards[1], expected[1::3])

"""Release builds must never install partial results or use a floating submodule."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools.nox import release_build as rb


class ReleaseBuildTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.stage = self.root / "stage"
        self.stage.mkdir()

    def test_mac_requires_local_settings_before_transfer(self):
        for missing in ("mmdtools.macSSH", "mmdtools.macDevkits"):
            with self.subTest(missing=missing), patch.object(rb, "_git") as git:
                git.side_effect = lambda *args: "" if args[-1] == missing else "builder"
                with self.assertRaisesRegex(RuntimeError, missing):
                    rb._mac(self.root, self.stage, [])
                git.assert_called_with(self.root, "config", "--local", "--default=", "--get", missing)

    def test_archive_uses_parent_pin(self):
        with patch.object(rb, "_git", side_effect=["parent", "", "pinned", "", ""]) as git:
            self.assertEqual(rb._sources(self.root, self.stage), "parent")
        self.assertEqual(git.call_args_list[2].args[-1], "parent:external/mmd-anim")
        self.assertIn("pinned", git.call_args.args)

    def test_dirty_cpp_aborts_before_archiving(self):
        with patch.object(rb, "_git", side_effect=["parent", " M cpp/src/pluginMain.cpp"]):
            with self.assertRaisesRegex(RuntimeError, "Commit native"):
                rb._sources(self.root, self.stage)

    def test_locked_file_rolls_back_replaced_and_new_files(self):
        names = ["old", "added", "locked"]
        for name in names:
            (self.stage / name).write_bytes(b"new")
        for name in ("old", "locked"):
            (self.root / name).write_bytes(b"original")
        replace = os.replace

        def replace_unlocked(source, destination):
            if destination.name == "locked":
                raise PermissionError
            replace(source, destination)

        with patch.object(rb.os, "replace", replace_unlocked):
            with self.assertRaises(PermissionError):
                rb._install(self.root, self.stage, names)
        self.assertFalse((self.root / "added").exists())
        for name in ("old", "locked"):
            self.assertEqual((self.root / name).read_bytes(), b"original")

    def test_mac_only_retrieves_exactly_manifest_outputs(self):
        root = Path(__file__).resolve().parents[2]
        with (
            patch.object(rb, "_sources", return_value="parent"),
            patch.object(rb, "_git", return_value="parent"),
            patch.object(rb, "_mac") as mac,
            patch.object(rb, "_windows") as windows,
            patch.object(rb, "_install") as install,
        ):
            rb.build(Mock(), root, windows=False)
        windows.assert_not_called()
        paths = install.call_args.args[-1]
        self.assertEqual(paths, list(mac.call_args.args[-1]))
        self.assertEqual(len(paths), 9)
        self.assertTrue(all(path.endswith((".dylib", ".bundle")) for path in paths))

    def test_connection_failure_does_not_install(self):
        root = Path(__file__).resolve().parents[2]
        with (
            patch.object(rb, "_sources"),
            patch.object(rb, "_mac", side_effect=ConnectionError),
            patch.object(rb, "_install") as install,
            patch.object(rb, "_windows") as windows,
        ):
            with self.assertRaises(ConnectionError):
                rb.build(Mock(), root, windows=True)
        windows.assert_not_called()
        install.assert_not_called()

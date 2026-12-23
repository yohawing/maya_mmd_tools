"""Docs screenshot entries must stay stable, unique and URL-friendly."""

import re
import unittest

from tools.maya_gui.docs_screenshots import SHOTS, WINDOW_SIZES

KEYS = {"name", "window", "page", "marks", "crop", "steps", "click_before", "scroll_to", "mode", "model"}


class TestDocsScreenshotList(unittest.TestCase):
    def test_names_are_unique_lowercase_hyphenated(self):
        names = [shot["name"] for shot in SHOTS]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, re.compile(r"^[a-z]+(-[a-z]+)*$"))

    def test_entries_use_known_keys_and_windows(self):
        for shot in SHOTS:
            self.assertLessEqual(set(shot), KEYS, shot["name"])
            self.assertIn(shot["window"], WINDOW_SIZES, shot["name"])
            for key in ("marks", "crop", "steps", "click_before"):
                self.assertIsInstance(shot.get(key, []), list, shot["name"])


if __name__ == "__main__":
    unittest.main()

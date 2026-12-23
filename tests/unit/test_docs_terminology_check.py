"""Unit tests for the docs terminology consistency checker."""

from pathlib import Path
import re
import unittest

from tools.docs_terminology_check import (
    DEFAULT_RULES_PATH,
    LOCALES,
    check_text,
    detect_locale,
    load_rules,
    mask_markdown,
)


class TestDocsTerminologyCheck(unittest.TestCase):
    def test_rules_file_has_valid_locales_and_regexes(self):
        rules = load_rules(DEFAULT_RULES_PATH)
        self.assertEqual(set(rules), set(LOCALES))
        for locale, entries in rules.items():
            self.assertIsInstance(entries, list, locale)
            for entry in entries:
                self.assertTrue(entry.get("prefer"), locale)
                self.assertTrue(entry.get("avoid"), locale)
                for pattern in entry["avoid"]:
                    re.compile(pattern)

    def test_mask_markdown_ignores_code_anchors_and_urls_while_keeping_lines(self):
        sample = (
            "## タイトル [#キャラクタ]\n"
            "本文の `キャラクタ` と [リンク](https://example.com/キャラクタ)\n"
            "```\n"
            "キャラクタ\n"
            "```\n"
            "実際のキャラクタ表記\n"
        )
        masked = mask_markdown(sample)
        self.assertEqual(len(masked.splitlines()), len(sample.splitlines()))
        rules = [{"prefer": "キャラクター", "avoid": ["キャラクタ(?!ー)"]}]
        findings = check_text(sample, path=Path("docs/guides/sample.md"), locale="ja", rules=rules)
        self.assertEqual([(f.line, f.matched) for f in findings], [(6, "キャラクタ")])

    def test_allow_list_exempts_literal_ui_phrases(self):
        sample = (
            "「物理 → コントローラ」を選びます。\n"
            "通常のコントローラ表記は検出します。\n"
        )
        rules = [
            {
                "prefer": "コントローラー",
                "avoid": ["コントローラ(?!ー)"],
                "allow": ["物理 → コントローラ"],
            }
        ]
        findings = check_text(sample, path=Path("docs/guides/sample.md"), locale="ja", rules=rules)
        self.assertEqual([(f.line, f.matched) for f in findings], [(2, "コントローラ")])

    def test_detect_locale_classifies_docs_and_excludes_non_site_files(self):
        docs_dir = Path("docs").resolve()
        self.assertEqual(detect_locale(docs_dir / "guides/animation.md", docs_dir), "ja")
        self.assertEqual(detect_locale(docs_dir / "en/guides/animation.md", docs_dir), "en")
        self.assertEqual(detect_locale(docs_dir / "zh-CN/index.md", docs_dir), "zh-CN")
        self.assertEqual(detect_locale(docs_dir / "zh-TW/index.md", docs_dir), "zh-TW")
        self.assertIsNone(detect_locale(docs_dir / "README_ja.md", docs_dir))
        self.assertIsNone(detect_locale(docs_dir / "plans/001.md", docs_dir))
        for folder in ("node_modules", ".blume", "dist"):
            self.assertIsNone(detect_locale(docs_dir / folder / "package/README.md", docs_dir))


if __name__ == "__main__":
    unittest.main()

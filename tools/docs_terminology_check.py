"""Check docs Markdown files for terminology and orthography inconsistencies.

Rules are defined per locale in ``tools/docs_terminology.json``. Code blocks,
inline code, Blume heading anchors (``[#...]``), and Markdown link targets are
masked out so literal UI labels, commands, and URLs are not flagged.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Iterable, Sequence

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
DEFAULT_RULES_PATH = Path(__file__).with_name("docs_terminology.json")
LOCALES = ("ja", "en", "zh-CN", "zh-TW")
EXCLUDED_ROOT_FILES = {"README_ja.md", "RELEASE.md", "plugin-api.md"}
EXCLUDED_DIRS = {"plans", "assets", "Maya MMDツール UIプロトタイプ", "node_modules", "dist"}

_FENCE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_ANCHOR_RE = re.compile(r"\[#[^\]\n]+\]")
_LINK_TARGET_RE = re.compile(r"\]\([^)\n]+\)")


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    locale: str
    matched: str
    prefer: str
    note: str

    def format(self, root: Path = ROOT) -> str:
        try:
            rel = self.path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = self.path.as_posix()
        suffix = f" ({self.note})" if self.note else ""
        return f"{rel}:{self.line}: [{self.locale}] '{self.matched}' -> '{self.prefer}'{suffix}"


def _blank_preserving_newlines(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def mask_markdown(text: str) -> str:
    """Replace non-prose Markdown spans with spaces while keeping line numbers."""
    masked = _FENCE_RE.sub(_blank_preserving_newlines, text)
    masked = _INLINE_CODE_RE.sub(_blank_preserving_newlines, masked)
    masked = _ANCHOR_RE.sub(_blank_preserving_newlines, masked)
    masked = _LINK_TARGET_RE.sub(
        lambda m: "](" + " " * (len(m.group(0)) - 3) + ")",
        masked,
    )
    return masked


def detect_locale(path: Path, docs_dir: Path = DOCS_DIR) -> str | None:
    """Return the docs locale for ``path``, or ``None`` if outside docs."""
    try:
        parts = path.resolve().relative_to(docs_dir.resolve()).parts
    except ValueError:
        return None
    if not parts:
        return None
    if parts[0] in ("en", "zh-CN", "zh-TW"):
        return parts[0]
    if parts[0].startswith(".") or parts[0] in EXCLUDED_DIRS or (len(parts) == 1 and parts[0] in EXCLUDED_ROOT_FILES):
        return None
    return "ja"


def iter_doc_files(
    docs_dir: Path = DOCS_DIR,
    locales: Iterable[str] = LOCALES,
) -> list[tuple[str, Path]]:
    """Collect tracked-style docs Markdown files paired with their locale."""
    wanted = set(locales)
    result: list[tuple[str, Path]] = []
    for path in sorted(docs_dir.iterdir()):
        locale = detect_locale(path, docs_dir)
        if locale and locale in wanted:
            if path.is_dir():
                result.extend((locale, page) for page in sorted(path.rglob("*.md")))
            elif path.suffix == ".md":
                result.append((locale, path))
    return result


def load_rules(path: Path = DEFAULT_RULES_PATH) -> dict[str, list[dict]]:
    """Load per-locale terminology rules from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("terminology rules root must be a JSON object")
    return data


def check_text(
    text: str,
    *,
    path: Path,
    locale: str,
    rules: Sequence[dict],
) -> list[Finding]:
    """Check one document's text against a locale's rules."""
    masked = mask_markdown(text)
    findings: list[Finding] = []
    for rule in rules:
        prefer = str(rule["prefer"])
        note = str(rule.get("note", ""))
        rule_text = masked
        for allowed in rule.get("allow", ()):
            rule_text = rule_text.replace(allowed, " " * len(allowed))
        lines = rule_text.splitlines()
        for pattern in rule.get("avoid", ()):
            regex = re.compile(pattern)
            for line_no, line in enumerate(lines, 1):
                for match in regex.finditer(line):
                    findings.append(
                        Finding(
                            path=path,
                            line=line_no,
                            locale=locale,
                            matched=match.group(0),
                            prefer=prefer,
                            note=note,
                        )
                    )
    findings.sort(key=lambda item: (item.line, item.matched, item.prefer))
    return findings


def check_files(
    files: Iterable[tuple[str, Path]],
    rules_by_locale: dict[str, list[dict]],
) -> list[Finding]:
    """Run terminology checks across ``(locale, path)`` pairs."""
    findings: list[Finding] = []
    for locale, path in files:
        rules = rules_by_locale.get(locale, ())
        if not rules:
            continue
        text = path.read_text(encoding="utf-8")
        findings.extend(check_text(text, path=path, locale=locale, rules=rules))
    return findings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Optional Markdown files to check (defaults to all docs site pages).",
    )
    parser.add_argument(
        "--locale",
        default="",
        help="Comma-separated locales to check (ja,en,zh-CN,zh-TW).",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES_PATH,
        help="Path to the terminology rules JSON file.",
    )
    args = parser.parse_args(argv)
    rules = load_rules(args.rules)
    wanted = [item.strip() for item in args.locale.split(",") if item.strip()] or list(LOCALES)
    if args.paths:
        targets = []
        for path in args.paths:
            locale = detect_locale(path) or (wanted[0] if len(wanted) == 1 else "ja")
            if locale in wanted:
                targets.append((locale, path))
    else:
        targets = iter_doc_files(DOCS_DIR, wanted)

    findings = check_files(targets, rules)
    for finding in findings:
        print(finding.format(ROOT))
    if findings:
        print(f"\nFound {len(findings)} terminology issue(s) across {len(targets)} file(s).")
        return 1
    print(f"OK: {len(targets)} file(s) checked, no terminology issues found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

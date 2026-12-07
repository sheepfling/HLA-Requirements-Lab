"""Tests for source-to-semantic prose normalization."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from hla_lab.core.hla_profile import HLA_SOURCE
from hla_lab.core.semantic_text import _latex_text, _unwrap_layout_text_commands

ROOT = Path(__file__).resolve().parents[1]
FIXED = r"\HLAFixedBlock{1}{2}{3}{4}{5}{6}"
CENTERED = r"\HLAInvisibleFixedCenteredBlock{1}{2}{3}{4}{5}{6}"
PLACED = r"\HLAClausePlacedBlock{1}{2}{3}"


class SemanticTextTests(unittest.TestCase):
    def test_explicit_latex_spaces_and_line_breaks_preserve_word_boundaries(self) -> None:
        source = (
            r"padding\space{}bytes, if\space{}required; first\space{}element "
            r"of\space{}P\space{}that\newline{}continues"
        )

        self.assertEqual(
            _latex_text(source),
            "padding bytes, if required; first element of P that continues",
        )

    def test_interleaved_and_repeated_layout_macros_follow_source_order(self) -> None:
        value = f"{CENTERED}{{Alpha}} {FIXED}{{Beta}} {PLACED}{{Gamma}} {FIXED}{{Delta}}"
        self.assertEqual(_latex_text(value, HLA_SOURCE), "Alpha Beta Gamma Delta")
        self.assertEqual(
            _unwrap_layout_text_commands(f"{FIXED}{{one}} then {FIXED}{{two}}", HLA_SOURCE),
            "one then two",
        )

    def test_incomplete_macro_does_not_hide_a_complete_later_macro(self) -> None:
        value = f"{CENTERED}{{unfinished {FIXED}{{intact}}"
        self.assertEqual(
            _unwrap_layout_text_commands(value, HLA_SOURCE),
            f"{CENTERED}{{unfinished intact",
        )
        self.assertEqual(
            _unwrap_layout_text_commands(f"{FIXED}[unfinished", HLA_SOURCE),
            f"{FIXED}[unfinished",
        )

    def test_nested_macros_expand_only_in_the_retained_body(self) -> None:
        value = (
            r"\HLAClausePlacedBlock[option]{1}"
            f"{{{FIXED}{{discarded}}}}{{3}}"
            f"{{Before {FIXED}{{nested {{argument}} {PLACED}{{deep}}}} after}}"
        )
        self.assertEqual(_latex_text(value, HLA_SOURCE), "Before nested argument deep after")
        self.assertEqual(
            _latex_text(f"{FIXED}{{Before {FIXED}{{nested}} after}}", HLA_SOURCE),
            "Before nested after",
        )

    def test_nested_replacement_cannot_cross_the_retained_body_boundary(self) -> None:
        # The inner optional argument would cross the outer closing brace if
        # scanned against the whole string instead of just the retained body.
        inner = r"\HLAFixedBlock[option"
        suffix = "]{1}{2}{3}{4}{5}{6}{outside}"
        value = f"{PLACED}{{begin {inner}}}{suffix} {FIXED}{{end}}"
        self.assertEqual(
            _unwrap_layout_text_commands(value, HLA_SOURCE),
            f"begin {inner}{suffix} end",
        )
        self.assertEqual(
            _unwrap_layout_text_commands(f"{PLACED}{{{{1}} {FIXED}{{inside}}}}", HLA_SOURCE),
            "{1} inside",
        )

    def test_layout_percent_markers_do_not_remove_escaped_percent_signs(self) -> None:
        value = rf"{CENTERED}{{% 10\% remains %}} {FIXED}{{99\%}}"
        self.assertEqual(_latex_text(value, HLA_SOURCE), "10% remains 99%")

    def test_page_041_layout_body_keeps_caption_and_continuation_in_order(self) -> None:
        artifact = ROOT / "topics/ieee/hla-1516.1-2025/semantic/content-blocks.json"
        content = json.loads(artifact.read_text(encoding="utf-8"))
        page = next(
            item for item in content["content_blocks"] if item["id"] == "content-15161-page-041"
        )
        body = page["layout_body"]
        unwrapped = _unwrap_layout_text_commands(body, HLA_SOURCE)
        self.assertNotIn(r"\HLAFixedBlock", unwrapped)
        self.assertNotIn(r"\HLAInvisibleFixedCenteredBlock", unwrapped)
        normalized = _latex_text(body, HLA_SOURCE)
        self.assertEqual(normalized.count("Figure 4---Joined federate state"), 1)
        self.assertIn(
            "Figure 4---Joined federate state These interdependencies are depicted",
            normalized,
        )
        self.assertIn("Prepared to Restore state (as indicated", normalized)
        self.assertTrue(normalized.endswith("are depicted in Figure 17. The fact"), normalized)


if __name__ == "__main__":
    unittest.main()

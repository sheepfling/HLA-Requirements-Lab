"""Acceptance tests for the source-owned 2010 requirement catalogs."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from hla_lab.core.hla_profile import HLA_SOURCE
from hla_lab.core.semantic_base import SourceRef
from hla_lab.core.semantic_model import load_document_model
from hla_lab.core.semantic_types import Requirement
from hla_lab.corpus.hla_semantic import load_hla_document_model
from hla_lab.traceability.requirement_closure import build_report
from tests.support import TEST_REPO_ROOT
from tools.migrations.complete_hla_2010_requirements import _promote

ROOT = TEST_REPO_ROOT


class RequirementClosure2010Tests(unittest.TestCase):
    def test_duplicate_text_at_another_source_location_does_not_cover_a_gap(self) -> None:
        root = ROOT / "topics" / "ieee" / "hla-1516.1-2010"
        model = load_hla_document_model(root)
        ids = {"req-e448d10a810c", "req-578db7799899"}
        repeated = [requirement for requirement in model.requirements if requirement.id in ids]
        self.assertEqual({item.source.line for item in repeated}, {11, 41})
        self.assertEqual(repeated[0].statement, repeated[1].statement)
        for item in repeated:
            with self.subTest(line=item.source.line):
                modified = model.model_copy(
                    update={
                        "requirements": tuple(r for r in model.requirements if r.id != item.id),
                        "requirement_api_bindings": tuple(
                            b for b in model.requirement_api_bindings if b.requirement_id != item.id
                        ),
                    }
                )
                with patch(
                    "hla_lab.traceability.requirement_closure.load_hla_document_model",
                    return_value=modified,
                ):
                    legacy = build_report((root,))
                    strict = build_report((root,), strict_source=True)
                self.assertTrue(legacy.passed)
                self.assertFalse(strict.passed)
                gaps = strict.documents[0].uncovered_source_ranges
                self.assertTrue(
                    any(
                        gap.path == item.source.path and gap.line == item.source.line
                        for gap in gaps
                    )
                )

    def test_full_coverage_requires_all_split_parts_and_accepts_combined_records(self) -> None:
        first = "The service shall preserve the input."
        second = "The service shall validate the result."
        root = Path("synthetic")
        model = load_hla_document_model(ROOT / "topics" / "ieee" / "hla-1516-2010")

        def requirement(identifier: str, text: str, line: int, end: int) -> Requirement:
            return Requirement(
                id=identifier,
                title=identifier,
                statement=text,
                kind="detailed",
                clause=None,
                extraction="explicit",
                coverage_kind="not-applicable",
                coverage_note="Synthetic fixture without a state machine",
                source=SourceRef(path="sample.tex", line=line, end_line=end),
            )

        merged = requirement("req-combined", first + " " + second, 5, 6)
        split = (
            requirement("req-first", first, 5, 5),
            requirement("req-second", second, 6, 6),
        )

        def audit(
            source: tuple[Requirement, ...], catalog: tuple[Requirement, ...]
        ) -> tuple[SourceRef, ...]:
            modified = model.model_copy(
                update={"requirements": catalog, "tables": (), "requirement_api_bindings": ()}
            )
            with (
                patch(
                    "hla_lab.traceability.requirement_closure.load_hla_document_model",
                    return_value=modified,
                ),
                patch("hla_lab.traceability.requirement_closure._surface_inputs", return_value=()),
                patch(
                    "hla_lab.traceability.requirement_closure._requirements", return_value=source
                ),
            ):
                report = build_report((root,), strict_source=True)
            return report.documents[0].uncovered_source_ranges

        self.assertEqual(audit((merged,), split), ())
        self.assertEqual(audit(split, (merged,)), ())
        self.assertEqual(audit((merged,), (split[0],)), (merged.source,))
        relocated = split[1].model_copy(
            update={"source": SourceRef(path="sample.tex", line=16, end_line=16)}
        )
        self.assertEqual(audit((merged,), (split[0], relocated)), (merged.source,))

    def test_omt_datatype_requirements_after_table_37_match_their_source_ranges(self) -> None:
        root = ROOT / "topics" / "ieee" / "hla-1516.2-2010"
        path = "clauses/clause04_omt_components_datatypes_notes.tex"
        heading = r"\subsubsection{Predefined encodings for constructed datatypes}"
        section_line = (root / path).read_text(encoding="utf-8").splitlines().index(heading) + 1
        document = build_report((root,), strict_source=True).documents[0]
        self.assertEqual(
            [
                ref
                for ref in document.uncovered_source_ranges
                if ref.path == path and ref.line >= section_line
            ],
            [],
        )

    def test_layout_comment_is_not_part_of_requirement_or_source_span(self) -> None:
        cases = (
            ("hla-1516-2010", "req-04334b71afc5", 5, "The following referenced documents"),
            ("hla-1516.2-2010", "req-ccb97a1947f6", 378, "For one-dimensional array datatypes"),
        )
        for document_id, requirement_id, line, prefix in cases:
            with self.subTest(document_id=document_id):
                root = ROOT / "topics" / "ieee" / document_id
                model = load_hla_document_model(root)
                item = next(record for record in model.requirements if record.id == requirement_id)
                self.assertEqual(item.source.line, line)
                self.assertTrue(item.statement.startswith(prefix))
                self.assertEqual(item.statement, item.machine_statement)
                report = build_report((root,), strict_source=True).documents[0]
                self.assertFalse(
                    any(
                        ref.path == item.source.path
                        and ref.line <= line <= (ref.end_line or ref.line)
                        for ref in report.uncovered_source_ranges
                    )
                )

    def test_omt_numbered_continuation_and_diagram_keep_their_own_prose(self) -> None:
        from hla_lab.corpus.hla_2010_semantic import _normative_candidates

        root = ROOT / "topics" / "ieee" / "hla-1516.2-2010"
        cases = (
            ("annexes/annex_c.tex", "warning shall be provided", 164, "If some but not all"),
            (
                "clauses/clause04_omt_components_hierarchies.tex",
                "fixed set of attribute types",
                260,
                "Each class of simulation domain objects",
            ),
        )
        for relative, fragment, line, prefix in cases:
            with self.subTest(relative=relative):
                rows = _normative_candidates((root / relative).read_text(encoding="utf-8"))
                (candidate,) = (
                    row for row in rows if fragment in row.statement and row.end_line == line
                )
                self.assertEqual(candidate.line, line)
                self.assertTrue(candidate.statement.startswith(prefix))

    def test_omt_annex_c_lead_ins_retain_the_first_conditions(self) -> None:
        root = ROOT / "topics" / "ieee" / "hla-1516.2-2010"
        items = {item.id: item for item in load_hla_document_model(root).requirements}
        for identifier, end, fragment in (
            ("req-7b8b02629fb9", 111, "the new dimension does not introduce conflict"),
            ("req-8e810207399b", 139, "for the candidate synchronizationPoint"),
            ("req-1d717ab21b50", 190, "for the candidate update rate"),
        ):
            with self.subTest(identifier=identifier):
                item = items[identifier]
                self.assertEqual(item.source.end_line, end)
                self.assertIn(fragment, item.statement)
                self.assertEqual(item.machine_statement, item.statement)

    def test_strict_2010_catalog_source_ranges_are_covered(self) -> None:
        report = build_report(strict_source=True)
        self.assertEqual(
            {
                item.document: item.uncovered_source_ranges
                for item in report.documents
                if item.uncovered_source_ranges
            },
            {},
        )
        self.assertTrue(report.passed, report.failures)

    def test_2010_catalogs_match_the_legacy_source_inventory(self) -> None:
        report = build_report()
        self.assertTrue(report.passed, report.failures)
        self.assertEqual(
            {
                item.document: (
                    item.requirements,
                    item.source_candidates,
                    item.explicit_requirements,
                    item.candidate_requirements,
                    item.requirement_reviews,
                    item.table_count,
                )
                for item in report.documents
            },
            {
                "hla-1516-2010": (56, 56, 56, 0, 0, 2),
                # Legacy candidates and semantic requirements are segmented
                # differently when source statements are split or combined.
                "hla-1516.1-2010": (1529, 1530, 1529, 0, 0, 111),
                "hla-1516.2-2010": (589, 583, 589, 0, 0, 76),
            },
        )

    def test_15161_2010_api_bindings_cover_the_frozen_catalog(self) -> None:
        document = next(
            item for item in build_report().documents if item.document == "hla-1516.1-2010"
        )
        self.assertEqual(document.api_binding_rows, 1611)
        self.assertEqual(document.api_binding_requirement_ids, 1529)
        self.assertEqual(document.missing_api_requirement_ids, ())
        self.assertEqual(document.unexpected_api_requirement_ids, ())

    def test_documents_without_api_surfaces_do_not_report_binding_gaps(self) -> None:
        for document in build_report().documents:
            if document.api_binding_rows == 0:
                self.assertEqual(document.api_binding_requirement_ids, 0)
                self.assertEqual(document.missing_api_requirement_ids, ())
                self.assertEqual(document.unexpected_api_requirement_ids, ())

    def test_all_2010_catalog_records_have_clean_spans_and_content_owners(self) -> None:
        roots = (
            ROOT / "topics" / "ieee" / "hla-1516-2010",
            ROOT / "topics" / "ieee" / "hla-1516.1-2010",
            ROOT / "topics" / "ieee" / "hla-1516.2-2010",
        )
        for root in roots:
            model = load_document_model(root, HLA_SOURCE)
            with self.subTest(document=root.name):
                self.assertTrue(all(item.source.end_line for item in model.requirements))
                self.assertTrue(
                    all(
                        not re.search(r"\\\\|\\\\linebreak", item.statement)
                        and not re.search(
                            r"(?:shall|must|to|the|of|and|or)\s*$",
                            item.statement,
                            re.I,
                        )
                        for item in model.requirements
                    )
                )
                requirement_ids = {item.id for item in model.requirements}
                block_ids = {
                    record_id for block in model.content_blocks for record_id in block.record_ids
                }
                element_ids = {
                    record_id
                    for element in model.content_elements
                    for record_id in element.record_ids
                }
                self.assertEqual(requirement_ids - block_ids, set())
                self.assertEqual(requirement_ids - element_ids, set())

        framework = load_document_model(roots[0], HLA_SOURCE)
        self.assertEqual(
            sum(item.coverage_kind == "not-applicable" for item in framework.requirements),
            12,
        )

    def test_completed_2010_migration_is_read_only(self) -> None:
        root = ROOT / "topics" / "ieee" / "hla-1516.1-2010"
        with patch(
            "tools.migrations.complete_hla_2010_requirements._write",
            side_effect=AssertionError("closed migration attempted a write"),
        ) as write:
            result = _promote(root)
        self.assertEqual(result["requirements"], 1529)
        write.assert_not_called()

    def test_closure_cli_is_machine_readable_and_enforced(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "hla_lab.traceability.requirement_closure",
                "--check",
                "--json",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        self.assertTrue(payload["passed"])
        self.assertEqual(
            {item["document"] for item in payload["documents"]},
            {"hla-1516-2010", "hla-1516.1-2010", "hla-1516.2-2010"},
        )


if __name__ == "__main__":
    unittest.main()

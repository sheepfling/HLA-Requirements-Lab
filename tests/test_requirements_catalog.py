"""Contract tests for the document-facing HLA catalog."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from hla_lab.cli import main
from hla_lab.core.semantic_model import (
    Clause,
    ComplianceCorpus,
    DocumentModel,
    Requirement,
    SourceRef,
)
from hla_lab.core.semantic_types import RequirementReview
from hla_lab.publication import requirements_catalog as catalog

DOCUMENT = "hla-1516.2-2025"
SOURCE = SourceRef(path="internal/fixture.tex", line=17)


def _model(
    statement: str = "The table shall include “A & B” <entry>, exactly once.",
) -> DocumentModel:
    return DocumentModel(
        document_id=DOCUMENT,
        clauses=(
            Clause(
                id="clause-4", number="4", title="Format", level=1, parent_id=None, source=SOURCE
            ),
        ),
        definitions=(),
        requirements=(
            Requirement(
                id="req-entry",
                title="Normative statement at internal/fixture.tex:17",
                statement=statement,
                kind="detailed",
                clause="4",
                coverage_kind="document-wide",
                coverage_note="This requirement applies to the document format.",
                source=SOURCE,
            ),
        ),
    )


def _install_fixture(monkeypatch: pytest.MonkeyPatch, model: DocumentModel) -> None:
    def fake_roots(root: Path, documents: tuple[str, ...]) -> tuple[Path, ...]:
        assert documents == (DOCUMENT,)
        return (root / "fixture",)

    def fake_load(roots: tuple[Path, ...], *, workspace_root: Path) -> ComplianceCorpus:
        assert roots == (workspace_root / "fixture",)
        return ComplianceCorpus(documents=(model,))

    monkeypatch.setattr(catalog, "document_roots", fake_roots)
    monkeypatch.setattr(catalog, "load_hla_corpus", fake_load)


def test_cli_exports_crosswalk_and_escaped_offline_prose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = _model()
    _install_fixture(monkeypatch, model)
    args = ["--root", str(tmp_path), "catalog", "--document", DOCUMENT, "--output"]
    csv_path = tmp_path / "requirements.csv"
    html_path = tmp_path / "requirements.html"
    assert main([*args, str(csv_path)]) == 0
    assert main([*args, str(html_path)]) == 0
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.DictReader(stream)) == [
            {
                "qualified_id": f"{DOCUMENT}:req-entry",
                "requirement_id": "req-entry",
                "standard": "IEEE 1516.2-2025",
                "document_title": "Object Model Template (OMT) Specification",
                "clause": "4",
                "requirement_kind": "detailed",
                "statement": model.requirements[0].statement,
            }
        ]
    html = html_path.read_text(encoding="utf-8")
    assert "A &amp; B” &lt;entry&gt;, exactly once." in html
    assert f"{DOCUMENT}:req-entry" in html
    assert "Clause 4" in html
    for output in (html, csv_path.read_text(encoding="utf-8-sig")):
        assert "fixture.tex" not in output
        assert "github.com" not in output
        assert "sheepfling" not in output


def test_reviewed_non_normative_candidates_are_omitted() -> None:
    model = _model()
    candidate = model.requirements[0].model_copy(
        update={"id": "candidate-example", "extraction": "candidate"}
    )
    subject = model.model_copy(
        update={
            "requirements": (*model.requirements, candidate),
            "requirement_reviews": (
                RequirementReview(
                    requirement_id=candidate.id,
                    status="non-normative",
                    reason="An illustrative example.",
                    source=SOURCE,
                ),
            ),
        }
    )
    assert [row.requirement_id for row in catalog.catalog_rows((subject,))] == ["req-entry"]
    with pytest.raises(ValueError, match="unresolved requirement candidates"):
        catalog.catalog_rows((subject.model_copy(update={"requirement_reviews": ()}),))


def test_projection_rejects_internal_references() -> None:
    with pytest.raises(ValueError, match="internal reference in requirement text"):
        catalog.catalog_rows((_model("See https://github.com/example/example/blob/main/file."),))


@pytest.mark.parametrize("statement", ["  =1+1", "\ufeff\u200b\t=1+1", "\uff1d1+1"])
def test_csv_formula_rejection_does_not_clobber_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statement: str
) -> None:
    _install_fixture(monkeypatch, _model(statement))
    output = tmp_path / "existing.csv"
    output.write_bytes(b"keep this")
    with pytest.raises(ValueError, match="formula-like"):
        catalog.write_requirements_catalog(tmp_path, output, (DOCUMENT,))
    assert output.read_bytes() == b"keep this"


def test_cli_reports_a_document_missing_from_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing_document(root: Path, documents: tuple[str, ...]) -> tuple[Path, ...]:
        raise KeyError(documents[0])

    monkeypatch.setattr(catalog, "document_roots", missing_document)
    output = tmp_path / "requirements.csv"
    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "catalog",
                "--document",
                DOCUMENT,
                "--output",
                str(output),
            ]
        )
        == 2
    )
    assert "document missing from corpus catalog" in capsys.readouterr().err
    assert not output.exists()

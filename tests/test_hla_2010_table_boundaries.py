from pathlib import Path

import pytest

from hla_lab.core.hla_profile import HLA_SOURCE
from hla_lab.core.semantic_model import load_document_model
from hla_lab.corpus.hla_2010_semantic import _tables
from hla_lab.generation.reflowable_renderer import _render_operations, _render_tables
from hla_lab.publication.publication_contract import default_publication_profile


def test_nested_tables_do_not_absorb_intervening_prose(tmp_path: Path) -> None:
    source = tmp_path / "mixed.tex"
    source.write_text(
        "\n".join(
            (
                r"\begin{tabularx}{\linewidth}{ll}",
                r"first & one \\",
                r"\end{tabularx}",
                r"Prose between tables. % \end{tabular}",
                r"\begin{momtabletypeset}",
                r"\begin{tabular}{ll}",
                r"second & two \\",
                r"\end{tabular}",
                r"\end{momtabletypeset}",
            )
        ),
        encoding="utf-8",
    )
    tables = _tables(tmp_path, (source,))
    assert [table.number for table in tables] == ["1", "2", "3"]
    assert [table.source.end_line for table in tables] == [3, 9, 8]
    assert all("Prose between" not in cell.text for table in tables for cell in table.cells)


@pytest.mark.parametrize(
    "lines, message",
    [
        (r"\begin{tabularx}" + "\n" + r"\end{tabular}", "Unexpected end of tabular at line 2"),
        (r"\begin{tabularx}" + "\n" + r"% \end{tabularx}", "Unclosed tabularx at line 1"),
    ],
)
def test_malformed_tables_do_not_consume_trailing_content(
    tmp_path: Path, lines: str, message: str
) -> None:
    source = tmp_path / "broken.tex"
    source.write_text(lines, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        _tables(tmp_path, (source,))


def test_legacy_omt_source_tables_end_before_unrelated_prose() -> None:
    root = Path(__file__).resolve().parents[1] / "topics/ieee/hla-1516.2-2010"
    source = root / "clauses/clause04_omt_components_datatypes_notes.tex"
    tables = _tables(root, (source,))
    assert [table.source.end_line for table in tables[:3]] == [43, 75, 144]
    assert not any(
        "the first column (name) shall identify the name of the basic data representation"
        in cell.text.lower()
        for table in tables
        for cell in table.cells
    )


@pytest.mark.parametrize(
    ("document_id", "phrase"),
    [
        ("hla-1516.1-2010", "the time management services and associated mechanisms provide"),
        (
            "hla-1516.2-2010",
            "the first column (name) shall identify the name of the basic data representation",
        ),
    ],
)
def test_legacy_publication_keeps_scoped_prose_out_of_tables(document_id: str, phrase: str) -> None:
    root = Path(__file__).resolve().parents[1] / "topics/ieee" / document_id
    model = load_document_model(root, HLA_SOURCE)
    profile = default_publication_profile((document_id,))
    operations = "\n".join(_render_operations(model, profile)).lower()
    tables = "\n".join(_render_tables(model, profile)).lower()
    assert operations.count(phrase) == 1
    assert phrase not in tables

    recovered = next(
        element
        for element in model.content_elements
        if phrase in element.text.lower() and element.source.end_line is not None
    )
    table = next(t for t in model.tables if t.source.path == recovered.source.path)
    overlapping = recovered.model_copy(update={"source": table.source})
    control = model.model_copy(
        update={
            "content_elements": tuple(
                overlapping if e.id == recovered.id else e for e in model.content_elements
            ),
        }
    )
    assert phrase not in "\n".join(_render_operations(control, profile)).lower()

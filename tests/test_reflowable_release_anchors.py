from pathlib import Path

import fitz
import pytest

from hla_lab.publication.release_check import _check_pdf_semantic_anchors


def _publication(page_count: int, entries: tuple[tuple[str, int], ...]) -> fitz.Document:
    pdf = fitz.open()
    for _ in range(page_count):
        page = pdf.new_page()
        page.insert_text((70, 70), "Rendered publication")
    names = " ".join(f"({name}) [{pdf.page_xref(page)} 0 R /XYZ 0 0 0]" for name, page in entries)
    pdf.xref_set_key(pdf.pdf_catalog(), "Names", f"<< /Dests << /Names [{names}] >> >>")
    reopened = fitz.open(stream=pdf.tobytes(), filetype="pdf")
    pdf.close()
    return reopened


def _source(path: Path, *names: str) -> Path:
    path.write_text(
        "\n".join(rf"\hypertarget{{{name}}}{{}}" for name in names),
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize("page_count", [2, 4])
def test_reflow_accepts_destinations_independent_of_pagination(
    tmp_path: Path, page_count: int
) -> None:
    tex = _source(tmp_path / "generated.tex", "first", "last")
    with _publication(page_count, (("first", 0), ("last", page_count - 1))) as pdf:
        assert _check_pdf_semantic_anchors("reflow", pdf, tex) == (2, [])


def test_same_page_count_does_not_hide_a_missing_destination(tmp_path: Path) -> None:
    tex = _source(tmp_path / "generated.tex", "first", "last")
    with _publication(2, (("first", 0), ("unrelated", 1))) as pdf:
        total, failures = _check_pdf_semantic_anchors("reflow", pdf, tex)
    assert total == 2
    assert failures == ["reflow: PDF is missing 1 of 2 semantic destinations (first: last)"]


def test_missing_empty_and_duplicate_anchor_sources_fail_closed(tmp_path: Path) -> None:
    source = tmp_path / "generated.tex"
    with _publication(2, (("first", 0),)) as pdf:
        assert (
            "missing generated anchor source"
            in _check_pdf_semantic_anchors("reflow", pdf, source)[1][0]
        )
        assert (
            "no semantic destinations"
            in _check_pdf_semantic_anchors("reflow", pdf, _source(source))[1][0]
        )
        assert (
            "repeats semantic destinations"
            in _check_pdf_semantic_anchors("reflow", pdf, _source(source, "first", "first"))[1][0]
        )

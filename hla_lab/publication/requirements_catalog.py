"""Export the HLA requirements and their document and clause crosswalk."""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, fields
from html import escape
from pathlib import Path

from hla_lab.core.semantic_model import DocumentModel
from hla_lab.corpus.hla_semantic import load_hla_corpus
from hla_lab.paths import document_roots

STANDARDS = {
    "hla-1516-2025": ("IEEE 1516-2025", "Framework and Rules"),
    "hla-1516.1-2025": ("IEEE 1516.1-2025", "Federate Interface Specification"),
    "hla-1516.2-2025": ("IEEE 1516.2-2025", "Object Model Template (OMT) Specification"),
}
_INTERNAL = re.compile(
    r"\bsheepfling\b|\bgithub\.com\b|\bHLA Requirements Lab\b|\.tex:\d+", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class CatalogRow:
    """One requirement and its public-facing document crosswalk."""

    qualified_id: str
    requirement_id: str
    standard: str
    document_title: str
    clause: str
    requirement_kind: str
    statement: str


def catalog_rows(documents: Iterable[DocumentModel]) -> tuple[CatalogRow, ...]:
    """Project explicit requirements without including internal metadata."""
    rows: list[CatalogRow] = []
    seen: set[str] = set()
    for model in documents:
        standard, title = STANDARDS[model.document_id]
        reviews = model.requirement_review_counts()
        if reviews["unreviewed"] or reviews["deferred"]:
            raise ValueError(f"{standard} has unresolved requirement candidates")
        for item in model.ordered_requirements():
            if item.extraction != "explicit":
                continue
            qid = f"{model.document_id}:{item.id}"
            if not item.clause or not item.statement.strip() or qid in seen:
                raise ValueError(f"{qid}: duplicate ID, missing clause, or missing statement")
            # Refuse a leak instead of silently rewriting requirement prose.
            if _INTERNAL.search(item.statement):
                raise ValueError(f"{qid}: internal reference in requirement text")
            seen.add(qid)
            rows.append(
                CatalogRow(qid, item.id, standard, title, item.clause, item.kind, item.statement)
            )
    return tuple(rows)


def render_catalog_html(rows: Sequence[CatalogRow]) -> str:
    """Render a self-contained reading copy without external resources."""
    parts = [
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>HLA 2025 Requirements Catalog</title>",
        "<style>body{font:1rem/1.6 system-ui;max-width:54rem;margin:2rem auto;padding:0 1rem}"
        "article{border-top:1px solid #bbb;padding:.8rem 0}p{white-space:pre-wrap}"
        "code{overflow-wrap:anywhere}@media print{article{break-inside:avoid}}</style>",
        "</head><body><h1>HLA 2025 Requirements Catalog</h1>",
        f"<p>{len(rows):,} canonical requirements.</p>",
        "<p>Each entry maps a catalog ID to its source standard and clause. "
        "Catalog IDs are not IEEE-assigned numbers. This is a reference catalog, "
        "not an official edition of the standards.</p>",
    ]
    for standard, title in STANDARDS.values():
        group = tuple(row for row in rows if row.standard == standard)
        if not group:
            continue
        parts.append(f"<section><h2>{escape(standard)}: {escape(title)}</h2>")
        for row in group:
            parts.append(
                f"<article><h3>Clause {escape(row.clause)}</h3>"
                f"<code>{escape(row.qualified_id)}</code>"
                f"<p>{escape(row.statement)}</p></article>"
            )
        parts.append("</section>")
    return "\n".join((*parts, "</body></html>", ""))


def _formula_like(value: str) -> bool:
    normalized = unicodedata.normalize("NFKC", value)
    for char in normalized:
        if not char.isspace() and unicodedata.category(char) not in {"Cc", "Cf"}:
            return char in "=+-@"
    return False


def write_requirements_catalog(
    corpus_root: Path,
    output: Path,
    documents: Sequence[str] = tuple(STANDARDS),
) -> int:
    """Write the selected 2025 documents as UTF-8 CSV or offline HTML."""
    suffix = output.suffix.lower()
    if suffix not in {".csv", ".html"}:
        raise ValueError("catalog output must have a .csv or .html extension")
    if not documents or len(documents) != len(set(documents)) or set(documents) - STANDARDS.keys():
        raise ValueError("select distinct 2025 HLA document IDs")
    try:
        roots = document_roots(corpus_root, documents)
    except KeyError as error:
        raise ValueError(f"document missing from corpus catalog: {error}") from error
    rows = catalog_rows(load_hla_corpus(roots, workspace_root=corpus_root).documents)
    if not rows:
        raise ValueError("catalog contains no canonical requirements")
    if suffix == ".csv":
        # Validate before opening the output; preserve text without adding escape prefixes.
        values = tuple(astuple(row) for row in rows)
        if any(_formula_like(value) for row in values for value in row):
            raise ValueError("catalog contains a spreadsheet formula-like field; use HTML")
        with output.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(field.name for field in fields(CatalogRow))
            writer.writerows(values)
    else:
        output.write_text(render_catalog_html(rows), encoding="utf-8")
    return len(rows)

"""Check that the 1516.2 PDF matches its canonical source navigation map."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, cast

import pymupdf as fitz


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify page count, page labels, bookmarks, and links in the built PDF."
    )
    parser.add_argument("pdf", type=Path, help="built PDF to verify")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("canonical/lab-navigation.json"),
        help="navigation manifest (default: canonical/lab-navigation.json)",
    )
    return parser.parse_args()


def _close_sequence(actual: Any, expected: list[float], *, tolerance: float = 0.05) -> bool:
    try:
        return len(actual) == len(expected) and all(
            math.isclose(float(value), float(target), rel_tol=0.0, abs_tol=tolerance)
            for value, target in zip(actual, expected, strict=True)
        )
    except (TypeError, ValueError):
        return False


def _link_matches(actual: dict[str, Any], actual_page: int, expected: dict[str, Any]) -> bool:
    kind_names = {
        fitz.LINK_GOTO: "goto",
        fitz.LINK_URI: "uri",
        fitz.LINK_NAMED: "named",
    }
    if actual_page != int(expected["source_page"]):
        return False
    kind = actual.get("kind")
    if not isinstance(kind, int) or kind_names.get(kind) != expected["type"]:
        return False
    if not _close_sequence(actual.get("from", ()), expected["rectangle"]):
        return False

    if expected["type"] == "uri":
        return actual.get("uri") == expected.get("uri")
    if expected["type"] == "named":
        return actual.get("name", actual.get("nameddest")) == expected.get("name")
    if expected["type"] == "goto":
        if actual.get("page") != int(expected["target_page"]):
            return False
        target_point = expected.get("target_point")
        if target_point is not None and not _close_sequence(actual.get("to", ()), target_point):
            return False
        return math.isclose(
            float(actual.get("zoom", 0.0)),
            float(expected.get("zoom", 0.0)),
            rel_tol=0.0,
            abs_tol=0.001,
        )
    return False


def verify(pdf_path: Path, manifest_path: Path) -> dict[str, int]:
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    with fitz.open(pdf_path) as document:
        expected_pages = int(payload["page_count"])
        if document.page_count != expected_pages:
            raise ValueError(
                f"Page-count mismatch: PDF has {document.page_count}, "
                f"manifest expects {expected_pages}"
            )

        expected_outline = payload["outline"]
        outline = document.get_toc()
        if outline != expected_outline:
            raise ValueError(
                f"Outline mismatch: PDF has {len(outline)} entries, "
                f"manifest expects {len(expected_outline)}"
            )

        expected_labels = payload["page_labels"]
        labels = document.get_page_labels()
        if labels != expected_labels:
            raise ValueError("Page-label rules do not match the navigation manifest")

        expected_links = payload["links"]
        actual_links = [
            (page_number, link)
            for page_number in range(document.page_count)
            for link in document[page_number].get_links()
        ]
        link_count = len(actual_links)
        target_checks = payload.get("outline_text_checks", ())
        # Marker-checked builds preserve native links as well as manifest overlays.
        if not target_checks and link_count != len(expected_links):
            raise ValueError(
                f"Link-count mismatch: PDF has {link_count}, manifest expects {len(expected_links)}"
            )

        for index, record in enumerate(expected_links):
            source_page = int(record["source_page"])
            if not 0 <= source_page < document.page_count:
                raise ValueError(f"Link {index} has invalid source page {source_page}")
            if record["type"] == "goto":
                target_page = int(record["target_page"])
                if not 0 <= target_page < document.page_count:
                    raise ValueError(f"Link {index} has invalid target page {target_page}")

            match_index = next(
                (
                    candidate_index
                    for candidate_index, (actual_page, actual_link) in enumerate(actual_links)
                    if _link_matches(actual_link, actual_page, record)
                ),
                None,
            )
            if match_index is None:
                raise ValueError(
                    f"Link {index} does not match the PDF at source page {source_page}: "
                    f"expected {record['type']} link to its manifest destination"
                )
            actual_links.pop(match_index)

        first_page = document[0].get_text()
        if "HLA Requirements Lab" not in first_page:
            raise ValueError("First PDF page is missing the Requirements Lab cover")
        if document[0].get_label() != "Front Cover":
            raise ValueError("First PDF page is missing the Front Cover page label")
        if target_checks:
            for page_number, marker in target_checks:
                if not 1 <= page_number <= document.page_count:
                    raise ValueError(f"Invalid outline marker page {page_number}: {marker!r}")
                text = " ".join(document[page_number - 1].get_text().casefold().split())
                if " ".join(marker.casefold().split()) not in text:
                    raise ValueError(f"Outline marker not found on page {page_number}: {marker!r}")
            for index in range(1, document.page_count - 1):
                page = document[index]
                if page.get_label() != str(index + 1):
                    raise ValueError(f"Unexpected body page label on physical page {index + 1}")
                lines = cast(str, page.get_text()).splitlines()
                if not lines or lines[-1].strip() != str(index + 1):
                    raise ValueError(f"Unexpected printed body page number on page {index + 1}")
        else:
            body_lines = [
                line.strip()
                for line in cast(str, document[12].get_text()).splitlines()
                if line.strip()
            ]
            if not body_lines or body_lines[0] != "12":
                raise ValueError("Physical page 13 is missing its printed footer number 12")
        back = document[document.page_count - 1]
        if back.get_label() != "Back Cover" or "RAISING THE" not in back.get_text():
            raise ValueError("Last PDF page is missing the reconstructed back-cover text")

        return {
            "pages": document.page_count,
            "outline_entries": len(outline),
            "page_label_rules": len(labels),
            "links": link_count,
        }


def main() -> None:
    arguments = parse_args()
    counts = verify(arguments.pdf, arguments.manifest)
    print(
        f"Verified {arguments.pdf}: {counts['pages']} pages, "
        f"{counts['outline_entries']} bookmarks, {counts['page_label_rules']} page-label rules, "
        f"{counts['links']} links."
    )


if __name__ == "__main__":
    main()

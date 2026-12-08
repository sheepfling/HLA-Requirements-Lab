# Publication products

Each edition's HLA semantic corpus supports four independent destinations. They share
typed source records, but none requires another publication's generated files
or PDF output.

| Publication                                   | Purpose                                                                                                                 | Build roots                                |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| `hla-unofficial-faithful-reconstruction-2010` | The three 2010 faithful reconstructions used as provenance for the 2010 semantic corpus.                                | 1516, 1516.1, and 1516.2 faithful projects |
| `hla-unofficial-faithful-reconstruction-2025` | Non-authoritative, page-faithful recreations used for provenance and visual comparison.                                 | 1516, 1516.1, 1516.2 faithful projects     |
| `hla-hierarchy-reconstruction-2010`           | Reflowable hierarchy-first reconstruction of the 2010 corpus.                                                           | `hla-semantic-derivative-2010`             |
| `hla-hierarchy-reconstruction-2025`           | Reflowable hierarchy-first reconstruction that exposes clauses, relationships, definitions, tables, and state behavior. | `hla-semantic-derivative-2025`             |
| `hla-rti-compliance-requirements-2010`        | Implementation-facing 2010 requirements, transitions, evidence, JSON, and normalized CSV projections.                   | `hla-rti-compliance-2010`                  |
| `hla-rti-compliance-requirements-2025`        | Implementation-facing requirements, transitions, evidence, JSON, and normalized CSV projections.                        | `hla-rti-compliance-2025`                  |

The source-controlled [registry](../data/publications.json) maps a publication
to its explicit release-project IDs. Its members and expected PDFs are defined
in [the release manifest](../data/release/documents.json).

```console
# Inspect destinations.
hla-lab publish

# Build, clean, or release-check one destination only.
hla-lab publish hla-hierarchy-reconstruction-2025
hla-lab publish --clean hla-rti-compliance-requirements-2025
python -m hla_lab.publication.release_check --publication hla-unofficial-faithful-reconstruction-2025 --json
```

To add a destination, add a document-local build root and release-project
record, then add one publication record naming that project. To remove a
destination, remove its publication record; its independent source tree may be
retained or removed separately. Generated output remains ignored in either
case.

Faithful products intentionally start at the retained technical body. Covers,
back covers, standards notices, participant lists, contents pages, and other
source front matter are excluded by the data-driven
`faithful_body_exclude_path_parts` setting in `data/release/documents.json`.
The semantic corpus remains complete; this only trims the document view used by
the lab's requirements and traceability workflows.


## Standalone 2025 requirements catalog

Run either command from a corpus checkout:

```sh
hla-lab --root . catalog --output hla-2025.csv
hla-lab --root . catalog --output hla-2025.html
```

Both formats inline the canonical requirement text and map each stable
`qualified_id` to the originating IEEE standard and clause. The IDs are catalog
identifiers, not IEEE-assigned numbers. The HTML is readable offline, and the CSV
is one row per canonical requirement. The default covers IEEE 1516-2025,
1516.1-2025 and 1516.2-2025. To export a subset, pass a repeatable
`--document` option such as `--document hla-1516.2-2025`. The destination's
parent directory must already exist.

This is a document-facing projection, not the internal source audit or
the compliance evidence bundle. It leaves out repository locations,
source-adapter metadata, and excluded candidate records. It refuses to
publish a partial catalog if any candidate is unreviewed or deferred.
The generated files are local deliverables; do not commit or distribute
source-derived exports without the appropriate rights.

# Licensing

Decision recorded 2026-12-13.

## Code — Apache-2.0

Applies to everything under `benchmark/` (schemas are treated as code for
licensing purposes) and to `pyproject.toml`. Full text in `LICENSE`.

Reasons: explicit patent grant; compatible with most commercial and academic
use; easy for baselines and adapters to adopt.

## Documentation and annotations — CC BY 4.0

Applies to `README.md`, `benchmark/README.md`, `benchmark/benchmark-card.md`,
`benchmark/spec/states.md`, `benchmark/spec/FREEZE.md`, `benchmark/annotation/B-SHEET-GUIDE.md`,
`docs/`, the question banks under `benchmark/questions/`, and the annotation
records under `benchmark/annotation/extraction/`.

License text: https://creativecommons.org/licenses/by/4.0/legalcode

Reasons: allows reuse with attribution; does not impose share-alike on
downstream benchmark adapters; suitable for schema docs, annotation guidelines
and derived labels.

## Data — not relicensed

The source documents are third-party works (SEC EDGAR filings). This repository
does not redistribute them and does not relicense them. For each source it
records the public URL, retrieval date and SHA-256; `benchmark/registry/fetch_docs.py`
downloads and verifies them locally. Evidence spans are short excerpts kept for
verification, as described in `docs/SOURCING.md`.

## Still open

1. Contributor license agreement or DCO requirement for outside contributions.
2. Name and trademark policy for the benchmark and any future leaderboard.

## Earlier note

Until 2026-12-13 no license had been selected and this repository was not
published. The items above were decided by the authors on that date.

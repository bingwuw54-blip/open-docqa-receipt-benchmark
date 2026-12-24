# Open Document-QA Receipt Benchmark

A public benchmark for the failure mode that matters in financial document QA:
a confident answer supported by the **wrong legal entity, the wrong fiscal period,
a superseded version, or a deleted disclosure**.

Most document-QA evaluations ask whether an answer contains the right string.
In regulated work that is not the failure that hurts. The benchmark therefore
scores **false passes** — substantive answers given on cases where the correct
behaviour is to refuse — and it builds its gold by construction: every trap is a
deterministic view over a document graph, so labels cannot drift with the annotator.

**Showcase:** [The answer looked right. The evidence did not.](https://bingwuw54-blip.github.io/open-docqa-receipt-benchmark/) — a visual walkthrough of the false-pass problem, the four trap overlays, and what the pilot does and does not claim.

## What is here

```
benchmark/
  spec/
    receipt.schema.json     # receipt/1.0: machine-readable answer/evidence/refusal contract
    states.md               # states/1.0: four-state semantics + false-pass definition
    FREEZE.md               # freeze record, hashes, pre-freeze reconciliation
    receipt.example.json    # reference emission, scored by the tests
  schema/case.schema.json   # gold case + four trap overlays
  registry/                 # document graph: real SEC EDGAR accessions, URLs, hashes
  questions/                # 15 bilingual questions per issuer (10 answerable + 5 constructed)
  generator/                # deterministic trap builder, evaluator, case assembler, pilot builder
  annotation/               # machine pre-annotation records, kappa gate, annotator guide
  baselines/                # BM25 citation-only control; LLM arm with binding metadata
  examples/                 # fictitious issuer, smoke test only
  tests/
docs/                       # licensing decision, sourcing policy, roadmap, showcase page
```

## Status (2026-12-13)

- **Frozen:** `receipt/1.0` and `states/1.0`. `benchmark/tests/test_spec_freeze.py`
  recomputes the frozen hashes on every run; editing either file without a version
  bump breaks the build.
- **Pilot built:** 3 SEC EDGAR issuers (Alibaba, Baidu, Trip.com Group), 15 bilingual
  questions each, document graph with real accession URLs, machine pre-annotation,
  and a single-reviewer gold pass (45 questions: 41 approved as-is, 4 corrected).
- **First baseline round run:** a BM25 citation-only control, an LLM arm given the
  evidence text without binding metadata, and the same LLM given explicit
  subject/period/version metadata. False passes on unanswerable runs: **62/62**,
  **47/69**, **0/69**; clean answerable accuracy barely moved (24/31 vs 25/31).
  One reviewer, one model, cases clustered by issuer — preliminary, not a
  benchmark result. Per-question results are not in this repository.
- **Not done:** double annotation (the kappa gate exists, the second annotator does
  not), further models, the human user study, and a locked test release.

## Quickstart

No third-party dependencies are required for the schema, generator, evaluator and tests.

```bash
python -m pytest                      # 27 pass; 1 skips until the workbook is built
python -m benchmark.generator.build_pilot --out benchmark/annotation/workbook
python -m benchmark.generator.assemble_cases \
    --extraction benchmark/annotation/extraction/baidu_machine.jsonl --out /tmp/cases
python -m benchmark.baselines.run_baselines --cases /tmp/cases --out /tmp/scores
python -m benchmark.registry.fetch_docs --dry-run     # source URLs and hashes
```

`benchmark/baselines/run_llm_baseline.py` calls a model through the `arkcli`
command-line tool and needs its own login; it is included as the reference
implementation of the LLM arm, not as a turnkey script.

## Data boundary

This repository contains **no customer documents, no production database, and no
PDFs**. Source filings are third-party works: the repository ships URLs, retrieval
dates, content hashes and short evidence spans, and `benchmark/registry/fetch_docs.py`
rebuilds the corpus locally and verifies it by hash. See `docs/SOURCING.md`.

The deployment case study and the paper drafts are **not** part of this repository.

## Licensing

- Code: **Apache-2.0** (`LICENSE`).
- Documentation, schemas and annotations: **CC BY 4.0**.
- Source filings are not relicensed; see `docs/LICENSING.md`.

## Citation

A citation entry will be added when the accompanying paper is public.

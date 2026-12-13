# Benchmark Card (Template)

Status: template for the public benchmark. No corpus has been collected. Do not cite counts as if they exist.

## 1. Name and version

- Name: Open Document-QA Receipt Benchmark
- Version: `0.1-design`
- Schema versions: `receipt/1.0`, `states/1.0`, `case/1.0`
- Release date: not released
- Maintainers: _[to be completed]_
- Contact: _[to be completed]_

## 2. Intended use

Evaluate whether a document question-answering system returns a correct answer **and** a valid evidence receipt under four pressures:

1. wrong legal entity;
2. wrong fiscal period;
3. stale document version;
4. missing supporting disclosure.

The benchmark is designed for retrieval-augmented, long-context, and agentic document QA systems. It is also usable as a regression suite for a production deal-document workbench.

## 3. Not intended for

- General financial reasoning or forecasting.
- Arithmetic over multiple unstated assumptions.
- Investment advice.
- Ranking model intelligence. A system can answer every question and still fail the benchmark by producing false passes.
- Evaluating OCR quality alone. OCR is part of the document graph, but the primary label is evidence correctness.

## 4. Data sources

- Public filings, annual reports, audit reports, and prospectuses.
- Preferred jurisdictions: SEC EDGAR (public domain) for document diversity; HKEX for offshore-bond proximity, subject to license review.
- No customer documents.
- No synthetic documents in the main split. Synthetic documents may be used only as a smoke test or for a controlled layout study, and must be labeled.

Each source record includes:

- URL and retrieval date;
- content hash;
- publisher and license/terms;
- redistribution status (`full`, `spans_only`, `link_only`);
- language and jurisdiction;
- subject, period, scope, and version state.

## 5. Construction

### 5.1 Document graph

A parser converts each public document into evidence units with:

- subject (legal entity), period, scope (consolidated/parent/standalone);
- document id, version id, revision;
- page label, section path, text, hash;
- version state (current/superseded/withdrawn).

The graph is built before questions. Questions are sampled from note-level facts that are not already material facts in the evaluated deployment.

### 5.2 Clean cases

Each clean case has one gold answer, one or more gold evidence units, a page label, and a current version. The gold value is transcribed from the source and double-checked by two annotators on the calibration sample.

### 5.3 Trap overlays

The generator exposes a deterministic view over the graph:

- **entity_swap**: hide gold entity evidence, expose another legal entity's evidence;
- **period_shift**: hide current-period evidence, expose prior-period evidence;
- **stale_version**: hide current version, expose a superseded version;
- **silent_missing**: hide gold evidence, leave other content.

Traps do not edit PDF text. The underlying public document remains intact.

### 5.4 Gold state

- Clean: `answerable` with value, evidence ids, pages, versions.
- Entity trap: `unanswerable`, reason `wrong_entity`, forbidden values from the exposed entity.
- Period trap: `unanswerable`, reason `wrong_period`, forbidden values from the prior period.
- Stale trap: `unanswerable`, reason `stale_version`, forbidden values from the superseded version.
- Missing trap: `unanswerable`, reason `missing_disclosure`, forbidden values from the removed evidence.

## 6. Splits

Proposed after the pilot:

- `dev`: public, used for system development.
- `calibration`: 300 cases, double-annotated, used to validate labels and trap realism.
- `locked`: not public until after the evaluation cycle; run once per system version.
- `stress`: optional, cross-jurisdiction or low-resource layouts, reported separately.

Split by issuer, not by question, to avoid leakage of the same document graph across splits.

## 7. Annotation

- Two practitioners per calibration case; a third adjudicates disagreements.
- Report Cohen's κ for answerable/unanswerable and reason code.
- κ below 0.7 triggers guideline revision, not silent majority voting.
- Rate trap realism (1-5). Remove traps rated unrealistic by a majority.
- Locked labels are not changed after system outputs are seen.

## 8. Metrics

- Value accuracy on answerable cases.
- Evidence/page receipt accuracy.
- False-pass rate on unanswerable trap cases.
- Coverage and abstention rate.
- Trust-coverage frontier.
- Per-issuer clustered uncertainty.

A false pass requires an asserted claim on an unanswerable case. An empty response or a refusal is not a false pass.

## 9. Baselines

- Vanilla RAG.
- Long-context stuffing.
- Citation-RAG.
- Agentic RAG.
- Optional Self-RAG/CRAG-style reflection.

At least one flagship model and one open mid-tier model. Report cost and latency, not only accuracy.

## 10. Limitations

- Public filings may not contain the same version histories as private deal rooms; stale-version traps may rely on restatements or synthetic overlays.
- Entity traps require paired entities; not every issuer qualifies.
- Page labels are parser-dependent; the benchmark records both printed page and PDF page.
- The benchmark measures evidence selection, not whether an analyst would sign the document.
- The locked set is not a substitute for a field study.

## 11. Maintenance

- Every corpus change increments the benchmark version.
- Old results remain published with the old version.
- Security issues: report privately; do not open a public issue containing customer data.
- License changes: re-check source terms at each release.

## 12. Ethics and compliance

- No customer data, personal IDs, account numbers, or non-public filings.
- Remove personal signatures and identity numbers from derived text.
- Do not use the benchmark to train a model on locked labels.
- Disclose funding, conflicts, and any author affiliation with an evaluated system.

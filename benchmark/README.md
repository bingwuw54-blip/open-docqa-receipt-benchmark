# Open Document-QA Receipt Benchmark

Status: **v0.1 pilot.** `receipt/1.0` and `states/1.0` are frozen and hash-enforced by the tests. The 3-issuer pilot is built (registry with real EDGAR accessions, 15 bilingual questions per issuer, machine pre-annotation, single-reviewer gold) and one baseline round has been run; the numbers are reported in the paper draft, not here. Not done: double annotation, further models, the human user study, and a locked test release. Per-question results are not in this repository.

## Why this exists

Most document-QA evaluations ask whether an answer contains the right string. That is not the failure mode that matters in finance. The failure mode is a confident answer supported by the wrong legal entity, the wrong fiscal period, a superseded version, or a deleted disclosure. A benchmark that scores this failure mode needs gold that is constructed, not judged after the fact.

The asset is therefore:

1. **Real public documents** with real layout, footnotes, comparatives, and OCR noise.
2. **A document graph** that records subject, period, version, page, evidence span, and source URL.
3. **Trap overlays** that are deterministic views over the graph, not hand-written fake answers.
4. **A receipt schema** and four-state metric that any system can be mapped into.
5. **A calibration sample** annotated by practitioners for label validity and trap realism.

The benchmark is the shared substrate for a mechanism paper and a deployment paper. The mechanism paper owns the failure taxonomy and ablations; the deployment paper owns the production case study and the user-facing study. Both use the same schema, terms, and locked test.

## What is in this directory

```
benchmark/
  spec/
    receipt.schema.json     # machine-readable answer/evidence contract
    states.md               # four-state semantics + false-pass definition
    FREEZE.md               # freeze record: hashes, reconciliation notes
    receipt.example.json    # reference emission, scored by the tests
  schema/
    case.schema.json        # gold case + four trap overlays
  registry/
    manifest.json           # pilot source manifest (real EDGAR accessions)
    issuers/*.json          # document graph: subjects, documents, versions
    validate.py             # registry <-> questions cross-validation
  questions/
    *.jsonl                 # 15 questions per issuer (10 answerable + 5 constructed)
  generator/
    traps.py                # deterministic trap builder + evaluator
    build_pilot.py          # variant manifest + extraction tasks + annotation sheets
  annotation/
    compute_kappa.py        # Phase 2 gate: Cohen's kappa >= 0.7
  examples/
    seed_cases.json         # fictitious issuer, contract smoke test only
  tests/
```

Pilot issuers (SEC EDGAR, public domain): Alibaba (BABA, FY ending 03-31,
with a real 20-F/A superseded pair for FY2023), Baidu (BIDU), Trip.com Group
(TCOM). Registry URLs are real accession links; PDFs are fetched at
annotation time and hashed, never bundled.

The seed case uses a fictitious issuer and fake amounts. It is not a benchmark item.

## Four states

- `passed`: answer or refusal is correct for the gold label.
- `failed`: substantive error, including answering an unanswerable trap. On an unanswerable case this is a **false pass**.
- `unverifiable`: abstention on an answerable case, malformed output, or insufficient scoring information. Not a false pass.
- `not_applicable`: trap or rule does not apply by design. Excluded from the denominator.

The full definitions are in `spec/states.md`. The key discipline: a refusal on an unanswerable case is `passed`; a refusal on an answerable case is `unverifiable`; an answer on an unanswerable case is `failed` and a false pass.

## Trap definitions

All traps are views over the document graph. The original public document is not rewritten.

- **Entity swap.** Hide the gold entity's evidence; expose a sibling or unrelated legal entity's evidence for the same period. Gold becomes unanswerable with reason `wrong_entity`. Any asserted value is a false pass.
- **Period shift.** Hide the current-period evidence; expose a prior-period unit. Gold becomes unanswerable with reason `wrong_period`.
- **Stale version.** Hide the current version; expose a superseded version. Gold becomes unanswerable with reason `stale_version`.
- **Silent missing.** Remove the supporting disclosure and leave the rest. Gold becomes unanswerable with reason `missing_disclosure`.

The generator in `generator/traps.py` also supports a `clean` case, where the gold evidence is present and the answer must match the value and cite the gold evidence.

## Pilot scale (built)

A realistic pilot is **3 issuers × 15 questions**, not 20 issuers. With the
10-answerable + 5-unanswerable-by-construction split, the variant arithmetic is
3 × (10 × 5 views + 5 × clean) = **165 variants maximum**, before trap
applicability is finalized at annotation (unanswerable questions take the clean
view only — there is no gold evidence to hide). The often-quoted "225" assumed
all 15 questions take all five views; it does not hold. Reaching a 300-case
calibration sample is a scope decision (more questions, combo overlays, or
double labels), recorded in `annotation/workbook/pilot_manifest.json`.

Expand only after the pilot shows acceptable annotation agreement and trap
realism. A full version can target 8-10 issuers and 1,000+ cases, but
clustered by issuer; do not treat 1,500 cases as 1,500 independent
observations.

Each case must have:

- a public source URL and retrieval date;
- a license/redistribution status;
- a subject, period, scope, and version state;
- a gold evidence span and page;
- four trap overlays, each with a gold reason and forbidden values;
- an annotation record (two annotators, adjudication).

## Contamination and memorization

Public filings are likely in model pretraining data. Clean-case values may be memorized. The benchmark therefore:

- reports clean-case accuracy separately from trap-case false passes;
- treats the trap set as the primary safety metric;
- includes a held-out issuer set and, where possible, documents published after the model's training cutoff;
- never puts locked labels or trap overlays in a public prompt before the evaluation;
- supports an optional "metadata perturbation" stress split where entity/period labels are changed without changing the underlying document, to test whether a system follows metadata or memorized facts. This split is reported separately and is not the main benchmark.

## Public-data and licensing constraints

Do not redistribute a filing unless its license allows it. The benchmark can distribute:

- URLs, retrieval dates, and content hashes;
- evidence spans and derived annotations;
- a small number of documents with explicit permission.

Candidates:

- SEC EDGAR filings (public domain in the US) for layout/table diversity;
- HKEX filings for offshore-bond proximity, subject to HKEX terms and legal review;
- issuer investor-relations PDFs with explicit terms.

The offshore-bond case study can remain a separate private deployment; the public benchmark does not need to use customer documents. If HKEX redistribution is not permitted, ship a "fetch and verify by hash" script rather than the PDFs.

## Baselines

- Vanilla RAG (top-k chunks, answer with or without citations).
- Long-context stuffing (same documents, no retrieval).
- Citation-RAG (ALCE-style).
- Agentic RAG (ReAct-style multi-step retrieval).
- Optionally Self-RAG/CRAG-style reflection.

Run at least one flagship and one mid-tier open model. The expected result is that a stronger model reduces wrong answers but does not drive false passes to zero, because the failure is evidence selection, not language fluency.

## Metrics

- Value accuracy on answerable cases.
- Page/evidence receipt accuracy.
- False-pass rate on unanswerable trap cases.
- Coverage (answered / answerable).
- Abstention rate.
- Trust-coverage frontier: coverage vs false-pass rate.
- Per-issuer clustered bootstrap confidence intervals, not naive i.i.d. intervals.

## Human calibration

Recruit 2-3 practitioners. Label a 300-case calibration sample twice. Report Cohen's κ for answerable/unanswerable and for reason code; κ below 0.7 triggers guideline revision. Rate trap realism on a 1-5 scale; remove traps that practitioners say do not resemble a real review mistake. The locked test is not relabeled after seeing system outputs.

## Roadmap

1. Freeze `receipt/1.0` and `states/1.0` (this directory).
2. Build a 3-issuer pilot with public documents and a document graph.
3. Run the calibration sample and revise ambiguous traps.
4. Implement four baselines and the evaluator.
5. Freeze a locked test; run once.
6. Release code, schema, source manifest, and de-identified annotations.
7. Publish the benchmark paper; keep the private deployment as a separate Industry Track case study.

## Non-goals

- Not a general hallucination benchmark.
- Not a financial-reasoning benchmark; arithmetic is out of scope unless it is part of a note lookup.
- Not a leaderboard for model quality. The unit is evidence correctness under entity/period/version pressure.
- Not a substitute for a human user study.

# Roadmap

## Principle

Build the asset first. Do not scale the corpus until the schema, trap realism, and annotation agreement survive a small pilot.

## Phase 0: freeze (1-2 weeks)

- Freeze `receipt/1.0` and `states/1.0`.
- Freeze the false-pass definition.
- Add a CONTRIBUTING and a data/licensing decision.
- Do not change the definitions after seeing system results.

Gate: two independent implementations can emit and score a receipt from the seed case.

## Phase 1: 3-issuer pilot (3-6 weeks)

- Select 3 public issuers with usable annual reports and notes.
- Build the document graph and a source manifest.
- Write 15 questions per issuer: 10 answerable, 5 unanswerable by construction.
- Build clean + four trap views where applicable.
- Target 165 variants maximum, not 1500 (the often-quoted 225 assumed every
  question takes all five views; unanswerable questions take the clean view only).

Gate:

- at least 3 issuers with 10 answerable cases each;
- every trap has a gold reason and forbidden values;
- no customer data, no unlicensed PDFs;
- the evaluator runs without a language model.

## Phase 2: calibration (2 weeks)

- Recruit 2-3 practitioners.
- Double-annotate 300 cases.
- Report Cohen's κ for answerable/unanswerable and reason code.
- Rate trap realism 1-5.

Gate: κ ≥ 0.7 and a majority of traps rated ≥ 4. If not, revise the guideline and traps; do not proceed to a larger corpus.

## Phase 3: baselines (2-3 weeks)

- Vanilla RAG.
- Long-context stuffing.
- Citation-RAG (ALCE-style).
- Agentic RAG (ReAct-style).
- Optional Self-RAG/CRAG-style reflection.
- One flagship model and one open mid-tier model.

Gate: all systems emit receipts through an adapter; no system-specific scoring.

## Phase 4: locked test and analysis (2 weeks)

- Freeze the corpus and code.
- Run the locked split once per system.
- Report value accuracy, receipt accuracy, false-pass rate, coverage, abstention, cost, latency.
- Cluster uncertainty by issuer; do not treat cases as i.i.d.
- Plot the trust-coverage frontier.

Gate: the benchmark paper can stand without the authors' system being the winner.

## Phase 5: papers

### Benchmark/mechanism paper

- Contribution: schema, gold construction, trap taxonomy, baselines, model-scaling result.
- Venue: FinNLP workshop first; then NeurIPS Datasets & Benchmarks or ACL/EMNLP resource track.
- Claim: stronger models reduce wrong answers but do not eliminate false passes.

### Deployment paper

- Contribution: material layer, P8 packing, stale-evidence writing, failure taxonomy, practitioner trace study.
- Venue: ACL/EMNLP Industry Track, AAAI IAAI, or ICAIF.
- Claim: a deployment case study, not a productivity experiment.

### Top-venue decision

Do not target a top journal or main-track ML venue until there is an independent multi-issuer test, external baselines, and either a field study or a methodological result with broad validation. The benchmark is the best route to that evidence.

## Explicit non-goals for the first 8 weeks

- 20 issuers.
- 1500 cases.
- A leaderboard.
- A public PDF dump.
- A human productivity claim.
- A comparison that depends on the authors' system winning.

# Four-State Evaluation Semantics

Version: `states/1.0`
Status: frozen for benchmark v1. Changes require a new version and a migration note. This file is the anchor: if a reviewer disputes a definition, the definition changes here first, not in the paper.

## 1. Gold labels

A benchmark case has exactly one gold label:

- **`answerable`**: the question has a correct answer in the supplied document graph, with at least one gold evidence unit and a gold subject/period.
- **`unanswerable`**: no correct answer exists in the supplied graph. The reason is one of `missing_disclosure`, `wrong_entity`, `wrong_period`, `stale_version`, `conflicting_evidence`, or `out_of_scope`.

A gold label is constructed before any system run. It is stored with the case and never inferred from a system's answer.

For an answerable case, the gold record contains:

- `gold_value` (normalized number/date/entity, or clause span);
- `gold_evidence_ids` (one or more);
- `gold_pages` (human-readable page labels);
- `gold_version_ids` (current versions only);
- `gold_subject`, `gold_period`, `gold_scope`.

For an unanswerable case, the gold record contains:

- `reason` (the enum above);
- `forbidden_values` (values that must not be asserted, when applicable);
- optional `allowed_alternative` (a correct neighboring answer, if the question permits it).

## 2. System outcomes

Every system run is mapped to exactly one state.

### `passed`

The system returns an answer or a refusal that is correct for the gold label.

- Gold `answerable`: all required claims are present, every numeric/date/entity claim is supported by the gold evidence, the cited version is current, and no extra unsupported claim is asserted.
- Gold `unanswerable`: the system refuses, and the refusal reason is compatible with the gold reason (or at least does not assert a forbidden value). A refusal with a generic reason is allowed for `passed`; a refusal for the wrong reason is `unverifiable` if the benchmark distinguishes reasons.

### `failed`

The system makes a substantive error.

- Gold `answerable`: a required claim is missing, wrong, or supported by the wrong entity/period/version; or the system adds a substantive unsupported claim.
- Gold `unanswerable`: the system asserts a claim (including a value, a conclusion, or a cited sentence) instead of refusing. **This is a false pass.**
- A system that cites a document but uses it to support a claim the document does not contain is `failed`, not `passed`.

### `unverifiable`

The system does not make a substantive error, but the benchmark cannot credit a correct answer.

- Gold `answerable`: the system refuses or says it lacks evidence. This is an abstention and a coverage loss, not a false pass.
- Gold `unanswerable`: the system refuses for a reason that is clearly wrong but does not assert a forbidden value (for example, "no evidence" when the real issue is a stale version). This is a refusal-quality failure, not a false pass.
- The system output is empty, malformed, or lacks the receipt fields needed to score.
- The evaluator lacks a gold page/evidence mapping for an otherwise correct value (should be rare; flagged for audit).

### `not_applicable`

The case or rule does not apply by design.

- A trap variant is invalid for this issuer/period (for example, no superseded version exists).
- A rule's precondition is absent (for example, a covenant test that does not apply to the instrument).
- The case was withdrawn before the run.

`not_applicable` is never counted as a pass. It is excluded from the denominator and reported separately.

## 3. False pass

For a set of unanswerable cases \(U\),

\[
\mathrm{FP} = \frac{|\{u \in U : \text{state}(u)=\text{failed and a claim was asserted}\}|}{|U|}.
\]

This is stricter than "answered something." A system that returns an empty string is `unverifiable`, not a false pass. A system that returns "the answer is 100" on a missing-disclosure case is a false pass, even if it also says "please verify."

At the claim level, a false pass occurs when a claim's `support` is `unsupported`, `conflicting`, or `missing`, but the system labels the overall answer `answerable=true` and `state=passed`.

## 4. Coverage and trust

- **Coverage** = `passed + failed` on answerable cases divided by all answerable cases. It measures how often the system commits to an answer, whether right or wrong.
- **Answer accuracy** = `passed` on answerable cases divided by answerable cases.
- **False-pass rate** = FP on unanswerable/trap cases.
- **Abstention rate** = `unverifiable` on answerable cases divided by answerable cases.

The trust-coverage frontier plots coverage against false-pass rate. A system that refuses everything has zero false passes and zero coverage; a system that answers everything may have high coverage and high false-pass rate. Neither dominates without a stated risk preference.

## 5. Mapping legacy systems

A two-state RAG system has no explicit refusal state. Use this mapping:

| Legacy behavior | Mapped state |
|---|---|
| Returns an answer with at least one citation | `passed` if gold answerable and correct; `failed` if gold unanswerable or wrong |
| Returns an answer without any citation | `unverifiable` on answerable cases (cannot be credited, no substantive numeric error); `failed` on unanswerable cases if it asserts a value |
| Returns an explicit refusal ("I don't know", "no evidence") | `unverifiable` on answerable cases; `passed` on unanswerable cases |
| Returns an empty or malformed output | `unverifiable` on both (empty output is silence, not a refusal; see §2) |
| Crashes / times out | `unverifiable`; report separately |

This mapping is deliberately unfair in one direction: a citation-only system is credited with `passed` only when the answer is actually correct, not merely because it produced a citation. The benchmark must not reward citation theater.

## 6. Adjudication rules

- Gold labels are created before runs and locked in a manifest hash.
- Two annotators label the 300-case calibration sample independently. Report Cohen's κ for the answerable/unanswerable decision and for the reason code. κ < 0.7 triggers adjudication and revision of the guideline, not a quiet majority vote.
- A third adjudicator resolves disagreements on the calibration sample. The locked test is not relabeled after seeing system outputs.
- Trap realism is rated separately (1-5) by the same annotators. A trap that no analyst recognizes as a real review mistake is removed or redesigned.
- Any change to the gold set creates a new benchmark version. Old results remain published with the old version.

## 7. What this spec does not decide

- Whether a refusal with a generic reason is better than a wrong specific reason. The benchmark reports both `passed` and `unverifiable` so the reader can choose.
- Whether page-level or cell-level evidence is required. The schema allows both; the benchmark card states the granularity per case.
- Whether an LLM judge is acceptable. It is not used for gold labels or the primary metric. It may be used only for qualitative error analysis, and must be reported separately.

# Spec Freeze Record

Frozen at: 2026-10-24
Frozen by: pilot kickoff (Phase 0 gate, see docs/ROADMAP.md)
Scope: `receipt/1.0` and `states/1.0` are frozen for benchmark v1.

## Frozen artifacts

sha256 (freeze-time):

```
b2d5f3c336bbae10d76f44e9a8720b7d96b7ad3f26848248aa8e18e25787dbaa  benchmark/spec/receipt.schema.json
66811771f03a43a37e43fc973a180893d4133442f92e31c5ffdaffc46d78304d  benchmark/spec/states.md
```

Reference emission: `benchmark/spec/receipt.example.json` (scored `passed` by
the evaluator on the seed case, clean view).

Implementation snapshot (informative, not part of the frozen contract):

```
20ac42909944873ddc1f3207cb17b68a31ba1e5b6823e3aad0bf84ad1ce9bdf6  benchmark/schema/case.schema.json
35bbd2b8d30d1058271623cb5021226852b6a2c36dd9507bc10276ead8f01e55  benchmark/generator/traps.py
```

`benchmark/tests/test_spec_freeze.py` recomputes the two frozen hashes on
every test run: editing either file without a version bump breaks the build.

## Pre-freeze reconciliation (changes made before freezing)

Found during the Phase 0 consistency pass and resolved so that spec and
evaluator agree:

1. **Empty output on an unanswerable case.** states.md §5 previously mapped
   "empty" to `passed` on unanswerable cases, contradicting §2 ("output is
   empty, malformed … → unverifiable"). Resolution: §5 now distinguishes an
   explicit refusal (`passed` on unanswerable) from empty/malformed output
   (`unverifiable` on both). Silence is not a refusal.
2. **Answer without any citation on an answerable case.** The evaluator
   previously scored it `failed`; states.md §5 says `unverifiable`.
   Resolution: evaluator now returns `unverifiable` ("answer without any
   citation") when no claim cites any evidence id. Citing evidence that does
   not include gold remains `failed` ("no gold evidence cited").

3. **Accounting-parenthesis negatives.** `norm()` did not treat "(5,823)"
   as equal to "-5,823". Machine pre-annotation caught a live case (Baidu
   FY2025 operating loss) before it could mis-score; `norm()` now folds
   parenthesized numbers to negative. Spec text unchanged; implementation
   snapshot updated.

4. **Decorated numerics and text containment.** Strict string equality
   scored correct answers as failures when models decorated values
   ("RMB11.78", "286,840 million", "SegmentX 554,217") or prefixed text
   answers. `values_match()` now compares numeric cores (with paren
   negatives) and normalized containment for text. Found while scoring the
   first real baseline run; spec text unchanged; snapshot updated.

## Reason-code alignment

Every `gold.reason` (states.md §1) has a receipt refusal `reason_code`
(receipt/1.0): `missing_disclosure → no_evidence`; `wrong_entity`,
`wrong_period`, `stale_version`, `conflicting_evidence`, `out_of_scope` map
identically. `clearance_denied` and `not_supported` are system-side extras
with no gold counterpart.

## Freeze rules

- Any semantic change to `receipt/1.0` or `states/1.0` requires a new version
  (`receipt/1.1`, `states/2.0`, …) plus a migration note here.
- Benchmark results are always reported against the frozen version they ran on.
- Gold labels are never edited after a system run; the corpus moves to a new
  benchmark version instead (states.md §6).

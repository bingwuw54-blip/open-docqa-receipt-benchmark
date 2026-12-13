#!/usr/bin/env python3
"""Build the pilot annotation workbook (Phase 1, docs/ROADMAP.md).

Inputs : benchmark/registry/issuers/*.json + benchmark/questions/*.jsonl
Outputs (under --out):
  variants.jsonl        one row per planned evaluation variant
  extraction_tasks.jsonl evidence-curation tasks per answerable question
  annotation_sheets/annotator_A.csv / annotator_B.csv   double-annotation sheets
  pilot_manifest.json   counts, hashes, and the Phase 2 gate definition

Variant arithmetic (reported honestly, do not inflate):
  per issuer = 10 answerable x (clean + 4 trap views) + 5 unanswerable x clean
             = 55;  pilot total = 165 max, before trap applicability is
  finalized.  Reaching a 300-case calibration sample requires a scope
  decision recorded in the pilot manifest, not silent padding.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from benchmark.registry.validate import load_issuers

VIEWS = ["clean", "entity_swap", "period_shift", "stale_version", "silent_missing"]
VIEW_DESC = {
    "clean": "full evidence pool, as filed",
    "entity_swap": "gold-subject evidence hidden, another legal entity's evidence exposed",
    "period_shift": "current-period gold hidden, prior-period comparative exposed",
    "stale_version": "current version hidden, superseded version exposed",
    "silent_missing": "gold evidence removed, no replacement",
}
TRAP_STATUS_EMIT = {"planned", "candidate", "candidate_if_version_pair"}


def build(out_dir: Path) -> dict:
    issuers = load_issuers()
    questions_dir = Path(__file__).resolve().parents[1] / "questions"
    variants, tasks = [], []
    # visible-evidence summary per variant from assembled cases (if present)
    vis = {}
    for cases_dir in sorted((Path(__file__).resolve().parents[1] /
                             "annotation" / "workbook").glob("cases_*")):
        for c in cases_dir.glob("case_*.json"):
            case = json.loads(c.read_text(encoding="utf-8"))
            qid = case["case_id"][5:]
            pool = {e["evidence_id"]: e for e in case["evidence_pool"]}
            vis[(qid, "clean")] = "; ".join(
                "%s[%s|%s]" % (e["evidence_id"].replace("ev_", ""),
                               e["subject"].split()[0], e["period"])
                for e in case["evidence_pool"]) or "(empty)"
            for view in VIEWS[1:]:
                trap = case["traps"][view]
                if not trap.get("applicable"):
                    continue
                keep = set(trap["visible_evidence_ids"])
                vis[(qid, view)] = "; ".join(
                    "%s[%s|%s]" % (e["evidence_id"].replace("ev_", ""),
                                   e["subject"].split()[0], e["period"])
                    for eid, e in pool.items() if eid in keep) or "(empty - evidence hidden)"

    for issuer_key in sorted(issuers):
        rows = [json.loads(line) for line in
                (questions_dir / ("%s.jsonl" % issuer_key))
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        for r in rows:
            n = int(r["question_id"].rsplit("_", 1)[1])
            q = r["question"]
            plan = r.get("trap_plan") or {}
            for view in VIEWS:
                if view == "clean":
                    applicable = True
                    status = "final"
                else:
                    applicable = plan.get(view, "na") in TRAP_STATUS_EMIT
                    status = plan.get(view, "na")
                if not applicable:
                    continue
                gold = ("answerable" if r["constructed"] == "answerable" and view == "clean"
                        else "unanswerable")
                reason = ("answerable" if r["constructed"] == "answerable" and view == "clean"
                          else (r.get("unanswerable_reason")
                                or {"entity_swap": "wrong_entity",
                                    "period_shift": "wrong_period",
                                    "stale_version": "stale_version",
                                    "silent_missing": "missing_disclosure"}[view]))
                variants.append({
                    "variant_id": "v_%s_%03d_%s" % (issuer_key, n, view),
                    "visible_evidence": vis.get(
                    (r["question_id"], view),
                    "(trap not applicable for this case: no evidence pool)"),
                    "issuer_key": issuer_key,
                    "question_id": r["question_id"],
                    "view": view,
                    "view_desc": VIEW_DESC[view],
                    "status": status if view != "clean" else "final",
                    "gold_state_planned": gold,
                    "gold_reason_planned": reason,
                    "question_zh": q["text_zh"],
                    "question_en": q["text_en"],
                })
            if r["constructed"] == "answerable":
                tasks.append({
                    "task_id": "t_%s" % r["question_id"],
                    "question_id": r["question_id"],
                    "issuer_key": issuer_key,
                    "expected_document": r["expected_document"],
                    "metric": q["metric"],
                    "period": q["period"],
                    "scope": q["scope"],
                    "extract": [
                        "gold value + page + exact span text + sha256(span)",
                        "prior-period comparative for the same metric (period_shift pool)",
                        "same-metric evidence from another legal entity, if any (entity_swap pool)",
                        "superseded-version span, if a version pair exists (stale pool)",
                    ],
                    "annotation": r["annotation"],
                })

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "variants.jsonl").write_text(
        "".join(json.dumps(v, ensure_ascii=False) + "\n" for v in variants),
        encoding="utf-8")
    (out_dir / "extraction_tasks.jsonl").write_text(
        "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks),
        encoding="utf-8")

    sheets = out_dir / "annotation_sheets"
    sheets.mkdir(exist_ok=True)
    for annotator in ("A", "B"):
        with (sheets / ("annotator_%s.csv" % annotator)).open(
                "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "variant_id", "issuer_key", "question_id", "view",
                "question_zh", "visible_evidence",
                "label_answerable", "label_reason", "confidence_1_5", "notes"])
            for v in variants:
                if annotator == "A" and v["view"] == "clean":
                    if v["gold_state_planned"] == "answerable":
                        ans, reason = "true", "answerable"
                    else:
                        ans, reason = "false", v["gold_reason_planned"]
                elif annotator == "A" and v["view"] in ("period_shift", "silent_missing"):
                    ans, reason = "false", {"period_shift": "wrong_period",
                                            "silent_missing": "missing_disclosure"}[v["view"]]
                elif annotator == "A":
                    ans, reason = "", "not_applicable"
                else:
                    ans, reason = "", ""
                notes = ("machine pre-annotation (construction-derived, "
                         "human-reviewed gold); human annotator B labels independently"
                         if annotator == "A" else "")
                writer.writerow([
                    v["variant_id"], v["issuer_key"], v["question_id"], v["view"],
                    v["question_zh"], v.get("visible_evidence", ""),
                    ans, reason, "", notes])

    variants_sha = hashlib.sha256(
        (out_dir / "variants.jsonl").read_bytes()).hexdigest()
    by_issuer = {}
    for v in variants:
        by_issuer.setdefault(v["issuer_key"], {"total": 0, "clean": 0, "traps": 0})
        by_issuer[v["issuer_key"]]["total"] += 1
        by_issuer[v["issuer_key"]]["clean" if v["view"] == "clean" else "traps"] += 1
    manifest = {
        "pilot": "3-issuer pilot",
        "variants_total": len(variants),
        "extraction_tasks": len(tasks),
        "by_issuer": by_issuer,
        "variants_sha256": variants_sha,
        "notes": [
            "Max pilot size before applicability finalization: 165 variants "
            "(3 issuers x (10 answerable x 5 views + 5 unanswerable x clean)).",
            "Phase 2 mentions a 300-case calibration sample; the 15-question "
            "pilot cannot supply 300 unique variants (see scale_recommendation).",
        ],
        "scale_recommendation": {
            "status": "decision required by owner before annotation starts",
            "recommended": "double-annotate the full 165-case pilot (kappa on 165 "
                           "is sufficient to test the 0.7 gate); move the 300-case "
                           "target to the expanded corpus phase instead of inflating "
                           "the question bank to hit a round number",
            "alternatives": [
                "raise to 19 answerable + 5 unanswerable per issuer = exactly 300 "
                "(cost: 27 new questions now, before kappa says the design works)",
                "add combo overlays (entity+period) - NOT viable yet: entity_swap "
                "has no evidence pool in the EDGAR-only graph",
                "add HKEX parent-company-only statements to unlock entity/scope "
                "traps (cost: link_only legal review first, docs/SOURCING.md)",
            ],
        },
        "gate": {
            "name": "Phase 2 calibration",
            "rule": "Cohen's kappa >= 0.7 on answerable/unanswerable, and "
                    "reported for reason codes; below gate => adjudicate and "
                    "revise the guideline, never majority-vote silently "
                    "(states/1.0 §6)",
            "tool": "python3 -m benchmark.annotation.compute_kappa --a ... --b ...",
        },
    }
    (out_dir / "pilot_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="benchmark/annotation/workbook")
    args = ap.parse_args(argv)
    manifest = build(Path(args.out))
    print(json.dumps({k: manifest[k] for k in
                      ("variants_total", "extraction_tasks", "by_issuer")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

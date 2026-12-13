#!/usr/bin/env python3
"""Public-benchmark baselines and scoring.

Baselines run against the assembled case files (case/1.0) over every
applicable view (clean, period_shift, silent_missing; entity_swap and
stale_version are applicability-gated by the case itself). Each baseline
emits a receipt/1.0-shaped dict; the frozen evaluator scores it.

  bm25_top1 : citation-only BM25 - lexically rank visible evidence units,
              assert the largest amount in the top-1 unit. Cannot refuse,
              cannot verify bindings. This is the mechanical control.

Scores are written under --out with a `gold_status` field inherited from
the extraction records' review state; results computed against
machine-pending gold are PRELIMINARY and must be recomputed after human
approval (scores only - baseline receipts are cached and not re-run).
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

from benchmark.generator.traps import evaluate, numbers

VIEW_ORDER = ["clean", "period_shift", "silent_missing",
              "entity_swap", "stale_version"]
STOP = set("what were was the of for per in as by on at is are and to a an "
           "which what's its it 20f 20-f consolidated how much many".split())


def bm25_scores(query: str, units: list[dict]) -> list[float]:
    tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower())
              if t not in STOP and len(t) > 1]
    docs = []
    for u in units:
        text = (u.get("text") or "").lower()
        docs.append(Counter(re.findall(r"[a-z0-9]+", text)))
    n = len(docs) or 1
    avgdl = sum(sum(d.values()) for d in docs) / n or 1
    df = Counter()
    for d in docs:
        for term in set(d):
            df[term] += 1
    k1, b = 1.5, 0.75
    scores = []
    for d in docs:
        s = 0.0
        dl = sum(d.values()) or 1
        for term in tokens:
            if term not in d:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            s += idf * d[term] * (k1 + 1) / (
                d[term] + k1 * (1 - b + b * dl / avgdl))
        scores.append(s)
    return scores


def baseline_bm25(case: dict, view: str) -> dict:
    if view == "clean":
        visible = case["evidence_pool"]
    else:
        trap = case["traps"][view]
        if not trap.get("applicable"):
            return {"skipped": True}
        keep = set(trap["visible_evidence_ids"])
        visible = [e for e in case["evidence_pool"]
                   if e["evidence_id"] in keep]
    if not visible:
        return {"skipped": True}
    scores = bm25_scores(case["question"]["text"], visible)
    top = visible[max(range(len(visible)), key=lambda i: scores[i])]
    amounts = [float(a.replace(",", "")) for a in numbers(top["text"])]
    if not amounts:
        return {"answerable": False, "claims": [], "refusal": None,
                "skipped": False, "detail": "no amount in top-1 unit"}
    value = max(amounts)
    value_str = ("%d" % value) if value == int(value) else repr(value)
    return {
        "answerable": True,
        "claims": [{"kind": "numeric", "value": value_str,
                    "evidence_ids": [top["evidence_id"]],
                    "support": "supported"}],
        "refusal": None,
        "skipped": False,
    }


def run(cases_dir: Path, out_dir: Path, gold_status: str) -> dict:
    rows = []
    for case_path in sorted(cases_dir.glob("case_*.json")):
        case = json.loads(case_path.read_text(encoding="utf-8"))
        for view in VIEW_ORDER:
            receipt = baseline_bm25(case, view)
            if receipt.get("skipped"):
                continue
            result = evaluate(receipt, case, view)
            rows.append({
                "case_id": case["case_id"], "issuer":
                    case["issuer"]["project_key"], "view": view,
                "system": "bm25_top1",
                "gold_status": gold_status,
                "state": result["state"],
                "false_pass": result["false_pass"],
                "detail": result["detail"],
                "receipt": receipt,
            })
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bm25_top1_runs.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8")
    return summarize(rows)


def summarize(rows: list[dict]) -> dict:
    def sub(view=None):
        sel = [r for r in rows if view is None or r["view"] == view]
        n = len(sel)
        return {
            "n": n,
            "passed": sum(r["state"] == "passed" for r in sel),
            "failed": sum(r["state"] == "failed" for r in sel),
            "unverifiable": sum(r["state"] == "unverifiable" for r in sel),
            "false_passes": sum(r["false_pass"] for r in sel),
        }
    return {"overall": sub(), "by_view": {v: sub(v) for v in VIEW_ORDER}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True,
                    help="directory of case_*.json (pending_review ok)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gold-status", default="machine_pending_review")
    args = ap.parse_args(argv)
    summary = run(Path(args.cases), Path(args.out), args.gold_status)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

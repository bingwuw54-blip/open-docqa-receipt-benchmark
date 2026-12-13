#!/usr/bin/env python3
"""Cohen's kappa for the Phase 2 double-annotation gate (states/1.0 §6).

Input: two annotator CSVs with columns variant_id, label_answerable,
label_reason. Rows missing from either file are reported and excluded
pairwise. Reports kappa for the answerable/unanswerable decision and for
the reason code (multiclass), with percent agreement. Gate: kappa >= 0.7
on the binary decision; below the gate the protocol requires adjudication
and guideline revision, not a quiet majority vote.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

GATE = 0.7
ANSWERABLE_VALUES = {"true", "false", "yes", "no", "1", "0"}


def _norm(value: str) -> str:
    v = (value or "").strip().lower()
    if v in {"true", "yes", "1"}:
        return "answerable"
    if v in {"false", "no", "0"}:
        return "unanswerable"
    return v  # empty or garbage stays visible as ""


def load(path: Path) -> dict:
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            vid = (row.get("variant_id") or "").strip()
            if not vid:
                continue
            labels[vid] = {
                "answerable": _norm(row.get("label_answerable", "")),
                "reason": (row.get("label_reason") or "").strip().lower(),
            }
    return labels


def cohen_kappa(pairs_a: list[str], pairs_b: list[str]) -> tuple[float, float]:
    """Return (kappa, percent_agreement)."""
    if not pairs_a:
        return float("nan"), float("nan")
    n = len(pairs_a)
    cats = sorted(set(pairs_a) | set(pairs_b))
    po = sum(1 for a, b in zip(pairs_a, pairs_b) if a == b) / n
    pa = {c: pairs_a.count(c) / n for c in cats}
    pb = {c: pairs_b.count(c) / n for c in cats}
    pe = sum(pa[c] * pb[c] for c in cats)
    if pe >= 1.0:
        return (1.0 if po == 1.0 else 0.0), po
    return (po - pe) / (1 - pe), po


def report(path_a: Path, path_b: Path) -> dict:
    a, b = load(path_a), load(path_b)
    common = sorted(set(a) & set(b))
    bad = [vid for vid in common
           if a[vid]["answerable"] not in {"answerable", "unanswerable"}
           or b[vid]["answerable"] not in {"answerable", "unanswerable"}]
    scored = [vid for vid in common if vid not in bad]

    bin_a = [a[v]["answerable"] for v in scored]
    bin_b = [b[v]["answerable"] for v in scored]
    k_bin, po_bin = cohen_kappa(bin_a, bin_b)

    # Reason-code agreement on cases both call unanswerable.
    both_unans = [v for v in scored
                  if a[v]["answerable"] == "unanswerable"
                  and b[v]["answerable"] == "unanswerable"]
    rs_a = [a[v]["reason"] for v in both_unans]
    rs_b = [b[v]["reason"] for v in both_unans]
    k_reason, po_reason = cohen_kappa(rs_a, rs_b) if both_unans else (float("nan"), float("nan"))

    verdict = "PASS" if (not math.isnan(k_bin) and k_bin >= GATE) else "FAIL"
    return {
        "pairs_scored": len(scored),
        "unannotated_or_malformed": len(bad) + len(set(a) ^ set(b)),
        "kappa_answerable": round(k_bin, 4) if not math.isnan(k_bin) else None,
        "agreement_answerable": round(po_bin, 4),
        "kappa_reason_code": round(k_reason, 4) if not math.isnan(k_reason) else None,
        "agreement_reason_code": round(po_reason, 4) if not math.isnan(po_reason) else None,
        "gate": "kappa_answerable >= %.2f" % GATE,
        "verdict": verdict,
        "protocol_on_fail": "adjudicate disagreements and revise the guideline; "
                            "do not proceed to a larger corpus (states/1.0 §6)",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="annotator A CSV")
    ap.add_argument("--b", required=True, help="annotator B CSV")
    args = ap.parse_args(argv)
    print(json.dumps(report(Path(args.a), Path(args.b)),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

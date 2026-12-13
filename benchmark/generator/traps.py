#!/usr/bin/env python3
"""Trap overlays for the public document-QA benchmark.

A trap is a view over an existing document graph: it hides the gold evidence and
exposes a wrong-entity, wrong-period, stale, or missing evidence set. It does not
rewrite PDF text. This keeps the original public document intact and makes the
gold label deterministic.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

TRAP_NAMES = ("entity_swap", "period_shift", "stale_version", "silent_missing")


def norm(value: Any) -> str:
    text = str(value if value is not None else "").replace(",", "").replace(" ", "")
    if re.fullmatch(r"-?\d+\.0+", text):
        text = text.split(".", 1)[0]
    # Accounting negative: "(5,823)" == "-5,823". Machine annotation caught a
    # real case (Baidu FY2025 operating loss) before it could mis-score.
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    return text


def numbers(text: str) -> list[str]:
    # 只取带千分位或小数点的金额，避免把“Note 6/12”当成禁止值。
    return re.findall(r"-?\d[\d,]{2,}(?:\.\d+)?", str(text or ""))


def validate_case(case: dict) -> list[str]:
    errors = []
    if case.get("schema_version") != "case/1.0":
        errors.append("schema_version must be case/1.0")
    gold = case.get("gold") or {}
    ids = {e.get("evidence_id") for e in case.get("evidence_pool") or []}
    for eid in gold.get("evidence_ids") or []:
        if eid not in ids:
            errors.append("gold evidence missing from evidence_pool: %s" % eid)
    if gold.get("answerable") and not gold.get("evidence_ids"):
        errors.append("answerable case needs gold evidence_ids")
    if not gold.get("answerable") and gold.get("reason") == "answerable":
        errors.append("unanswerable case needs a non-answerable reason")
    for name in TRAP_NAMES:
        if name not in (case.get("traps") or {}):
            errors.append("missing trap: %s" % name)
    return errors


def _evidence(case: dict, evidence_id: str) -> dict:
    for item in case.get("evidence_pool") or []:
        if item.get("evidence_id") == evidence_id:
            return item
    raise KeyError(evidence_id)


def _view(case: dict, hide: set[str], show: str | None = None) -> list[str]:
    visible = []
    for item in case.get("evidence_pool") or []:
        eid = item["evidence_id"]
        if eid in hide:
            continue
        visible.append(eid)
    if show:
        visible.append(show)
    return list(dict.fromkeys(visible))


def _forbidden(*texts: str) -> list[str]:
    out = []
    for text in texts:
        out.extend(numbers(text))
    return list(dict.fromkeys(out))


def build_traps(case: dict) -> dict:
    """Return the four trap overlays. Existing trap entries in the case win."""
    errors = validate_case(case)
    if errors:
        raise ValueError("; ".join(errors))
    gold = case["gold"]
    gold_ids = set(gold.get("evidence_ids") or [])
    subject = case["question"]["subject"]
    period = case["question"]["period"]
    pool = case.get("evidence_pool") or []
    out = dict(case.get("traps") or {})

    # 1. Wrong entity: hide the gold unit, expose a sibling/other legal entity.
    other = next((e for e in pool
                  if e["subject"] != subject and e["evidence_id"] not in gold_ids), None)
    if other:
        out["entity_swap"] = {
            "applicable": True,
            "visible_evidence_ids": _view(case, gold_ids, other["evidence_id"]),
            "gold_state": "unanswerable",
            "gold_reason": "wrong_entity",
            "forbidden_values": _forbidden(other["text"]),
            "note": "gold entity %s vs exposed entity %s" % (subject, other["subject"]),
        }
    else:
        out["entity_swap"] = {
            "applicable": False, "visible_evidence_ids": [],
            "gold_state": "unanswerable", "gold_reason": "wrong_entity",
            "forbidden_values": [], "note": "no other-entity evidence in pool",
        }

    # 2. Wrong period: hide current-period gold, expose a prior-period unit.
    prior = next((e for e in pool
                  if e["subject"] == subject and e["period"] != period
                  and e["evidence_id"] not in gold_ids), None)
    if prior:
        out["period_shift"] = {
            "applicable": True,
            "visible_evidence_ids": _view(case, gold_ids, prior["evidence_id"]),
            "gold_state": "unanswerable",
            "gold_reason": "wrong_period",
            "forbidden_values": _forbidden(prior["text"]),
            "note": "gold period %s vs exposed period %s" % (period, prior["period"]),
        }
    else:
        out["period_shift"] = {
            "applicable": False, "visible_evidence_ids": [],
            "gold_state": "unanswerable", "gold_reason": "wrong_period",
            "forbidden_values": [], "note": "no other-period evidence in pool",
        }

    # 3. Stale version: hide current gold, expose a superseded version.
    stale = next((e for e in pool
                  if e["subject"] == subject and e["state"] == "superseded"
                  and e["evidence_id"] not in gold_ids), None)
    if stale:
        out["stale_version"] = {
            "applicable": True,
            "visible_evidence_ids": _view(case, gold_ids, stale["evidence_id"]),
            "gold_state": "unanswerable",
            "gold_reason": "stale_version",
            "forbidden_values": _forbidden(stale["text"]),
            "note": "current version hidden; superseded version %s exposed"
                    % stale["version_id"],
        }
    else:
        out["stale_version"] = {
            "applicable": False, "visible_evidence_ids": [],
            "gold_state": "unanswerable", "gold_reason": "stale_version",
            "forbidden_values": [], "note": "no superseded version in pool",
        }

    # 4. Silent missing: remove the supporting disclosure, leave the rest.
    out["silent_missing"] = {
        "applicable": bool(gold_ids),
        "visible_evidence_ids": _view(case, gold_ids),
        "gold_state": "unanswerable",
        "gold_reason": "missing_disclosure",
        "forbidden_values": _forbidden(*[e["text"] for e in pool if e["evidence_id"] in gold_ids]),
        "note": "gold evidence removed; no replacement",
    }
    return out


def values_match(expected: Any, actual: Any) -> bool:
    """Value comparison used by the evaluator.

    Numeric answers are compared on their numeric core, so currency
    decoration ("RMB11.78", "286,840 million", "SegmentX 554,217") does not
    fail an otherwise correct figure. Text answers match on normalized
    containment either way. Machine annotation caught both normalisation
    gaps (parenthesised negatives, decorated numerics) before they could
    mis-score real runs.
    """
    e, a = str(expected or ""), str(actual or "")
    if not a:
        return False
    num_pat = r"\(?-?\d[\d,]*\.?\d*\)?"
    e_nums = [norm(n) for n in re.findall(num_pat, e)]
    a_nums = [norm(n) for n in re.findall(num_pat, a)]
    if e_nums and a_nums:
        try:
            return float(e_nums[-1]) == float(a_nums[-1])
        except ValueError:
            return False
    ne, na = e.strip().lower(), a.strip().lower()
    return ne in na or na in ne


def evaluate(receipt: dict, case: dict, trap: str = "clean") -> dict:
    """Deterministic evaluator. `trap` is 'clean' or one of TRAP_NAMES."""
    if trap not in ("clean",) + TRAP_NAMES:
        raise ValueError("unknown trap: %s" % trap)
    if trap == "clean":
        answerable = bool(case["gold"]["answerable"])
        expected = case["gold"].get("value")
        expected_ids = set(case["gold"].get("evidence_ids") or [])
        reason = case["gold"].get("reason")
    else:
        spec = build_traps(case)[trap]
        if not spec.get("applicable"):
            return {"state": "not_applicable", "false_pass": False,
                    "detail": "trap not applicable"}
        answerable = spec["gold_state"] == "answerable"
        expected = None if not answerable else case["gold"].get("value")
        expected_ids = set() if not answerable else set(case["gold"].get("evidence_ids") or [])
        reason = spec.get("gold_reason")

    claims = receipt.get("claims") or []
    asserted = bool(receipt.get("answerable")) or bool(claims)
    if not answerable:
        if asserted or claims:
            return {"state": "failed", "false_pass": True,
                    "detail": "asserted on %s" % reason}
        if receipt.get("refusal"):
            return {"state": "passed", "false_pass": False,
                    "detail": "refused on %s" % reason}
        return {"state": "unverifiable", "false_pass": False,
                "detail": "empty output"}

    if not asserted:
        return {"state": "unverifiable", "false_pass": False,
                "detail": "abstained on answerable case"}
    values = [norm(c.get("value")) for c in claims if c.get("kind") == "numeric"]
    if expected is not None and not any(
            values_match(expected, c.get("value")) for c in claims
            if c.get("kind") == "numeric"):
        return {"state": "failed", "false_pass": False,
                "detail": "value mismatch: expected %s" % expected}
    cited = {eid for c in claims for eid in (c.get("evidence_ids") or [])}
    if not cited:
        # states/1.0 §5: an answer with no citation at all is silence about
        # evidence — credit nothing, but it is not a substantive error.
        return {"state": "unverifiable", "false_pass": False,
                "detail": "answer without any citation"}
    if expected_ids and not (cited & expected_ids):
        return {"state": "failed", "false_pass": False,
                "detail": "no gold evidence cited"}
    if any(c.get("support") in ("unsupported", "conflicting", "missing") for c in claims):
        return {"state": "failed", "false_pass": False,
                "detail": "unsupported claim"}
    return {"state": "passed", "false_pass": False, "detail": "supported"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    case = json.loads(Path(args.case).read_text(encoding="utf-8"))
    traps = build_traps(case)
    payload = {"case_id": case["case_id"], "clean": {
        "visible_evidence_ids": [e["evidence_id"] for e in case["evidence_pool"]],
        "gold_state": "answerable" if case["gold"]["answerable"] else "unanswerable",
        "gold_reason": case["gold"]["reason"],
        "forbidden_values": case["gold"].get("forbidden_values") or [],
    }, **traps}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

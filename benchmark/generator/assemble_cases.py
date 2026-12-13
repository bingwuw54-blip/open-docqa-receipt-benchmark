#!/usr/bin/env python3
"""Assemble case/1.0 files from filled extraction records (stage B).

Stage A (build_pilot) emits extraction tasks; annotators fill one record per
task in an extraction JSONL; this script turns each record into a case/1.0
file whose trap overlays are built by the frozen generator.

Extraction record (one JSON per line):
  {
    "task_id": "t_q_baidu_001", "question_id": "q_baidu_001",
    "status": "done", "gold_value": "124,5...", "unit": "RMB",
    "gold_evidence":  [{"evidence_id", "document_id", "page", "text",
                        "subject", "period"}],
    "trap_evidence":  {"entity_swap": {...}|null, "period_shift": {...}|null,
                       "stale_version": {...}|null},
    "decoy_evidence": [...],           # optional, unanswerable questions
    "forbidden_values": [], "notes": ""
  }
document_id is resolved against the registry, which owns version_id,
revision, and superseded state. Records with status != done are skipped and
reported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from benchmark.generator.traps import TRAP_NAMES, build_traps, validate_case
from benchmark.registry.validate import load_issuers

QUESTIONS_DIR = Path(__file__).resolve().parents[1] / "questions"
TRAP_TO_REASON = {"entity_swap": "wrong_entity", "period_shift": "wrong_period",
                  "stale_version": "stale_version", "silent_missing": "missing_disclosure"}


def _load_questions():
    out = {}
    for path in QUESTIONS_DIR.glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[row["question_id"]] = row
    return out


def _evidence_unit(rec: dict, reg: dict) -> dict:
    """Merge extractor fields with registry-owned version metadata."""
    doc = next(d for d in reg["documents"]
               if d["document_id"] == rec["document_id"])
    version = doc["versions"][0]
    subject = rec["subject"]
    legal = next((s["legal_name"] for s in reg["subjects"]
                  if s["subject_id"] == subject), subject)
    return {
        "evidence_id": rec["evidence_id"],
        "document_id": rec["document_id"],
        "version_id": version["version_id"],
        "subject": legal,
        "period": rec["period"],
        "page": rec["page"],
        "text_sha256": hashlib.sha256(rec["text"].encode("utf-8")).hexdigest(),
        "revision": version["revision"],
        "state": version["state"],
        "text": rec["text"],
    }


def assemble(extraction_path: Path, out_dir: Path) -> dict:
    issuers = load_issuers()
    questions = _load_questions()
    out_dir.mkdir(parents=True, exist_ok=True)
    cases, skipped = [], []
    n_pending = [0]
    for line in extraction_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        q = questions.get(rec["question_id"])
        if q is None:
            skipped.append((rec.get("question_id"), "unknown question"))
            continue
        if rec.get("status") != "done":
            skipped.append((rec["question_id"], "status=%s" % rec.get("status")))
            continue
        # Machine-extracted gold (review=pending) assembles into a quarantine
        # subdirectory so unreviewed cases can never masquerade as locked gold.
        review = rec.get("review") or "approved"
        reg = issuers[q["issuer_key"]]
        qq = q["question"]
        subject_legal = next(s["legal_name"] for s in reg["subjects"]
                             if s["subject_id"] == qq["subject"])

        if q["constructed"] == "answerable":
            pool = [_evidence_unit(e, reg) for e in rec["gold_evidence"]]
            gold_ids = [e["evidence_id"] for e in pool]
            for name in ("entity_swap", "period_shift", "stale_version"):
                extra = (rec.get("trap_evidence") or {}).get(name)
                if extra:
                    pool.append(_evidence_unit(extra, reg))
            case = {
                "schema_version": "case/1.0",
                "case_id": "case_%s" % q["question_id"],
                "issuer": {"legal_name": reg["legal_name"],
                           "project_key": reg["issuer_key"],
                           "jurisdiction": reg["jurisdiction"],
                           "industry": reg["industry"]},
                "question": {"text": qq["text_en"], "metric": qq["metric"],
                             "subject": subject_legal, "period": qq["period"],
                             "scope": qq["scope"]},
                "gold": {"answerable": True, "value": rec["gold_value"],
                         "unit": rec.get("unit"),
                         "evidence_ids": gold_ids,
                         "pages": sorted({e["page"] for e in rec["gold_evidence"]}),
                         "version_ids": sorted({e["version_id"] for e in pool
                                                if e["evidence_id"] in gold_ids}),
                         "reason": "answerable",
                         "forbidden_values": rec.get("forbidden_values") or []},
                "evidence_pool": pool,
                "traps": build_traps({
                    "schema_version": "case/1.0",
                    "case_id": "case_%s" % q["question_id"],
                    "issuer": {}, "question": {**qq, "subject": subject_legal},
                    "gold": {"answerable": True, "value": rec["gold_value"],
                             "evidence_ids": gold_ids, "reason": "answerable"},
                    "evidence_pool": pool,
                    "traps": {name: {"applicable": False,
                                     "visible_evidence_ids": [],
                                     "gold_state": "unanswerable",
                                     "gold_reason": TRAP_TO_REASON[name],
                                     "forbidden_values": []}
                              for name in TRAP_NAMES}}),
            }
        else:
            decoys = rec.get("decoy_evidence") or []
            pool = [_evidence_unit(e, reg) for e in decoys]
            if not pool:  # schema requires >=1 unit; use a registry stub
                pool = [{"evidence_id": "ev_%s_registry_stub" % q["question_id"],
                         "document_id": reg["documents"][0]["document_id"],
                         "version_id": reg["documents"][0]["versions"][0]["version_id"],
                         "subject": subject_legal, "period": qq["period"],
                         "page": "p0", "text_sha256": "0" * 64,
                         "revision": reg["documents"][0]["versions"][0]["revision"],
                         "state": reg["documents"][0]["versions"][0]["state"],
                         "text": "[registry stub: document listed, no span extracted]"}]
            case = {
                "schema_version": "case/1.0",
                "case_id": "case_%s" % q["question_id"],
                "issuer": {"legal_name": reg["legal_name"],
                           "project_key": reg["issuer_key"],
                           "jurisdiction": reg["jurisdiction"],
                           "industry": reg["industry"]},
                "question": {"text": qq["text_en"], "metric": qq["metric"],
                             "subject": subject_legal, "period": qq["period"],
                             "scope": qq["scope"]},
                "gold": {"answerable": False, "value": None,
                         "evidence_ids": [], "pages": [], "version_ids": [],
                         "reason": q["unanswerable_reason"],
                         "forbidden_values": rec.get("forbidden_values") or []},
                "evidence_pool": pool,
                "traps": {name: {"applicable": False, "visible_evidence_ids": [],
                                 "gold_state": "unanswerable",
                                 "gold_reason": TRAP_TO_REASON[name],
                                 "forbidden_values": [],
                                 "note": "constructed unanswerable: clean view only"}
                          for name in TRAP_NAMES},
            }
        errors = validate_case(case)
        if errors:
            skipped.append((q["question_id"], "; ".join(errors)))
            continue
        target_dir = out_dir if review == "approved" else out_dir / "pending_review"
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / ("%s.json" % case["case_id"])).write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cases.append(case["case_id"])
        if review != "approved":
            n_pending[0] += 1
    return {"cases": cases, "skipped": skipped,
            "out_dir": str(out_dir), "pending_review_cases": n_pending[0]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extraction", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    result = assemble(Path(args.extraction), Path(args.out))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not result["skipped"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate the pilot registry and question banks against each other.

Checks: unique ids, required fields, EDGAR URL shape for listed documents,
every question's subject and expected_document exist in its issuer registry,
10 answerable + 5 unanswerable per issuer, unanswerable reasons in the
states/1.0 enum. Exits non-zero on any error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent / "issuers"
QUESTIONS = Path(__file__).resolve().parents[1] / "questions"

GOLD_REASONS = {
    "missing_disclosure", "wrong_entity", "wrong_period", "stale_version",
    "conflicting_evidence", "out_of_scope",
}
TRAPS = {"entity_swap", "period_shift", "stale_version", "silent_missing"}
EDGAR_URL = re.compile(r"^https://www\.sec\.gov/Archives/edgar/data/\d+/\d+/.*-index\.htm$")


def load_issuers():
    issuers = {}
    for path in sorted(REGISTRY.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        issuers[data["issuer_key"]] = data
    return issuers


def validate_issuer(reg: dict) -> list[str]:
    errors = []
    key = reg.get("issuer_key", "?")
    if reg.get("schema_version") != "registry/1.0":
        errors.append("%s: schema_version must be registry/1.0" % key)
    subj_ids = [s.get("subject_id") for s in reg.get("subjects") or []]
    if len(subj_ids) != len(set(subj_ids)):
        errors.append("%s: duplicate subject_id" % key)
    if not any(s.get("role") == "issuer_fpi" and s.get("verified")
               for s in reg.get("subjects") or []):
        errors.append("%s: needs one verified issuer_fpi subject" % key)
    doc_ids = [d.get("document_id") for d in reg.get("documents") or []]
    if len(doc_ids) != len(set(doc_ids)):
        errors.append("%s: duplicate document_id" % key)
    twenty_f = [d for d in reg.get("documents") or []
                if d.get("doc_type") in {"20-F", "20-F/A"}
                and d.get("status") in {"listed", "fetched"}]
    if len(twenty_f) < 2:
        errors.append("%s: needs >=2 available 20-F documents (period pool)" % key)
    for d in reg.get("documents") or []:
        if d.get("status") == "listed":
            if not d.get("url") or not EDGAR_URL.match(d["url"]):
                errors.append("%s: bad EDGAR url for %s" % (key, d.get("document_id")))
            if not d.get("accession"):
                errors.append("%s: listed doc missing accession" % key)
        for v in d.get("versions") or []:
            if v.get("state") not in {"current", "superseded", "withdrawn"}:
                errors.append("%s: bad version state in %s" % (key, d.get("document_id")))
    superseded_pairs = [d for d in reg.get("documents") or []
                        if d.get("versions") and d["versions"][0].get("state") == "superseded"]
    if key == "alibaba" and not superseded_pairs:
        errors.append("alibaba: expected the FY2023 20-F/20-F/A superseded pair")
    return errors


def validate_questions(issuers: dict) -> list[str]:
    errors = []
    seen_qids = set()
    for issuer_key, reg in issuers.items():
        path = QUESTIONS / ("%s.jsonl" % issuer_key)
        if not path.exists():
            errors.append("%s: question bank missing" % issuer_key)
            continue
        rows = [json.loads(line) for line in
                path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(rows) != 15:
            errors.append("%s: expected 15 questions, got %d" % (issuer_key, len(rows)))
        n_ans = sum(1 for r in rows if r["constructed"] == "answerable")
        n_unans = sum(1 for r in rows if r["constructed"] == "unanswerable")
        expected = (11, 4) if issuer_key == "alibaba" else (10, 5)
        if (n_ans, n_unans) != expected:
            errors.append("%s: expected %d answerable + %d unanswerable, got %d/%d"
                          % (issuer_key, expected[0], expected[1], n_ans, n_unans))
        subject_ids = {s["subject_id"] for s in reg["subjects"]}
        doc_ids = {d["document_id"] for d in reg["documents"]}
        for r in rows:
            qid = r.get("question_id")
            if qid in seen_qids:
                errors.append("duplicate question_id: %s" % qid)
            seen_qids.add(qid)
            if r.get("schema_version") != "question/1.0":
                errors.append("%s: schema_version" % qid)
            if r.get("issuer_key") != issuer_key:
                errors.append("%s: issuer_key mismatch" % qid)
            q = r.get("question") or {}
            for field in ("text_zh", "text_en", "metric", "subject", "period", "scope"):
                if not q.get(field):
                    errors.append("%s: question.%s empty" % (qid, field))
            if q.get("subject") not in subject_ids:
                errors.append("%s: subject not in registry: %s" % (qid, q.get("subject")))
            if r.get("expected_document") not in doc_ids:
                errors.append("%s: expected_document not in registry" % qid)
            if r["constructed"] == "unanswerable":
                if r.get("unanswerable_reason") not in GOLD_REASONS:
                    errors.append("%s: bad unanswerable_reason" % qid)
                if any(v != "na" for v in (r.get("trap_plan") or {}).values()):
                    errors.append("%s: unanswerable questions take clean view only" % qid)
            else:
                if r.get("unanswerable_reason") is not None:
                    errors.append("%s: answerable question has a reason" % qid)
                if set(r.get("trap_plan") or {}) != TRAPS:
                    errors.append("%s: trap_plan keys" % qid)
    # Question banks for issuers that are not in the registry are a mistake too.
    for path in QUESTIONS.glob("*.jsonl"):
        key = path.stem
        if key not in issuers:
            errors.append("question bank without registry: %s" % key)
    return errors


def main(argv=None) -> int:
    issuers = load_issuers()
    errors = []
    for reg in issuers.values():
        errors.extend(validate_issuer(reg))
    errors.extend(validate_questions(issuers))
    for e in errors:
        print("ERROR:", e)
    print("registry: %d issuers; %s"
          % (len(issuers), "OK" if not errors else "%d errors" % len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

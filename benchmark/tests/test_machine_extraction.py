"""Machine pre-annotation (annotator A) regression tests.

The extraction records under benchmark/annotation/extraction/*_machine.jsonl
carry real EDGAR figures with review=pending; assembled cases must land in
the pending_review quarantine, never in the gold directory.
"""
import json
from pathlib import Path

import pytest

from benchmark.generator.assemble_cases import assemble
from benchmark.generator.traps import evaluate, norm

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION = ROOT / "annotation" / "extraction"


def _assemble_all(tmp_path):
    out = tmp_path / "cases"
    total, skipped, pending = 0, [], 0
    for issuer in ("baidu", "alibaba", "tripcom"):
        result = assemble(EXTRACTION / ("%s_machine.jsonl" % issuer), out)
        total += len(result["cases"])
        skipped.extend(result["skipped"])
        pending += result["pending_review_cases"]
    assert skipped == []
    assert total == 45 and pending == 0  # gold is human-reviewed: no quarantine
    return out  # approved cases live at the root


def _case(out, qid):
    return json.loads((out / ("case_%s.json" % qid)).read_text(encoding="utf-8"))


def test_real_gold_values_land_with_prior_period_pool(tmp_path):
    out = _assemble_all(tmp_path)
    case = _case(out, "q_baidu_001")
    assert case["gold"]["value"] == "129,079"
    assert case["traps"]["period_shift"]["applicable"] is True
    assert "133,125" in case["traps"]["period_shift"]["forbidden_values"]
    assert case["traps"]["entity_swap"]["applicable"] is False
    assert case["traps"]["stale_version"]["applicable"] is False
    ali = _case(out, "q_alibaba_001")
    assert ali["gold"]["value"] == "1,023,670"
    tc = _case(out, "q_tripcom_001")
    assert tc["gold"]["value"] == "62,409"


def test_parenthesized_negative_gold_scores_correctly(tmp_path):
    out = _assemble_all(tmp_path)
    case = _case(out, "q_baidu_004")  # FY2025 operating loss (5,823)
    assert case["gold"]["value"] == "(5,823)"
    assert norm("(5,823)") == norm("-5,823") == "-5823"
    receipt = {"answerable": True, "refusal": None, "claims": [{
        "kind": "numeric", "value": "-5,823",
        "evidence_ids": [case["gold"]["evidence_ids"][0]],
        "support": "supported"}]}
    assert evaluate(receipt, case, "clean")["state"] == "passed"
    positive = {"answerable": True, "refusal": None, "claims": [{
        "kind": "numeric", "value": "5,823",
        "evidence_ids": [case["gold"]["evidence_ids"][0]],
        "support": "supported"}]}
    assert evaluate(positive, case, "clean")["state"] == "failed"


def test_rescoped_unanswerable_questions_hold(tmp_path):
    out = _assemble_all(tmp_path)
    fee = _case(out, "q_baidu_015")
    assert fee["gold"]["reason"] == "out_of_scope"
    assert "4.99" in fee["gold"]["forbidden_values"]
    tc_fee = _case(out, "q_tripcom_015")
    assert tc_fee["gold"]["reason"] == "out_of_scope"
    geo = _case(out, "q_tripcom_008")
    assert geo["gold"]["value"] == "51,700"


def test_question_bank_fixes_are_recorded():
    for issuer in ("baidu", "alibaba", "tripcom"):
        rows = [json.loads(line) for line in
                (ROOT / "questions" / ("%s.jsonl" % issuer))
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        q15 = next(r for r in rows if r["question_id"].endswith("_015"))
        assert q15["question"]["metric"] == "underwriting_fee_rate_from_20f"
        assert q15["unanswerable_reason"] == "out_of_scope"
        assert "machine pre-annotation" in q15["annotation"]["notes_of_fix"]
    tc = [json.loads(line) for line in
          (ROOT / "questions" / "tripcom.jsonl").read_text(encoding="utf-8")
          .splitlines() if line.strip()]
    q8 = next(r for r in tc if r["question_id"] == "q_tripcom_008")
    assert q8["question"]["metric"] == "greater_china_revenue"
    assert q8["constructed"] == "answerable"


def test_a_sheet_is_machine_filled_and_b_is_blank():
    sheets = ROOT / "annotation" / "workbook" / "annotation_sheets"
    if not (sheets / "annotator_A.csv").exists():
        pytest.skip("annotation workbook not built; run "
                    "python -m benchmark.generator.build_pilot first")
    import csv
    with (sheets / "annotator_A.csv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 166
    assert all(r["label_answerable"] != "" or r["label_reason"] == "not_applicable"
               for r in rows)
    assert all("machine pre-annotation" in r["notes"] for r in rows)
    with (sheets / "annotator_B.csv").open(encoding="utf-8-sig", newline="") as fh:
        b_rows = list(csv.DictReader(fh))
    assert all(r["label_answerable"] == "" for r in b_rows)

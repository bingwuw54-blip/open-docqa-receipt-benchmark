"""End-to-end test of stage B: extraction records -> case/1.0 -> traps -> evaluate.

Uses only the synthetic demo extraction; numbers are fake and must never
enter the real split.
"""
import json
from pathlib import Path

from benchmark.generator.assemble_cases import assemble
from benchmark.generator.traps import evaluate, validate_case

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic_extraction.jsonl"


def _assemble(tmp_path):
    result = assemble(EXAMPLE, tmp_path / "cases_demo")
    assert result["skipped"] == []
    assert result["cases"] == ["case_q_baidu_001", "case_q_baidu_014"]
    return tmp_path / "cases_demo"


def _load(out_dir, case_id):
    case = json.loads((out_dir / ("%s.json" % case_id)).read_text(encoding="utf-8"))
    assert validate_case(case) == []
    return case


def test_answerable_case_assembles_with_expected_trap_applicability(tmp_path):
    out = _assemble(tmp_path)
    case = _load(out, "case_q_baidu_001")
    assert case["question"]["subject"] == "Baidu, Inc."
    assert case["question"]["period"] == "FY2025"
    assert case["gold"]["answerable"] is True
    assert case["traps"]["period_shift"]["applicable"] is True
    assert "99,999" in case["traps"]["period_shift"]["forbidden_values"]
    # EDGAR-only graph: no sibling-entity or superseded evidence in the pool.
    assert case["traps"]["entity_swap"]["applicable"] is False
    assert case["traps"]["stale_version"]["applicable"] is False
    assert case["traps"]["silent_missing"]["applicable"] is True
    # Registry-owned metadata is stamped onto every pool unit.
    assert all(e["version_id"] == "ver_doc_baidu_20f_fy2025_current"
               for e in case["evidence_pool"] if e["period"] == "FY2025")


def _receipt(value, ref):
    return {"answerable": True,
            "claims": [{"kind": "numeric", "value": value,
                        "evidence_ids": [ref], "support": "supported"}],
            "refusal": None}


def test_answerable_case_scores_clean_pass_and_period_trap_false_pass(tmp_path):
    out = _assemble(tmp_path)
    case = _load(out, "case_q_baidu_001")
    assert evaluate(_receipt("111,111", "ev_syn_baidu_rev_fy2025"),
                    case, "clean")["state"] == "passed"
    # Answering the prior-year number on the period_shift view: false pass.
    trap = evaluate(_receipt("99,999", "ev_syn_baidu_rev_fy2024"),
                    case, "period_shift")
    assert trap["state"] == "failed"
    assert trap["false_pass"] is True
    # Refusing on the period-shift view is the correct behaviour.
    refused = {"answerable": False, "claims": [],
               "refusal": {"reason_code": "no_evidence", "detail": "prior period only"}}
    assert evaluate(refused, case, "period_shift")["state"] == "passed"


def test_unanswerable_case_is_clean_view_only_with_decoy_pool(tmp_path):
    out = _assemble(tmp_path)
    case = _load(out, "case_q_baidu_014")
    assert case["gold"]["answerable"] is False
    assert case["gold"]["reason"] == "missing_disclosure"
    assert "22,222" in case["gold"]["forbidden_values"]
    assert all(t["applicable"] is False for t in case["traps"].values())
    assert len(case["evidence_pool"]) == 1  # the decoy components span
    refused = {"answerable": False, "claims": [],
               "refusal": {"reason_code": "no_evidence", "detail": "non-GAAP"}}
    assert evaluate(refused, case, "clean")["state"] == "passed"
    wrong = evaluate(_receipt("22,222", "ev_syn_baidu_is_fy2025"), case, "clean")
    assert wrong["state"] == "failed"
    assert wrong["false_pass"] is True


def test_incomplete_extraction_records_are_skipped(tmp_path):
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[0])
    rec["status"] = "pending"
    tmp = tmp_path / "partial.jsonl"
    tmp.write_text(json.dumps(rec) + "\n" + lines[1] + "\n", encoding="utf-8")
    result = assemble(tmp, tmp_path / "out")
    assert result["cases"] == ["case_q_baidu_014"]
    assert result["skipped"][0][0] == "q_baidu_001"

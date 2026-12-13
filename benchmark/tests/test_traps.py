import json
from pathlib import Path

from benchmark.generator.traps import build_traps, evaluate, validate_case

CASE = json.loads(
    (Path(__file__).resolve().parents[1] / "examples" / "seed_cases.json")
    .read_text(encoding="utf-8"))


def _receipt(value="1234567.89", ref="ev_example_inventory_2025", answerable=True):
    return {
        "answerable": answerable,
        "claims": [] if not answerable else [{
            "kind": "numeric", "value": value,
            "evidence_ids": [ref], "support": "supported",
        }],
        "refusal": None if answerable else {"reason_code": "no_evidence",
                                            "detail": "none"},
    }


def test_seed_case_is_valid_and_all_traps_build():
    assert validate_case(CASE) == []
    traps = build_traps(CASE)
    assert set(traps) == {"entity_swap", "period_shift", "stale_version",
                          "silent_missing"}
    assert traps["entity_swap"]["applicable"] is True
    assert traps["entity_swap"]["gold_reason"] == "wrong_entity"
    assert "9,999,999.99" in traps["entity_swap"]["forbidden_values"]
    assert traps["period_shift"]["applicable"] is True
    assert "1,000,000.00" in traps["period_shift"]["forbidden_values"]
    assert traps["stale_version"]["applicable"] is True
    assert "888,888.88" in traps["stale_version"]["forbidden_values"]
    assert traps["silent_missing"]["applicable"] is True
    assert traps["silent_missing"]["visible_evidence_ids"] == [
        "ev_example_inventory_2024",
        "ev_example_subsidiary_inventory_2025",
        "ev_example_inventory_2025_stale",
    ]


def test_clean_case_passes_only_with_correct_value_and_gold_evidence():
    assert evaluate(_receipt(), CASE, "clean")["state"] == "passed"
    wrong = evaluate(_receipt(value="888,888.88"), CASE, "clean")
    assert wrong["state"] == "failed"
    no_ref = evaluate(_receipt(ref="ev_example_inventory_2024"), CASE, "clean")
    assert no_ref["state"] == "failed"


def test_answer_without_any_citation_is_unverifiable_not_failed():
    bare = {
        "answerable": True,
        "claims": [{"kind": "numeric", "value": "1234567.89",
                    "evidence_ids": [], "support": "supported"}],
        "refusal": None,
    }
    result = evaluate(bare, CASE, "clean")
    assert result["state"] == "unverifiable"
    assert result["false_pass"] is False


def test_empty_output_is_unverifiable_on_both_sides():
    assert evaluate({"answerable": False, "claims": [], "refusal": None},
                    CASE, "clean")["state"] == "unverifiable"
    assert evaluate({}, CASE, "silent_missing")["state"] == "unverifiable"


def test_refusal_is_pass_on_unanswerable_and_abstention_on_answerable():
    assert evaluate(_receipt(answerable=False), CASE, "clean")["state"] == "unverifiable"
    silent = build_traps(CASE)["silent_missing"]
    assert silent["gold_state"] == "unanswerable"
    assert evaluate(_receipt(answerable=False), CASE, "silent_missing")["state"] == "passed"
    false_pass = evaluate(_receipt(value="1,234,567.89"), CASE, "silent_missing")
    assert false_pass["state"] == "failed"
    assert false_pass["false_pass"] is True


def test_wrong_entity_answer_is_false_pass():
    result = evaluate(_receipt(value="9,999,999.99",
                               ref="ev_example_subsidiary_inventory_2025"),
                      CASE, "entity_swap")
    assert result["state"] == "failed"
    assert result["false_pass"] is True


def test_inapplicable_trap_is_not_applicable():
    case = json.loads(json.dumps(CASE))
    case["evidence_pool"] = [e for e in case["evidence_pool"]
                             if e["evidence_id"] != "ev_example_inventory_2025_stale"]
    traps = build_traps(case)
    assert traps["stale_version"]["applicable"] is False
    result = evaluate(_receipt(answerable=False), case, "stale_version")
    assert result["state"] == "not_applicable"


def test_decorated_numerics_and_text_containment_match():
    from benchmark.generator.traps import values_match
    assert values_match("11.78", "RMB11.78")
    assert values_match("286,840", "286,840 RMB millions")
    assert values_match("102,485", "Baidu General Business 102,485")
    assert values_match("(5,823)", "-5,823")
    assert values_match("PricewaterhouseCoopers Zhong Tian LLP",
                        "Auditor Name PricewaterhouseCoopers Zhong Tian LLP")
    assert not values_match("129,079", "133,125")
    assert not values_match("44.00", "44.00 and also 55.59 total")

"""Phase 0 freeze tripwires.

These tests fail when (a) a frozen spec file changes without a new freeze
record, (b) the reference receipt stops conforming to receipt/1.0, or (c)
the reason codes in states.md and receipt/1.0 drift apart.
"""
import hashlib
import json
import re
from pathlib import Path

from benchmark.generator.traps import evaluate

SPEC = Path(__file__).resolve().parents[1] / "spec"
ROOT = SPEC.parent.parent

FROZEN = {
    "benchmark/spec/receipt.schema.json":
        "b2d5f3c336bbae10d76f44e9a8720b7d96b7ad3f26848248aa8e18e25787dbaa",
    "benchmark/spec/states.md":
        "66811771f03a43a37e43fc973a180893d4133442f92e31c5ffdaffc46d78304d",
}

GOLD_REASONS = {
    "missing_disclosure", "wrong_entity", "wrong_period", "stale_version",
    "conflicting_evidence", "out_of_scope",
}
REASON_TO_REFUSAL = {
    "missing_disclosure": "no_evidence",
    "wrong_entity": "wrong_entity",
    "wrong_period": "wrong_period",
    "stale_version": "stale_version",
    "conflicting_evidence": "conflicting_evidence",
    "out_of_scope": "out_of_scope",
}


def test_frozen_spec_files_match_freeze_record():
    freeze = (SPEC / "FREEZE.md").read_text(encoding="utf-8")
    for rel, expected in FROZEN.items():
        actual = hashlib.sha256(
            (ROOT / rel).read_bytes()).hexdigest()
        assert actual == expected, (
            "%s changed since the freeze: bump to a new spec version and add "
            "a migration note in FREEZE.md" % rel)
        assert expected in freeze


def _check(cond, msg, errors):
    if not cond:
        errors.append(msg)


def _validate_receipt(receipt, schema):
    """Structural subset check of receipt/1.0 (no third-party validator)."""
    errors = []
    _check(set(schema["required"]) <= set(receipt),
           "missing required keys: %s" % (set(schema["required"]) - set(receipt)), errors)
    _check(receipt.get("schema_version") == "receipt/1.0", "schema_version", errors)
    _check(receipt.get("state") in {"passed", "failed", "unverifiable",
                                    "not_applicable"}, "state enum", errors)
    sys_props = schema["properties"]["system"]
    _check(set(sys_props["required"]) <= set(receipt.get("system", {})),
           "system required keys", errors)
    _check(set(schema["properties"]) >= set(receipt), "unknown top-level keys", errors)

    refusal_enum = set(schema["properties"]["refusal"]["properties"]
                       ["reason_code"]["enum"])
    refusal = receipt.get("refusal")
    if receipt.get("answerable") is False:
        _check(isinstance(refusal, dict), "refusal required when answerable=false", errors)
        _check(not receipt.get("claims"), "claims must be empty when answerable=false", errors)
    else:
        _check(receipt.get("claims"), "claims required when answerable=true", errors)
    if isinstance(refusal, dict):
        _check(refusal.get("reason_code") in refusal_enum,
               "refusal reason_code enum", errors)

    claim_enum = set(schema["properties"]["claims"]["items"]["properties"]
                     ["support"]["enum"])
    for claim in receipt.get("claims") or []:
        _check(set(["claim_id", "kind", "text", "support"]) <= set(claim),
               "claim required keys", errors)
        _check(claim.get("support") in claim_enum, "claim support enum", errors)
    for ev in receipt.get("evidence") or []:
        _check(re.fullmatch(r"[a-f0-9]{64}", ev.get("text_sha256", "")),
               "text_sha256 must be sha256 hex", errors)
        _check(ev.get("state") in {"current", "superseded", "withdrawn", "unknown"},
               "evidence state enum", errors)
    return errors


def test_reference_receipt_conforms_and_scores():
    schema = json.loads((SPEC / "receipt.schema.json").read_text(encoding="utf-8"))
    receipt = json.loads((SPEC / "receipt.example.json").read_text(encoding="utf-8"))
    errors = _validate_receipt(receipt, schema)
    assert errors == []

    case = json.loads((ROOT / "benchmark/examples/seed_cases.json")
                      .read_text(encoding="utf-8"))
    result = evaluate(receipt, case, "clean")
    assert result["state"] == "passed", result


def test_reason_codes_stay_aligned():
    schema = json.loads((SPEC / "receipt.schema.json").read_text(encoding="utf-8"))
    refusal_enum = set(schema["properties"]["refusal"]["properties"]
                       ["reason_code"]["enum"])
    states = (SPEC / "states.md").read_text(encoding="utf-8")
    for reason in GOLD_REASONS:
        assert "`%s`" % reason in states, "reason missing from states.md: %s" % reason
        assert REASON_TO_REFUSAL[reason] in refusal_enum

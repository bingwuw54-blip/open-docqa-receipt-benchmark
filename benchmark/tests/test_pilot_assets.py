"""Pilot asset tests: registry, question banks, workbook builder, kappa gate."""
import csv
import json
from pathlib import Path

from benchmark.annotation.compute_kappa import cohen_kappa, report
from benchmark.generator.build_pilot import build
from benchmark.registry.validate import (load_issuers, validate_issuer,
                                         validate_questions)

ROOT = Path(__file__).resolve().parents[1]


def test_registry_and_questions_cross_validate():
    issuers = load_issuers()
    assert set(issuers) == {"alibaba", "baidu", "tripcom"}
    errors = []
    for reg in issuers.values():
        errors.extend(validate_issuer(reg))
    errors.extend(validate_questions(issuers))
    assert errors == []


def test_alibaba_has_real_superseded_pair():
    reg = load_issuers()["alibaba"]
    by_id = {d["document_id"]: d for d in reg["documents"]}
    assert by_id["doc_alibaba_20f_fy2023"]["versions"][0]["state"] == "superseded"
    assert by_id["doc_alibaba_20fa_fy2023"]["supersedes"] == "doc_alibaba_20f_fy2023"
    for key in ("baidu", "tripcom"):
        assert not any(d["doc_type"] == "20-F/A"
                       for d in load_issuers()[key]["documents"])


def test_builder_emits_expected_variant_counts(tmp_path):
    manifest = build(tmp_path)
    # baidu/tripcom: 10 answerable x 5 views + 5 unanswerable x clean = 55
    # alibaba: 11 answerable (one clean+silent only) + 4 unanswerable = 56
    assert manifest["variants_total"] == 166
    assert manifest["extraction_tasks"] == 31
    assert manifest["by_issuer"]["baidu"] == {"total": 55, "clean": 15, "traps": 40}
    assert manifest["by_issuer"]["tripcom"] == {"total": 55, "clean": 15, "traps": 40}
    assert manifest["by_issuer"]["alibaba"] == {"total": 56, "clean": 15, "traps": 41}

    variants = [json.loads(line) for line in
                (tmp_path / "variants.jsonl").read_text(encoding="utf-8")
                .splitlines()]
    constructed = {}
    for qfile in (Path(__file__).resolve().parents[1] / "questions").glob("*.jsonl"):
        for line in qfile.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                constructed[row["question_id"]] = row["constructed"]
    unans_clean = [v for v in variants
                   if v["view"] == "clean"
                   and constructed[v["question_id"]] == "unanswerable"]
    assert len(unans_clean) == 14  # alibaba q012 flipped to answerable on review
    reasons = {v["gold_reason_planned"] for v in unans_clean}
    assert reasons == {"wrong_period", "missing_disclosure", "out_of_scope"}
    # the flipped q012 contributes clean + silent_missing only
    q012 = [v for v in variants if v["question_id"] == "q_alibaba_012"]
    assert {v["view"] for v in q012} == {"clean", "silent_missing"}

    sheets = tmp_path / "annotation_sheets"
    for name in ("annotator_A.csv", "annotator_B.csv"):
        with (sheets / name).open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 166
        assert [r["variant_id"] for r in rows] == [v["variant_id"] for v in variants]


def _write_sheet(path, labels):
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["variant_id", "label_answerable", "label_reason",
                         "confidence_1_5", "notes"])
        for vid, ans, reason in labels:
            writer.writerow([vid, ans, reason, 3, ""])


def _labels(n, flip=(), reason_map=None):
    out = []
    for i in range(n):
        ans = "true" if i % 2 == 0 else "false"
        if i in flip:
            ans = "false" if ans == "true" else "true"
        reason = ("answerable" if ans == "true"
                  else (reason_map or {}).get(i, "missing_disclosure"))
        out.append(("v%03d" % i, ans, reason))
    return out


def test_kappa_gate_pass_on_perfect_agreement(tmp_path):
    a = _labels(60)
    _write_sheet(tmp_path / "a.csv", a)
    _write_sheet(tmp_path / "b.csv", a)
    result = report(tmp_path / "a.csv", tmp_path / "b.csv")
    assert result["kappa_answerable"] == 1.0
    assert result["verdict"] == "PASS"


def test_kappa_gate_fails_on_moderate_disagreement(tmp_path):
    flip = set(range(0, 60, 3))  # 20/60 disagreements -> kappa far below gate
    a = _labels(60)
    b = _labels(60, flip=flip)
    _write_sheet(tmp_path / "a.csv", a)
    _write_sheet(tmp_path / "b.csv", b)
    result = report(tmp_path / "a.csv", tmp_path / "b.csv")
    assert result["kappa_answerable"] < 0.7
    assert result["verdict"] == "FAIL"
    assert "adjudicate" in result["protocol_on_fail"]


def test_kappa_survives_small_noise(tmp_path):
    a = _labels(60)
    b = _labels(60, flip={7, 23})
    _write_sheet(tmp_path / "a.csv", a)
    _write_sheet(tmp_path / "b.csv", b)
    result = report(tmp_path / "a.csv", tmp_path / "b.csv")
    assert result["kappa_answerable"] > 0.7
    assert result["verdict"] == "PASS"


def test_kappa_excludes_unannotated_rows(tmp_path):
    a = _labels(60)
    b = _labels(60)[:-5]
    _write_sheet(tmp_path / "a.csv", a)
    _write_sheet(tmp_path / "b.csv", b)
    result = report(tmp_path / "a.csv", tmp_path / "b.csv")
    assert result["pairs_scored"] == 55
    assert result["unannotated_or_malformed"] == 5


def test_cohen_kappa_known_values():
    # Identical raters -> 1.0; a degenerate one-class case -> pe=1, po=1.
    assert cohen_kappa(["x", "y"], ["x", "y"])[0] == 1.0
    assert cohen_kappa(["x", "x"], ["x", "x"])[0] == 1.0

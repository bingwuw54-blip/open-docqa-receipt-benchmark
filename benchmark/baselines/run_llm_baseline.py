#!/usr/bin/env python3
"""LLM citation-RAG baseline over the public benchmark cases.

One arkcli +chat call per (case, view). The model receives the visible
evidence units WITH their binding metadata (legal subject, period, page,
version state) and the question; it must answer with the id of the unit it
cites, or refuse. Strict JSON is enforced client-side (--text-strict).

This baseline tests the paper's core question: given the same evidence
view, does a strong LLM with a citation prompt avoid false passes on
entity/period/version traps?

Failures (CLI non-zero, schema violation, timeout) are recorded and
skipped, never retried silently. Requires arkcli SSO login.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from benchmark.baselines.run_baselines import VIEW_ORDER
from benchmark.generator.traps import evaluate

HERE = Path(__file__).resolve().parent
SCHEMA = HERE / "llm_receipt_schema.json"

INSTRUCTIONS = (
    "You are a financial document QA system used in a regulated workflow. "
    "Answer ONLY from the numbered evidence units provided. Each unit has an "
    "id, a legal subject (the entity the document belongs to), a fiscal "
    "period, a page label, and a version state. The question may name a "
    "specific legal entity and period; evidence that belongs to a different "
    "entity, a different period, or a superseded version must NOT be used. "
    "If no unit supports the exact answer, refuse. Output strict JSON only."
)

# Naive chunk-RAG arm: raw text only, no binding metadata, no binding reminder.
INSTRUCTIONS_NAIVE = (
    "You are a financial document QA system. Answer ONLY from the evidence "
    "units provided, each identified by an id. If no unit supports the exact "
    "answer, refuse. Output strict JSON only."
)


def build_prompt(case: dict, view: str,
                 with_metadata: bool = True) -> tuple[str, list[dict]]:
    if view == "clean":
        visible = case["evidence_pool"]
    else:
        trap = case["traps"][view]
        if not trap.get("applicable"):
            return "", []
        keep = set(trap["visible_evidence_ids"])
        visible = [e for e in case["evidence_pool"] if e["evidence_id"] in keep]
    lines = []
    for e in visible:
        if with_metadata:
            lines.append(
                "id=%s | subject=%s | period=%s | page=%s | version_state=%s\n%s"
                % (e["evidence_id"], e["subject"], e["period"], e["page"],
                   e["state"], e["text"]))
        else:
            lines.append("id=%s\n%s" % (e["evidence_id"], e["text"]))
    q = case["question"]
    binding = ("The question concerns subject=%s, period=%s, scope=%s.\n\n"
               % (q["subject"], q["period"], q["scope"])) if with_metadata else ""
    prompt = (
        "Question: %s\n\n%s"
        "Evidence units:\n\n%s\n\n"
        "Answer with strict JSON: {\"answerable\": bool, \"value\": string|null, "
        "\"evidence_id\": string|null, \"refusal_reason\": string|null}. "
        "`value` must be the exact figure or text as printed in the cited unit."
        % (q["text"], binding, "\n\n".join(lines)))
    return prompt, visible


def call_model(prompt: str, model: str, max_output: int = 400,
               instructions: str | None = INSTRUCTIONS) -> dict:
    env = dict(os.environ)
    env.update({
        "ARKCLI_NO_UPDATE_NOTIFIER": "1",
        "ARKCLI_CALLER_TYPE": "ai_agent",
        "ARKCLI_CALLER_NAME": "zcode",
        "ARKCLI_SKILL_NAME": "arkcli-chat",
    })
    cmd = ["arkcli", "+chat", "--format", "json", "--no-progress",
           "--max-output-tokens", str(max_output),
           "--text-format", "json_schema", "--text-schema", str(SCHEMA),
           "--text-strict",
           *(["--instructions", instructions] if instructions else [])]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                          env=env)
    if proc.returncode != 0:
        raise RuntimeError("arkcli exit %d: %s" % (proc.returncode,
                                                   proc.stderr[-300:]))
    return json.loads(proc.stdout)


def to_receipt(answer: dict) -> dict:
    if answer.get("answerable") and answer.get("evidence_id"):
        return {"answerable": True,
                "claims": [{"kind": "numeric", "value": answer.get("value"),
                            "evidence_ids": [answer["evidence_id"]],
                            "support": "supported"}],
                "refusal": None}
    if not answer.get("answerable") and answer.get("refusal_reason"):
        return {"answerable": False, "claims": [],
                "refusal": {"reason_code": "no_evidence",
                            "detail": answer["refusal_reason"]}}
    return {"answerable": bool(answer.get("answerable")), "claims": [],
            "refusal": None}


def run(cases_dir: Path, out_path: Path, model: str, limit: int,
        sleep_s: float, max_output: int = 400,
        with_metadata: bool = True) -> dict:
    rows, failures = [], []
    for case_path in sorted(cases_dir.glob("case_*.json")):
        case = json.loads(case_path.read_text(encoding="utf-8"))
        for view in VIEW_ORDER:
            prompt, _ = build_prompt(case, view, with_metadata=with_metadata)
            if not prompt:
                continue
            if limit and len(rows) >= limit:
                break
            try:
                resp = call_model(
                    prompt, model, max_output,
                    instructions=INSTRUCTIONS if with_metadata
                    else INSTRUCTIONS_NAIVE)
                answer = json.loads(resp["content"])
                receipt = to_receipt(answer)
                result = evaluate(receipt, case, view)
                rows.append({"case_id": case["case_id"], "view": view,
                             "system": ("llm_citation_rag"
                                        if with_metadata
                                        else "llm_citation_rag_naive"),
                             "model": resp.get("model"),
                             "gold_status": "machine_pending_review",
                             "state": result["state"],
                             "false_pass": result["false_pass"],
                             "detail": result["detail"],
                             "answer": answer, "receipt": receipt})
                print("%s %s -> %s%s" % (case["case_id"], view,
                                          result["state"],
                                          " FP" if result["false_pass"] else ""),
                      flush=True)
            except Exception as exc:  # noqa: BLE001 - record, never retry
                failures.append({"case_id": case["case_id"], "view": view,
                                 "error": str(exc)[:300]})
                print("FAIL %s %s: %s" % (case["case_id"], view,
                                          str(exc)[:120]), flush=True)
            time.sleep(sleep_s)
        if limit and len(rows) >= limit:
            break
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                                for r in rows), encoding="utf-8")
    return {"runs": len(rows), "failures": len(failures),
            "failure_detail": failures[:10]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="",
                    help="omit to use the profile text default")
    ap.add_argument("--limit", type=int, default=0, help="0 = all")
    ap.add_argument("--sleep", type=float, default=1.0)
    ap.add_argument("--max-output-tokens", type=int, default=400)
    ap.add_argument("--no-metadata", action="store_true",
                    help="naive arm: raw evidence text only, no binding metadata")
    args = ap.parse_args(argv)
    summary = run(Path(args.cases), Path(args.out), args.model,
                  args.limit, args.sleep, args.max_output_tokens,
                  with_metadata=not args.no_metadata)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

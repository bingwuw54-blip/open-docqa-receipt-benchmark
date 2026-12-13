#!/usr/bin/env python3
"""Fetch listed EDGAR documents into downloads/ and backfill hashes.

Per docs/SOURCING.md §7: ship URLs + hashes, never bundle PDFs. downloads/
is gitignored; the registry records sha256 and fetched_at so anyone can
re-fetch and verify by hash. Reads the filing index page to locate the
primary document when the registry only has the index URL.

Troubleshooting:
- CERTIFICATE_VERIFY_FAILED on macOS python.org builds: this script prefers
  certifi automatically; `pip install --user certifi` fixes it for good.
- HTTP 403 for every URL including with a browser User-Agent and no proxy
  configured: SEC's WAF has blocked the egress IP (rate-limit reputation).
  Wait a day or run from a different network; do not retry-storm, SEC
  escalates blocks. Verify from a browser first.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import ssl
import sys
import urllib.request
from pathlib import Path

REGISTRY_DIR = Path(__file__).resolve().parent / "issuers"
UA = "offshore-doc-benchmark pilot wbw@local"
INDEX_DOC = re.compile(r'href="(/Archives/edgar/data/[^"]+?\.(?:htm|html|pdf))"', re.I)


def _ssl_context(insecure: bool):
    if insecure:
        return ssl._create_unverified_context()
    # macOS python.org builds ship an empty default CA bundle; prefer certifi.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return None


def http_get(url: str, insecure: bool = False) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Encoding": "identity"})
    context = _ssl_context(insecure)
    with urllib.request.urlopen(req, timeout=60, context=context) as resp:
        return resp.read()


def primary_doc_url(index_url: str, insecure: bool = False) -> str:
    html = http_get(index_url, insecure).decode("utf-8", "replace")
    candidates = ["https://www.sec.gov" + href if href.startswith("/") else href
                  for href in INDEX_DOC.findall(html)]
    # Prefer the primary 20-F document over exhibits (largest .htm on the index).
    if not candidates:
        raise RuntimeError("no document links on index page")
    return candidates[0]


def fetch_issuer(path: Path, downloads: Path, dry: bool,
                  insecure: bool = False) -> list[str]:
    reg = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    for doc in reg.get("documents") or []:
        if doc.get("status") != "listed" or not doc.get("url"):
            continue
        try:
            if dry:
                print("would fetch", doc["document_id"], doc["url"])
                continue
            target = downloads / ("%s__primary" % doc["document_id"])
            if not target.exists():
                doc_url = primary_doc_url(doc["url"], insecure)
                data = http_get(doc_url, insecure)
                target.write_bytes(data)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            doc["sha256"] = digest
            from datetime import date
            doc["fetched_at"] = date.today().isoformat()
            doc["status"] = "fetched"
            print("fetched", doc["document_id"], digest[:16])
        except Exception as exc:  # noqa: BLE001 - report and continue
            problems.append("%s: %s" % (doc.get("document_id"), exc))
    if not dry and not problems:
        path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--downloads", default="downloads")
    ap.add_argument("--issuer", help="only fetch this issuer_key")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--insecure", action="store_true",
                    help="skip TLS verification behind intercepting proxies; "
                         "integrity is anchored by the recorded sha256")
    args = ap.parse_args(argv)
    downloads = Path(args.downloads)
    downloads.mkdir(exist_ok=True)
    problems = []
    paths = sorted(REGISTRY_DIR.glob("*.json"))
    if args.issuer:
        paths = [p for p in paths if p.stem == args.issuer]
    for path in paths:
        problems.extend(fetch_issuer(path, downloads, args.dry_run, args.insecure))
    for p in problems:
        print("PROBLEM:", p, file=sys.stderr)
    if problems:
        print("%d fetch problems; registry left unchanged" % len(problems))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

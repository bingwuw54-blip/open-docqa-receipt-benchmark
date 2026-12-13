# Public Document Sourcing and Licensing

Status: decision required. No corpus has been downloaded into this repository.

## 1. Requirements

Each source document must provide:

- a stable public URL and retrieval date;
- publisher/issuer identity;
- language and jurisdiction;
- document type and fiscal period;
- content hash (SHA-256);
- redistribution status: `full`, `spans_only`, or `link_only`;
- enough layout complexity to be realistic: consolidated statements, notes, comparatives, scanned pages, and tables.

## 2. Candidate sources

### SEC EDGAR

- Public domain in the United States.
- 10-K, 20-F, 40-F, 8-K exhibits, and annual reports.
- Strong for layout and table diversity, weak for Chinese offshore-bond workflow.
- Can be redistributed with attribution; still check the filer's exhibits and third-party content.

### HKEX / issuer investor relations

- Closest to the offshore-bond domain.
- Filings may be subject to HKEX terms and issuer copyright; redistribution is not automatically allowed.
- Safe default: store URL, retrieval date, hash, and evidence spans; provide a fetch-and-verify script rather than bundling PDFs.

### Government / regulator sites

- NDRC, MOF, local government, and exchange pages.
- Terms vary; do not assume public readability equals redistribution rights.
- Useful for approval and project-filing traps.

### Synthetic or licensed corpus

- Only for smoke tests or a controlled layout study.
- Must be labeled as synthetic.
- Do not mix synthetic cases into the main split.

## 3. Recommended path

1. Start with 3 issuers from SEC EDGAR for a license-safe pilot, even though the workflow is US filing rather than offshore bond.
2. Add 3-5 HKEX issuers in `link_only` mode after legal review; ship hashes and extraction scripts, not PDFs.
3. Keep the private offshore-bond case study separate from the public benchmark.
4. Do not publish a PDF unless the license explicitly permits redistribution.

## 4. Document graph

For each document, produce:

```text
document
  document_id, issuer, source_url, fetched_at, sha256, license_status
  versions[]
    version_id, revision, finality, state, effective_at
  evidence[]
    evidence_id, version_id, page_pdf, page_printed, section_path
    subject, period, scope, text, text_sha256
```

The graph is built before questions. Questions are sampled from note-level items that are not already material facts in the evaluated deployment.

## 5. Pairing constraints

- **Entity trap** needs at least two legal entities with same-period evidence. Many issuers will not qualify.
- **Period trap** needs current and prior-period evidence for the same entity and metric.
- **Stale trap** needs a current version and a superseded version. Public filings may only provide a restatement or correction; if no real version pair exists, mark `applicable=false`, do not fabricate.
- **Missing trap** only needs the gold evidence to be removable from the visible view.

Do not force all four traps onto every case. Report applicability by issuer.

## 6. Red flags

- A document that is publicly readable but not redistributable.
- A scanned PDF whose OCR is too poor to support a gold value.
- A "subsidiary report" that is actually the same consolidated report under a different file name.
- A prior-year column mislabeled as current in a way that cannot be independently checked.
- A gold value that only exists in a table image and cannot be verified by two annotators.

## 7. Artifact policy

Preferred release:

- schema, generator, evaluator, and tests;
- source manifest with URLs and hashes;
- evidence spans and annotations;
- fetch script;
- a small `full` redistribution subset only where permitted.

This is less convenient than a zip of PDFs, but it is legally defensible and still reproducible by hash.

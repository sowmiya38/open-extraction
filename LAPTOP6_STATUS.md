# Laptop 6 Extraction Status

- **Branch:** `laptop-6` (branched from `origin/main` `171971e`, assignment commit `7376d22`)
- **Executed on:** Laptop 4 machine (`eng+hin` OCR, `dpi=200`, `min_chars=30`, `workers=4`, `OMP_THREAD_LIMIT=1`)
- **Source workbook:** `CAG_NEW_UPLOADS_2026_12_29_SCHEMA.xlsx` (`2,113` unique PDFs)
- **Status:** **COMPLETE (`2,034 / 2,034` — `100.00%`)**
- **Updated:** 2026-12-30

## Assignment & Exclusions
| Category | Count |
| --- | ---: |
| Total unique PDFs (`Extraction_Input`) | 2,113 |
| Excluded — overlap (`12` in 16k/live OS, `4` in 51k/live OS / `main`, `1` in 51k / `laptop-4`) | 17 |
| Excluded — test entries (`test_flag != ''`) | 18 |
| Excluded — inactive (`status = 0`) | 9 |
| Excluded — HTTP `403` on CloudFront | 35 |
| **Assigned & completed (`assignments/laptop-6.txt`)** | **2,034** |

Full exclusion log: `assignments/laptop-6_excluded.csv`.

## Run Notes
- `2,033` PDFs extracted from default CDN (`https://d1jmc0u14z2tmp.cloudfront.net/uploads`).
- `1` PDF (`uploads/tenders/Bid_inviting_for_sale_of_scrap_iron_racks.pdf`) extracted from alternate CDN (`https://d3pdt8nis7o0ff.cloudfront.net/uploads`) after verifying HTTP `403` on default CDN and HTTP `200` on alternate CDN.
- `169` `office_name` rows unescaped from HTML `&amp;` → `&` to match the 51k Excel and `cag-docs-v1`.
- `1` transient read timeout (`uploads/media/Tour-Programme-CAE-06aec24c3e83f86-96553833.pdf`) succeeded on immediate retry (`15` pages, `1.1s`).

## Validation Summary (Strict LF `\n`)
- **Checkpoints (`output_laptop6/checkpoints/done_s3_keys.txt`):** `2,034 / 2,034` (`0` duplicates, `0` missing, `0` outside assignment, `0` overlap with `origin/main` or `origin/laptop-4`)
- **Unresolved failures:** `0` (`failed.jsonl` removed after retry succeeded)
- **NDJSON chunks (`output_laptop6/ndjson/`):** `129` files (`batch_00001.ndjson`..`batch_00129.ndjson`)
- **Total NDJSON size:** `415.36 MB` (largest file: `batch_00026.ndjson`, `8.76 MB`; `0` empty; `0` CRLF; `0` corrupt lines)
- **Total valid pages written:** `126,200` (`5,472` OCR pages = `4.3%`)
- **Unique `doc_id`s with text:** `2,033` (`1` textless/empty PDF)
- **Schema checks:** `0` `_id` mismatches (all `<doc_id>:<page_no>`), `0` `&amp;` in `office_name`
- **Languages:** `en` `97,873`, `hi` `28,327`
- **Leftover temp PDFs in `output_laptop6/downloads/`:** `0`

## Consolidation / Ingestion Notes
- **2 NDJSON files** contain unescaped Unicode line separators (`\u2028`, `\u2029`, `\x85`, etc.) from `ensure_ascii=False`. All files are valid LF (`\n`) delimited NDJSON; parse strictly on `\n` (not `str.splitlines()`).
- When merging into `main`, rename `output_laptop6/ndjson/batch_*.ndjson` → `output/ndjson/laptop6_batch_*.ndjson` and append `output_laptop6/checkpoints/done_s3_keys.txt` into `output/checkpoints/done_s3_keys.txt`.
- Phase 2 ingestion reminder: verify `_id` format (`<doc_id>:<page_no>` matches `laptop-1..5`, whereas workbook `Summary!B20` noted `<doc_id>-<page_no:05d>`).
- Do **not** run `bulk_ingest_ndjson.py` during extraction phase.

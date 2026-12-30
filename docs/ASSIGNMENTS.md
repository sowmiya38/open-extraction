# 5-Laptop PDF Assignments

All **51,034** published PDFs (`status = 1` in `CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx`) were accounted for:
- **Already completed before split:** `4,391`
- **Remaining unprocessed PDFs:** `46,643`

The remaining **46,643** PDFs are divided into **5 non-overlapping files** under `assignments/`:

| Laptop | Branch | Assignment File | Count | Command |
| --- | --- | --- | ---: | --- |
| Laptop 1 | `laptop-1` | `assignments/laptop-1.txt` | 9,329 | `python extract_and_prepare.py --published-only --keys-file assignments/laptop-1.txt --workers 8` |
| Laptop 2 | `laptop-2` | `assignments/laptop-2.txt` | 9,329 | `python extract_and_prepare.py --published-only --keys-file assignments/laptop-2.txt --workers 4` |
| Laptop 3 | `laptop-3` | `assignments/laptop-3.txt` | 9,329 | `python extract_and_prepare.py --published-only --keys-file assignments/laptop-3.txt --workers 4` |
| Laptop 4 | `laptop-4` | `assignments/laptop-4.txt` | 9,329 | `python extract_and_prepare.py --published-only --keys-file assignments/laptop-4.txt --workers 4` |
| Laptop 5 | `laptop-5` | `assignments/laptop-5.txt` | 9,327 | `python extract_and_prepare.py --published-only --keys-file assignments/laptop-5.txt --workers 4` |

## Laptop 6 (New Uploads — 29 Dec 2026)

Source workbook: `CAG_NEW_UPLOADS_2026_12_29_SCHEMA.xlsx` (`2,113` unique PDFs).

| Filter | Count | Notes |
| --- | ---: | --- |
| Total unique PDFs | 2,113 | All rows in `Extraction_Input` |
| Excluded: overlapping | 17 | `12` in 16k/live OpenSearch, `4` in 51k/live OpenSearch (already in `main`), `1` in 51k (already done on `laptop-4`) |
| Excluded: test entries | 18 | `test_flag != ''` (`13` `note_test_entry`, `3` `filename_test_entry`, `2` `title_test_entry`) |
| Excluded: inactive | 9 | `status = 0` |
| Excluded: HTTP 403 | 35 | Remaining active non-test non-overlapping rows returning CloudFront `403` |
| **Assigned to `laptop-6`** | **2,034** | `2,033` default CDN (`d1jmc0u14z2tmp`) + `1` alt CDN (`d3pdt8nis7o0ff`) |

Full exclusion log: `assignments/laptop-6_excluded.csv`.

Commands (run on branch `laptop-6`, executed on Laptop 4 machine):
- Default CDN (`2,033` PDFs):
  ```powershell
  python extract_and_prepare.py --excel assignments/laptop-6_metadata.xlsx --keys-file assignments/laptop-6_default_cdn.txt --output-dir output_laptop6 --workers 4
  ```
- Alternate CDN (`1` PDF on `d3pdt8nis7o0ff.cloudfront.net`):
  ```powershell
  python extract_and_prepare.py --excel assignments/laptop-6_metadata.xlsx --keys-file assignments/laptop-6_alt_cdn.txt --cdn-base https://d3pdt8nis7o0ff.cloudfront.net/uploads --output-dir output_laptop6 --workers 1
  ```

## Rules
1. Work **only** on your assigned `--keys-file` and your assigned Git branch (`laptop-1`..`laptop-6`).
2. Do **not** push extraction work directly to `main`.
3. Do **not** run `bulk_ingest_ndjson.py` (OpenSearch ingestion is a separate later phase).

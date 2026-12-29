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

## Rules
1. Work **only** on your assigned `--keys-file` and your assigned Git branch (`laptop-1`..`laptop-5`).
2. Do **not** push extraction work directly to `main`.
3. Do **not** run `bulk_ingest_ndjson.py` (OpenSearch ingestion is a separate later phase).

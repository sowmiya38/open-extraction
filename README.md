# open-extraction

Local PDF extraction + Tesseract OCR pipeline to prepare CAG's remaining report PDFs as **OpenSearch Serverless (`cag-docs-v1`) `_bulk`-ready NDJSON** — with **zero AWS Textract cost** and **no AWS credentials needed** during extraction.

## Download CDN

```text
https://d1jmc0u14z2tmp.cloudfront.net/uploads
```

Example:
`uploads/download_audit_report/2024/<file>.pdf` → `https://d1jmc0u14z2tmp.cloudfront.net/uploads/download_audit_report/2024/<file>.pdf`

## Files in This Repository

| File | Purpose |
|---|---|
| `CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx` | **51,765** unique S3-verified remaining report PDFs (not yet in OpenSearch) with clean metadata (`s3_uri`, `s3_key`, `title`, `category`, `year`, `website_ids`, `office_name`, `website_url`, `status`, `language`) |
| `extract_and_prepare.py` | Downloads PDFs from CloudFront, extracts text with **PyMuPDF**, runs **Tesseract OCR** on scanned pages only, writes rotating `_bulk`-ready NDJSON chunks, deletes temp PDFs automatically, and checkpoints progress |
| `bulk_ingest_ndjson.py` | Optional resumable uploader to push `output/ndjson/batch_*.ndjson` into AWS OpenSearch Serverless (`cag-docs-v1`) |
| `requirements.txt` | Python package dependencies |
| `.env.example` | Placeholder env template (for optional OpenSearch upload only — **never commit `.env`**) |

---

## 1. Setup on Local PC

### Step 1: Install Python 3.10+ & Packages

```bash
pip install -r requirements.txt
```

### Step 2: Install Tesseract OCR (for scanned PDF pages)

- **Windows:** Install from UB-Mannheim Tesseract (`C:\Program Files\Tesseract-OCR\`). Select **Hindi (`hin`)** additional script data during install for Hindi reports.
- **Ubuntu / Debian:**
  ```bash
  sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
  ```
- **macOS:**
  ```bash
  brew install tesseract tesseract-lang
  ```

*(If Hindi traineddata is not installed, `extract_and_prepare.py` automatically falls back to `eng`.)*

---

## 2. Extract & Generate Ready-to-Ingest Files

### Quick test (first 5 published PDFs)

```bash
python extract_and_prepare.py --published-only --limit 5
```

Inspect `output/ndjson/batch_00001.ndjson`.

### Full run (recommended: published PDFs only)

```bash
python extract_and_prepare.py --published-only --workers 4
```

### Useful options

| Flag | Description |
|---|---|
| `--published-only` | Process only `status = 1` PDFs (skips unpublished records hidden from public search) |
| `--category "Audit Report"` | Run one category at a time |
| `--workers 4` | Parallel download/extraction threads (tune for your CPU/bandwidth) |
| `--limit 500 --offset 0` | Process a slice/batch |
| `--ocr-lang eng+hin` | Tesseract language pack(s) (default: `eng+hin`) |
| `--ocr-dpi 200` | Render DPI for scanned pages (default: `200`) |
| `--no-ocr` | Skip OCR (text-only fast pass) |
| `--keep-pdfs` | Keep downloaded PDFs on disk (default deletes each PDF after extraction to save ~195 GB) |
| `--reset-checkpoint` | Restart from scratch |

**Resuming:** If interrupted, re-run the exact same command — it reads `output/checkpoints/done_s3_keys.txt` and picks up where it stopped. Any failures are logged to `output/checkpoints/failed.jsonl`.

---

## 3. Output Format (Exact `cag-docs-v1` Schema)

Each `output/ndjson/batch_XXXXX.ndjson` contains paired `_bulk` action + page document lines:

```json
{"index":{"_index":"cag-docs-v1","_id":"<doc_id>:<page_no>"}}
{"doc_id":"<sha1(bucket/s3_key)>","s3_key":"uploads/download_audit_report/...","title":"...","category":"Audit Report","year":2024,"page_no":1,"page_count":120,"ocr":false,"body":"...","website_ids":[1],"status":1,"language":"en","office_name":["CAG (Main Website)"],"website_url":["/"]}
```

- **`doc_id` formula** matches the existing OpenSearch index: `sha1("cag-website-dev/" + s3_key)`.
- **`_id` format** (`<doc_id>:<page_no>`) makes re-uploading idempotent.
- **`office_name`**, **`website_ids`**, and **`website_url`** are stored as aligned JSON arrays.

---

## 4. Handoff / Upload to OpenSearch

Once extraction finishes, either share the **`output/ndjson/`** folder for ingestion, **or** upload directly (requires AWS access keys in a local `.env` copied from `.env.example`):

```bash
# 1. Verify file & page counts (no writes)
python bulk_ingest_ndjson.py --dry-run

# 2. Test 1 chunk
python bulk_ingest_ndjson.py --limit 1

# 3. Upload all chunks (resumable via output/checkpoints/ingested_ndjson_files.txt)
python bulk_ingest_ndjson.py
```

---

## Security Note

- **No AWS keys, DB passwords, or `.env` files are stored in this repository.**
- Never commit `.env`, `downloads/`, or `output/` (already excluded in `.gitignore`).

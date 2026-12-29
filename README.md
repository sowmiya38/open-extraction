# open-extraction

Standardized, reproducible local PDF text-extraction and OCR pipeline for CAG report PDFs.  
Downloads PDFs from CloudFront, extracts native text with **PyMuPDF**, runs **Tesseract OCR** on scanned pages only, and writes `_bulk`-ready rotating **NDJSON** chunks (`output/ndjson/batch_XXXXX.ndjson`) while automatically deleting temporary PDFs to save disk space.

> **IMPORTANT — CURRENT PHASE SCOPE:**  
> This phase covers **PDF distribution, local extraction, verification, and GitHub branch consolidation only**.  
> **DO NOT** run `bulk_ingest_ndjson.py` or trigger any OpenSearch ingestion. OpenSearch ingestion will be handled separately after all 5 laptops finish extraction and merge into `main`.

---

## 1. Folder Structure

```text
open-extraction/
├── assignments/                          # Non-overlapping PDF s3_key lists per laptop
│   ├── laptop-1.txt                      # 9,329 PDFs (Branch: laptop-1)
│   ├── laptop-2.txt                      # 9,329 PDFs (Branch: laptop-2)
│   ├── laptop-3.txt                      # 9,329 PDFs (Branch: laptop-3)
│   ├── laptop-4.txt                      # 9,329 PDFs (Branch: laptop-4)
│   └── laptop-5.txt                      # 9,327 PDFs (Branch: laptop-5)
├── docs/
│   ├── ASSIGNMENTS.md                    # 5-laptop distribution & verification guide
│   └── GIT_WORKFLOW.md                   # Beginner-friendly Git branching & merge guide
├── output/                               # Created automatically during extraction
│   ├── ndjson/                           # Rotating _bulk-ready NDJSON files (batch_00001.ndjson...)
│   ├── checkpoints/
│   │   ├── done_s3_keys.txt              # Completed s3_keys (used for auto-resume)
│   │   └── failed.jsonl                  # Any failed PDFs with error messages
│   └── tmp_pdfs/                         # Temporary PDFs (auto-deleted after extraction)
├── CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx  # Master metadata (51,765 total; 51,034 published)
├── extract_and_prepare.py                # Main download + PyMuPDF + Tesseract OCR script
├── bulk_ingest_ndjson.py                 # DO NOT RUN IN THIS PHASE (OpenSearch ingestion)
├── requirements.txt                      # Python package dependencies
├── .env.example                          # Env template (not needed for extraction)
└── README.md                             # This file
```

---

## 2. Prerequisites & Software Versions

Every laptop must install:

1. **Git** (latest)
2. **Python 3.10+** (tested on **Python 3.10.11**)
3. **Tesseract OCR** (tested on **v5.4.0.20240606**) with English (`eng`) and Hindi (`hin`) language data:
   - **Windows:**
     ```powershell
     winget install --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
     ```
     *(Default install path: `C:\Program Files\Tesseract-OCR\tesseract.exe`. Select **Hindi (`hin`)** additional script data during install if available; otherwise `extract_and_prepare.py` falls back to `eng`.)*
   - **Ubuntu / Debian:**
     ```bash
     sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
     ```
   - **macOS:**
     ```bash
     brew install tesseract tesseract-lang
     ```

### Required Python Packages (`requirements.txt`)
- `openpyxl>=3.1.2`
- `pymupdf>=1.24.0`
- `pytesseract>=0.3.10`
- `Pillow>=10.0.0`
- `requests>=2.31.0`
- `python-dotenv>=1.0.0`

---

## 3. Environment Setup (Step-by-Step)

### Step 1: Clone the Repository & Checkout Your Assigned Branch

Replace `laptop-X` with your assigned branch (`laptop-1`, `laptop-2`, `laptop-3`, `laptop-4`, or `laptop-5`):

```bash
git clone https://github.com/sowmiya38/open-extraction.git
cd open-extraction
git checkout laptop-X
```

*(See [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md) for full Git instructions.)*

### Step 2: Create a Python Virtual Environment & Install Dependencies

- **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install --upgrade pip
  pip install -r requirements.txt
  ```
- **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install --upgrade pip
  pip install -r requirements.txt
  ```

### Step 3: Verify Tesseract & Python Setup

```bash
tesseract --version
python -c "import pymupdf, pytesseract, openpyxl, requests; print('Setup OK')"
```

---

## 4. 5-Laptop PDF Assignment

Out of **51,034** published PDFs (`status = 1`), **4,391** were already extracted, leaving **46,643** remaining PDFs split equally with **zero overlap**:

| Laptop | Git Branch | Assignment File | Assigned PDFs |
| --- | --- | --- | ---: |
| Laptop 1 (Current GPU) | `laptop-1` | `assignments/laptop-1.txt` | 9,329 |
| Laptop 2 (CPU) | `laptop-2` | `assignments/laptop-2.txt` | 9,329 |
| Laptop 3 (CPU) | `laptop-3` | `assignments/laptop-3.txt` | 9,329 |
| Laptop 4 (CPU) | `laptop-4` | `assignments/laptop-4.txt` | 9,329 |
| Laptop 5 (CPU) | `laptop-5` | `assignments/laptop-5.txt` | 9,327 |

See [docs/ASSIGNMENTS.md](docs/ASSIGNMENTS.md) for full details.

---

## 5. Running the Extraction

### Quick 5-PDF Test (Verify Before Full Run)

```bash
python extract_and_prepare.py --published-only --keys-file assignments/laptop-X.txt --limit 5
```

### Full Assigned Run

Replace `laptop-X` with your laptop number (`laptop-1` through `laptop-5`):

```bash
python extract_and_prepare.py --published-only --keys-file assignments/laptop-X.txt --workers 4
```

*(You can tune `--workers` to `4`–`8` depending on your CPU cores and internet bandwidth. If interrupted, re-run the **exact same command**—it automatically resumes from `output/checkpoints/done_s3_keys.txt`.)*

---

## 6. Extraction Methodology & Output Format

- **Download CDN:** `https://d1jmc0u14z2tmp.cloudfront.net/uploads`
- **Text Extraction:** `pymupdf` extracts embedded text page-by-page.
- **OCR Fallback:** If a page has fewer than `30` native characters, it is rendered at `200 DPI` grayscale and processed with `tesseract` (`eng+hin`, falling back to `eng` if `hin` is not installed).
- **Disk Space Safety:** Each downloaded PDF is deleted immediately after extraction.
- **Output Location:** `output/ndjson/batch_00001.ndjson`, `batch_00002.ndjson`, etc.
- **Output Schema (2 lines per page):**
  ```json
  {"index":{"_index":"cag-docs-v1","_id":"<doc_id>:<page_no>"}}
  {"doc_id":"<sha1>","s3_key":"uploads/...","title":"...","category":"Audit Report","year":2024,"page_no":1,"page_count":7,"ocr":false,"body":"...","website_ids":[1],"status":1,"language":"en","office_name":["CAG (Main Website)"],"website_url":["/"]}
  ```

---

## 7. Verification & Troubleshooting

### Verify Completed & Failed Counts

```bash
# Count completed PDFs
python -c "print('Done:', len(open('output/checkpoints/done_s3_keys.txt', encoding='utf-8').read().splitlines()))"

# Check failed PDFs (if any)
python -c "from pathlib import Path; p=Path('output/checkpoints/failed.jsonl'); print('Failed:', len(p.read_text().splitlines()) if p.exists() else 0)"
```

### Common Errors & Fixes
- **`tesseract is not installed or it's not in your PATH`:** Install Tesseract OCR (Section 2) and restart your terminal. On Windows, ensure `C:\Program Files\Tesseract-OCR` is in `PATH` or installed at the default location.
- **`code=7: cannot find page X in page tree`:** Corrupted source PDF on CloudFront; automatically logged to `output/checkpoints/failed.jsonl` without stopping the run.
- **Network timeout / interrupted run:** Re-run the exact same `extract_and_prepare.py` command; it resumes from `output/checkpoints/done_s3_keys.txt`.

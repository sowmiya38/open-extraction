#!/usr/bin/env python3
"""
Local PDF text extraction + Tesseract OCR -> OpenSearch-ready _bulk NDJSON.

Workflow:
  1. Reads CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx (51,765 remaining report PDFs).
  2. Downloads each PDF from CloudFront CDN (no AWS credentials needed):
       https://d1jmc0u14z2tmp.cloudfront.net/uploads/<relative-path>
  3. Extracts text page-by-page using PyMuPDF (fitz).
  4. Runs Tesseract OCR ONLY on scanned / low-text pages (< --ocr-min-chars).
  5. Writes OpenSearch Serverless _bulk-ready NDJSON chunks (1 doc per PDF page)
     using the exact cag-docs-v1 schema and doc_id formula:
       doc_id = sha1(f"{bucket}/{s3_key}")
  6. Deletes each downloaded PDF immediately after extraction (unless --keep-pdfs).
  7. Tracks completed / failed s3_keys in checkpoints so runs are safely resumable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

import fitz  # PyMuPDF
import openpyxl
import requests
from PIL import Image
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    import pytesseract
except ImportError:
    pytesseract = None

DEFAULT_EXCEL = Path(__file__).resolve().parent / "CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx"
DEFAULT_CDN_BASE = "https://d1jmc0u14z2tmp.cloudfront.net/uploads"
DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "output"
DEFAULT_BUCKET = "cag-website-dev"
DEFAULT_INDEX = "cag-docs-v1"

_thread_local = threading.local()
_write_lock = threading.Lock()


def parse_json_list(val, cast=str) -> list:
    if val is None or (isinstance(val, str) and not val.strip()):
        return []
    if isinstance(val, list):
        return [cast(x) for x in val]
    s = str(val).strip()
    if s.startswith("["):
        return [cast(x) for x in json.loads(s)]
    return [cast(s)]


def compute_doc_id(bucket: str, s3_key: str) -> str:
    """Matches existing cag-docs-v1 S3->SQS->Lambda convention: sha1(bucket/s3_key)."""
    clean_key = s3_key.lstrip("/")
    return hashlib.sha1(f"{bucket}/{clean_key}".encode("utf-8")).hexdigest()


def build_download_url(cdn_base: str, s3_key: str) -> str:
    base = cdn_base.rstrip("/")
    rel = s3_key.lstrip("/")
    # Avoid double "uploads/uploads/" when CDN base already ends with /uploads
    if base.lower().endswith("/uploads") and rel.lower().startswith("uploads/"):
        rel = rel[8:]
    encoded = "/".join(quote(part) for part in rel.split("/"))
    return f"{base}/{encoded}"


def get_http_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        sess = requests.Session()
        retry = Retry(
            total=4,
            backoff_factor=1.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "HEAD"),
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
        sess.mount("https://", adapter)
        sess.mount("http://", adapter)
        sess.headers.update({"User-Agent": "cag-open-extraction/1.0"})
        _thread_local.session = sess
    return _thread_local.session


def detect_tesseract_lang(requested: str) -> tuple[bool, str]:
    """Verify Tesseract binary and requested language pack(s) with safe fallback."""
    if pytesseract is None:
        return False, ""
    if not shutil.which("tesseract"):
        # Check common Windows install path
        win_path = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if win_path.exists():
            pytesseract.pytesseract.tesseract_cmd = str(win_path)
        else:
            return False, ""
    try:
        available = set(pytesseract.get_languages(config=""))
    except Exception:
        return False, ""
    parts = [p.strip() for p in requested.split("+") if p.strip()]
    usable = [p for p in parts if p in available]
    if not usable:
        usable = ["eng"] if "eng" in available else (sorted(available)[:1] if available else [])
    return bool(usable), "+".join(usable)


def load_excel_rows(
    excel_path: Path,
    published_only: bool = False,
    category_filter: str = "",
) -> list[dict]:
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb["Reports_S3_Metadata"] if "Reports_S3_Metadata" in wb.sheetnames else wb[wb.sheetnames[0]]
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows_iter)]
    col = {name: i for i, name in enumerate(header)}

    required = ["s3_key", "title", "category", "website_ids", "office_name", "website_url", "status", "language"]
    missing = [c for c in required if c not in col]
    if missing:
        wb.close()
        raise ValueError(f"Excel is missing required column(s): {missing}")

    docs = []
    cat_filter_low = category_filter.strip().lower()
    for r in rows_iter:
        s3_key = str(r[col["s3_key"]] or "").strip()
        if not s3_key:
            continue
        raw_status = r[col["status"]]
        status = int(raw_status) if raw_status not in (None, "") else 0
        if published_only and status != 1:
            continue
        category = str(r[col["category"]] or "").strip()
        if cat_filter_low and category.lower() != cat_filter_low:
            continue

        s3_uri = str(r[col["s3_uri"]] or "").strip() if "s3_uri" in col else ""
        bucket = DEFAULT_BUCKET
        if s3_uri.startswith("s3://"):
            bucket = s3_uri[5:].split("/", 1)[0].strip() or DEFAULT_BUCKET

        raw_year = r[col["year"]] if "year" in col else None
        year = None
        if isinstance(raw_year, int) and not isinstance(raw_year, bool):
            year = raw_year
        elif isinstance(raw_year, str) and raw_year.strip().isdigit():
            year = int(raw_year.strip())

        docs.append({
            "bucket": bucket,
            "s3_key": s3_key,
            "doc_id": compute_doc_id(bucket, s3_key),
            "title": str(r[col["title"]] or "").strip(),
            "category": category or "Audit Report",
            "year": year,
            "website_ids": parse_json_list(r[col["website_ids"]], cast=int),
            "office_name": parse_json_list(r[col["office_name"]], cast=str),
            "website_url": parse_json_list(r[col["website_url"]], cast=str),
            "status": status,
            "language": str(r[col["language"]] or "").strip().lower() or "en",
        })
    wb.close()
    return docs


def download_pdf(url: str, dest: Path, timeout: int = 120) -> int:
    sess = get_http_session()
    with sess.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        size = 0
        with dest.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    size += len(chunk)
    return size


def extract_pdf_pages(
    pdf_path: Path,
    meta: dict,
    *,
    use_ocr: bool,
    ocr_lang: str,
    ocr_min_chars: int,
    ocr_dpi: int,
    max_pages: int,
) -> tuple[list[dict], int, int]:
    """Return (page_docs, total_pdf_pages, ocr_page_count)."""
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    limit = min(total_pages, max_pages) if max_pages > 0 else total_pages
    page_docs = []
    ocr_pages = 0

    try:
        for i in range(limit):
            page = doc[i]
            text = (page.get_text("text") or "").strip()
            used_ocr = False
            if use_ocr and len(text) < ocr_min_chars:
                try:
                    pix = page.get_pixmap(dpi=ocr_dpi, colorspace=fitz.csGRAY)
                    img = Image.frombytes("L", [pix.width, pix.height], pix.samples)
                    ocr_text = (pytesseract.image_to_string(img, lang=ocr_lang) or "").strip()
                    if len(ocr_text) > len(text):
                        text = ocr_text
                        used_ocr = True
                        ocr_pages += 1
                except Exception:
                    # Keep native text if OCR fails on a single corrupt page
                    pass

            if not text:
                continue

            page_no = i + 1
            rec = {
                "doc_id": meta["doc_id"],
                "s3_key": meta["s3_key"],
                "title": meta["title"] or meta["s3_key"].rsplit("/", 1)[-1],
                "category": meta["category"],
                "page_no": page_no,
                "page_count": total_pages,
                "ocr": used_ocr,
                "body": text,
                "website_ids": meta["website_ids"],
                "status": meta["status"],
                "language": meta["language"],
                "office_name": meta["office_name"],
                "website_url": meta["website_url"],
            }
            if meta["year"] is not None:
                rec["year"] = meta["year"]
            page_docs.append(rec)
    finally:
        doc.close()

    return page_docs, total_pages, ocr_pages


class NdjsonChunkWriter:
    """Thread-safe rotating OpenSearch _bulk NDJSON writer."""

    def __init__(self, ndjson_dir: Path, index_name: str, max_docs_per_file: int = 1000, max_mb_per_file: int = 25):
        self.ndjson_dir = ndjson_dir
        self.index_name = index_name
        self.max_docs = max_docs_per_file
        self.max_bytes = max_mb_per_file * 1024 * 1024
        self.ndjson_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(self.ndjson_dir.glob("batch_*.ndjson"))
        self.file_idx = (
            int(existing[-1].stem.split("_")[-1]) + 1 if existing else 1
        )
        self.cur_docs = 0
        self.cur_bytes = 0
        self._fh = None
        self._open_next()

    def _open_next(self) -> None:
        if self._fh:
            self._fh.close()
        path = self.ndjson_dir / f"batch_{self.file_idx:05d}.ndjson"
        self._fh = path.open("a", encoding="utf-8", newline="\n")
        self.file_idx += 1
        self.cur_docs = 0
        self.cur_bytes = 0

    def write_pages(self, pages: list[dict]) -> None:
        if not pages:
            return
        with _write_lock:
            for rec in pages:
                if self.cur_docs >= self.max_docs or self.cur_bytes >= self.max_bytes:
                    self._open_next()
                action_id = f"{rec['doc_id']}:{rec['page_no']}"
                line1 = json.dumps({"index": {"_index": self.index_name, "_id": action_id}}, separators=(",", ":")) + "\n"
                line2 = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
                self._fh.write(line1)
                self._fh.write(line2)
                self.cur_docs += 1
                self.cur_bytes += len(line1.encode("utf-8")) + len(line2.encode("utf-8"))
            self._fh.flush()

    def close(self) -> None:
        with _write_lock:
            if self._fh:
                self._fh.close()
                self._fh = None


def process_one(
    meta: dict,
    *,
    cdn_base: str,
    dl_dir: Path,
    writer: NdjsonChunkWriter,
    done_file: Path,
    keep_pdfs: bool,
    use_ocr: bool,
    ocr_lang: str,
    ocr_min_chars: int,
    ocr_dpi: int,
    max_pages: int,
    timeout: int,
) -> tuple[str, int, int, int, int]:
    """Download, extract, write NDJSON, cleanup, checkpoint. Returns (s3_key, bytes, total_pages, kept_pages, ocr_pages)."""
    url = build_download_url(cdn_base, meta["s3_key"])
    pdf_path = dl_dir / f"{meta['doc_id']}.pdf"
    try:
        nbytes = download_pdf(url, pdf_path, timeout=timeout)
        page_docs, total_pages, ocr_pages = extract_pdf_pages(
            pdf_path,
            meta,
            use_ocr=use_ocr,
            ocr_lang=ocr_lang,
            ocr_min_chars=ocr_min_chars,
            ocr_dpi=ocr_dpi,
            max_pages=max_pages,
        )
        writer.write_pages(page_docs)
        with _write_lock:
            with done_file.open("a", encoding="utf-8") as df:
                df.write(meta["s3_key"] + "\n")
        return meta["s3_key"], nbytes, total_pages, len(page_docs), ocr_pages
    finally:
        if not keep_pdfs and pdf_path.exists():
            try:
                pdf_path.unlink()
            except Exception:
                pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Download CAG PDFs from CloudFront, extract text/OCR locally, emit OpenSearch _bulk NDJSON.")
    parser.add_argument("--excel", type=Path, default=DEFAULT_EXCEL, help="Path to CAG_REMAINING_REPORTS_S3_METADATA_ONLY.xlsx")
    parser.add_argument("--cdn-base", default=DEFAULT_CDN_BASE, help="CloudFront uploads base URL")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output root directory")
    parser.add_argument("--index-name", default=DEFAULT_INDEX, help="Target OpenSearch index name inside NDJSON actions")
    parser.add_argument("--workers", type=int, default=4, help="Parallel worker threads (default: 4)")
    parser.add_argument("--limit", type=int, default=0, help="Process only N PDFs (0 = all)")
    parser.add_argument("--keys-file", type=Path, default=None, help="Optional file of s3_keys to process (one per line)")
    parser.add_argument("--offset", type=int, default=0, help="Skip first N pending PDFs")
    parser.add_argument("--published-only", action="store_true", help="Only process rows where status = 1")
    parser.add_argument("--category", default="", help="Optional exact category filter (e.g. 'Audit Report')")
    parser.add_argument("--no-ocr", action="store_true", help="Disable Tesseract OCR fallback")
    parser.add_argument("--ocr-lang", default="eng+hin", help="Tesseract language pack(s) (default: eng+hin)")
    parser.add_argument("--ocr-min-chars", type=int, default=30, help="Trigger OCR when page text length < N chars")
    parser.add_argument("--ocr-dpi", type=int, default=200, help="OCR render DPI (default: 200)")
    parser.add_argument("--max-pages", type=int, default=0, help="Optional cap on pages per PDF (0 = all)")
    parser.add_argument("--docs-per-ndjson", type=int, default=1000, help="Max page records per NDJSON chunk")
    parser.add_argument("--mb-per-ndjson", type=int, default=25, help="Max MB per NDJSON chunk")
    parser.add_argument("--keep-pdfs", action="store_true", help="Keep downloaded PDFs on disk instead of deleting after extraction")
    parser.add_argument("--timeout", type=int, default=120, help="Per-PDF download timeout seconds")
    parser.add_argument("--reset-checkpoint", action="store_true", help="Ignore previous checkpoint")
    args = parser.parse_args()

    out_dir = args.output_dir.resolve()
    dl_dir = out_dir / "downloads"
    ndjson_dir = out_dir / "ndjson"
    ckpt_dir = out_dir / "checkpoints"
    dl_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    done_file = ckpt_dir / "done_s3_keys.txt"
    fail_file = ckpt_dir / "failed.jsonl"
    if args.reset_checkpoint and done_file.exists():
        done_file.unlink()

    use_ocr = False
    ocr_lang = ""
    if not args.no_ocr:
        use_ocr, ocr_lang = detect_tesseract_lang(args.ocr_lang)
        if use_ocr:
            print(f"Tesseract OCR enabled | lang={ocr_lang} | dpi={args.ocr_dpi} | min_chars={args.ocr_min_chars}")
        else:
            print("WARNING: Tesseract OCR not found; continuing with PyMuPDF text extraction only (install Tesseract to enable OCR).")
    else:
        print("OCR disabled (--no-ocr).")

    docs = load_excel_rows(args.excel, published_only=args.published_only, category_filter=args.category)
    done_set = {line.strip() for line in done_file.read_text(encoding="utf-8").splitlines() if line.strip()} if done_file.exists() else set()
    pending = [d for d in docs if d["s3_key"] not in done_set]
    if args.keys_file:
        allowed_keys = {
            line.strip()
            for line in args.keys_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        pending = [d for d in pending if d["s3_key"] in allowed_keys]
    if args.offset > 0:
        pending = pending[args.offset :]
    if args.limit > 0:
        pending = pending[: args.limit]

    print(f"Loaded: {len(docs):,} matching PDFs | Already done: {len(done_set):,} | Pending this run: {len(pending):,}")
    print(f"CDN base: {args.cdn_base}")
    print(f"Output NDJSON dir: {ndjson_dir}")
    if not pending:
        print("Nothing pending!")
        return

    writer = NdjsonChunkWriter(ndjson_dir, args.index_name, max_docs_per_file=args.docs_per_ndjson, max_mb_per_file=args.mb_per_ndjson)
    t0 = time.time()
    ok_docs = fail_docs = total_bytes = total_kept_pages = total_ocr_pages = 0

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {
                ex.submit(
                    process_one,
                    d,
                    cdn_base=args.cdn_base,
                    dl_dir=dl_dir,
                    writer=writer,
                    done_file=done_file,
                    keep_pdfs=args.keep_pdfs,
                    use_ocr=use_ocr,
                    ocr_lang=ocr_lang,
                    ocr_min_chars=args.ocr_min_chars,
                    ocr_dpi=args.ocr_dpi,
                    max_pages=args.max_pages,
                    timeout=args.timeout,
                ): d
                for d in pending
            }
            for fut in as_completed(futs):
                d = futs[fut]
                try:
                    _, nbytes, _, kept_p, ocr_p = fut.result()
                    ok_docs += 1
                    total_bytes += nbytes
                    total_kept_pages += kept_p
                    total_ocr_pages += ocr_p
                    if ok_docs % 25 == 0 or ok_docs + fail_docs == len(pending):
                        elapsed = time.time() - t0
                        rate_docs = ok_docs / elapsed if elapsed > 0 else 0
                        eta_h = ((len(pending) - ok_docs - fail_docs) / rate_docs / 3600.0) if rate_docs > 0 else 0
                        print(
                            f"[{elapsed:7.1f}s] docs={ok_docs:,}/{len(pending):,} fail={fail_docs:,} "
                            f"| pages={total_kept_pages:,} ocr={total_ocr_pages:,} "
                            f"| dl={total_bytes/(1024**2):,.1f} MB | ETA={eta_h:.1f}h",
                            flush=True,
                        )
                except Exception as exc:
                    fail_docs += 1
                    with _write_lock:
                        with fail_file.open("a", encoding="utf-8") as ff:
                            ff.write(json.dumps({"s3_key": d["s3_key"], "doc_id": d["doc_id"], "error": str(exc)}) + "\n")
                    print(f"ERROR {d['s3_key']}: {exc}", flush=True)
    finally:
        writer.close()

    print(
        f"DONE in {time.time()-t0:.1f}s | ok={ok_docs:,} fail={fail_docs:,} "
        f"| pages_written={total_kept_pages:,} ocr_pages={total_ocr_pages:,} "
        f"| downloaded={total_bytes/(1024**3):.2f} GB"
    )
    if fail_docs > 0:
        print(f"Failed items logged to: {fail_file}")
        sys.exit(1)


if __name__ == "__main__":
    main()

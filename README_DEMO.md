# VeriKYC OCR Live Demo + Benchmark Extension

## Quick start (Windows PowerShell)
1. Install Python 3.10+ and Tesseract OCR. Follow `backend/OCR_SETUP.md` to install `eng` and `tel` traineddata for bilingual OCR.
2. Open a terminal in `backend/` and run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   py -m uvicorn app.main:app --host 127.0.0.1 --port 8081
   ```
3. Open **http://127.0.0.1:8081/demo** for the browser-based live OCR demo, or **http://127.0.0.1:8081/docs** for API docs.
4. Generate or regenerate fictional ID images from the project root:
   ```powershell
   py scripts_generate_synthetic_ids.py
   ```
5. Run `py scripts_prepare_benchmarks.py` from the project root. It creates `datasets/manifest.jsonl` and includes the bundled fictional synthetic ID records automatically. Add permitted FUNSD/SROIE data under the documented folders to evaluate those datasets too.

## Demo features
- Actual Tesseract OCR with configured language and PSM candidate selection.
- English, Telugu, or combined `eng+tel` language selection (only installed language packs are used; engine reports actual languages).
- Improved form extraction for inline and separate-line labels, plus address continuation lines.
- 2x small-document OCR preprocessing and candidate scoring that considers label coverage.
- Real OCR confidence where the engine provides it; missing confidence is never fabricated.
- Review flags for missing and low-confidence fields, plus field bounding-box metadata when matched.
- Dataset inventory and benchmark API with normalized character-edit similarity, field-level precision/recall/F1, per-dataset reporting, average latency, pages/minute, and the percentage of pages completed under three seconds.
- Reviewer corrections are written to an append-only audit trail; sensitive identity numbers are masked in standard UI/API output and audit records.
- Clean-page OCR uses a measured-confidence fast path; difficult or low-confidence pages still try alternate Tesseract page-segmentation modes.

## API
- `GET /api/ocr-demo/capabilities`
- `POST /api/ocr-demo/process` multipart: `file`, `document_type`, `language`
- `GET /api/benchmark/datasets`
- `POST /api/benchmark/run` (accepts either dataset IDs such as `synthetic_ids` or display labels such as `Synthetic IDs`)

## Honest benchmark note
FUNSD and SROIE are not included in this ZIP. The benchmark runner will only report actual records supplied in `datasets/manifest.jsonl`; it will not invent scores or claim that absent datasets were evaluated. Synthetic ID samples are fictional and prominently watermarked.

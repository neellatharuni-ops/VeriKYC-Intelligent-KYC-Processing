# VeriKYC — Document Intelligence Website

A local FastAPI + Tesseract prototype for English/Telugu OCR, structured field extraction, confidence-based review, and dataset benchmarking.

## What is included

- Browser dashboard at `http://127.0.0.1:8081/` with live OCR, dataset inventory and benchmark controls.
- Existing OCR pipeline and REST API (`/api/ocr-demo/*`, `/api/benchmark/*`).
- FUNSD adapter for form images + annotation JSON.
- SROIE adapter for image/box/entity folders, plus `prepare_sroie_hf.py` for the Hugging Face copy of ICDAR2019-SROIE.
- Three fictional synthetic ID samples.
- Bounded benchmark runs (10–200 records) so a large dataset does not lock up the browser.

## Important dataset status

This ZIP includes FUNSD training/testing images and annotations under `datasets/funsd/`, plus the supplied SROIE source package under `datasets/sroie_source/`. The supplied SROIE package is metadata-oriented and does **not** include the full receipt image/box/entity corpus required by the SROIE benchmark adapter; full SROIE image benchmarking therefore still requires the complete authorized dataset. See `datasets/README.md` and `DATASET_PACKAGE_STATUS.md` for exact contents and setup. Follow each dataset's license and usage terms.

## Windows setup

1. Install Python 3.10+ and Tesseract OCR. Install the `eng` and `tel` language data if bilingual OCR is required. See `backend/OCR_SETUP.md`.
2. Open PowerShell in this project folder and run:

   ```powershell
   py -m venv backend\.venv
   backend\.venv\Scripts\Activate.ps1
   py -m pip install -r backend\requirements.txt
   ```

3. Start the website:

   ```powershell
   cd backend
   py -m uvicorn app.main:app --host 127.0.0.1 --port 8081
   ```

4. Open `http://127.0.0.1:8081/`.

## Add the SROIE data you already downloaded

If the previous `datasets` package download is available on your computer, copy the entire folder `datasets\sroie_huggingface` from the previous project into this project's `datasets\sroie_huggingface` folder. Then, from this project root:

```powershell
py -m pip install datasets
py .\prepare_sroie_hf.py
py .\scripts_prepare_benchmarks.py
```

The converter creates `datasets\sroie\train\img`, `box`, and `entities`. The manifest builder should then report SROIE records. SROIE labels are receipt fields (`company`, `date`, `address`, `total`); `company` is kept as `merchant_name`, **not** a KYC person's full name.

Alternatively, the official RRC download requires registration: https://rrc.cvc.uab.es/?ch=13&com=downloads .

## Add FUNSD

Download FUNSD from https://guillaumejaume.github.io/FUNSD/ and extract its `training_data` and `testing_data` directories under `datasets\funsd`, retaining each split's `images` and `annotations` subfolders. Then run:

```powershell
py .\scripts_prepare_benchmarks.py
```

The builder detects FUNSD image/annotation pairs and adds the OCR text references to `datasets/manifest.jsonl`. FUNSD is a form-understanding benchmark; SROIE is a receipt benchmark. Report their results separately rather than presenting a combined score as KYC identity accuracy.

## Benchmarking

Open the dashboard and choose a dataset and sample size. The default is 25 records; the maximum per request is 200. The API also supports:

- `GET /api/benchmark/datasets`
- `POST /api/benchmark/run?limit=25&dataset=SROIE`

The score reports normalized character-level text similarity and exact match for available labelled fields. Scores depend on installed OCR languages and the local machine. A benchmark score is not a production KYC accuracy guarantee.

## Safety

Use synthetic or explicitly authorized test documents only. Do not upload real Aadhaar, PAN, passport, bank statements or other sensitive personal documents to the demo. This local prototype is not production-hardened authentication or compliance software.


## Human review workflow (added)

1. Start the application with `START_HERE.bat`.
2. Open `http://127.0.0.1:8081/review` (or use **Human Review** from the dashboard).
3. Sign in as **KYC Operations Executive** (`exec` / `DemoExec@2026`) to inspect the queue, confirm OCR values, or correct permitted fields.
4. Sign in as **Senior KYC Checker** (`checker` / `DemoChecker@2026`) to make the final Approve, Return, or Escalate decision.
5. Review fields alongside the source page. When OCR bounding boxes are available, flagged regions are outlined on the image. A missing bounding box is shown as unavailable; the UI does not invent a highlight.
6. Every field confirmation/correction requires a reason and is written to the correction/audit trail. The executive role cannot edit the protected ID-number field or make final document decisions.

These are demo credentials for local hackathon demonstration only. Replace the demo authentication before any real deployment. Human review confirms the extracted content against the supplied scan; it does not authenticate a government identity document.


## Improvement update (field extraction and benchmark metrics)

This improved build adds:

- More tolerant label matching for common identity-card/KYC variants (for example, holder/cardholder name, DOB, UID/document/card number) and OCR lines where punctuation is missing.
- True field-level exact-match precision, recall and F1. A wrong non-empty value counts as both FP and FN; a missing value counts as FN; an unlabelled extra value counts as FP.
- Per-field metrics plus pooled micro-F1 and macro-F1, separately for each dataset.
- Per-page OCR + extraction timing in benchmark responses, including average/max time and the share of measured pages under 3 seconds. This is a measured sample result on the current machine, not a guarantee for all CPUs or the complete upload pipeline.
- Additional redaction of sensitive numeric patterns from audit correction reasons and persisted processing error diagnostics.

### Run the tests

From the `backend` folder with the project virtual environment activated:

```powershell
py -m pytest -q
```

### Run and interpret benchmarks

Run `/api/benchmark/run?limit=25&dataset=synthetic_ids` (or select the dataset in the dashboard). Review `field_precision_recall_f1`, `field_macro_f1`, `per_field_metrics`, and `performance`. Use a labelled ground-truth manifest; synthetic records alone are too small to establish a general 0.85 F1 target. Add the official FUNSD and SROIE files separately and report each dataset independently. The benchmark timing measures OCR + extraction, not upload, PDF rendering, preprocessing, database writes, or reviewer actions.


## Final demo build notes (December 2026)
- Benchmark dataset filters accept both canonical IDs (`synthetic_ids`) and human-readable labels (`Synthetic IDs`).
- The bundled manifest is regenerated from `datasets/synthetic_manifest.jsonl`; the three bundled ID images are fictional test samples. FUNSD and SROIE must be downloaded separately.
- Clean-page OCR uses a PSM 6 fast path when measured confidence and text coverage are strong, and falls back to additional layouts for weaker scans.
- Benchmark output reports field-level F1, average/max milliseconds per page, pages per minute, and the under-three-second rate. These are measurements from the machine running the benchmark, not universal guarantees.
- The live OCR demo masks identity-number values and redacts sensitive number patterns in displayed OCR text.
- All reviewer corrections and decisions are recorded in the audit history.


## Final acceptance evidence

See [PS03_FINAL_ACCEPTANCE.md](PS03_FINAL_ACCEPTANCE.md) for the requirement-by-requirement implementation map, local synthetic-ID benchmark evidence, dataset limitations, and remaining acceptance gates. The report intentionally distinguishes implemented functionality from metrics that still require full labelled datasets and target-machine testing.

## PS-03 requirements and success-metric mapping

See [PS03_REQUIREMENTS_AND_METRICS.md](PS03_REQUIREMENTS_AND_METRICS.md) for the full requirement-to-code mapping, metric definitions, acceptance targets and reproducible evaluation steps. The dashboard includes the field-level F1 target (≥85%) and the percentage of benchmark pages completed under 3 seconds.

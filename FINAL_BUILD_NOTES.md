# VeriKYC – Final Prototype Build

## Changes in this ZIP
- Fixed benchmark filtering so `Synthetic IDs`, `Synthetic ID Cards`, and `synthetic_ids` resolve to the same dataset.
- Dataset inventory now counts normalized dataset names consistently.
- Improved benchmark errors for malformed manifests and missing/unsafe image paths.
- Added pages-per-minute measurement to benchmark performance output.
- Added a confidence-based OCR fast path: clean pages use the common PSM 6 pass; low-confidence or sparse scans retain alternate PSM fallbacks.
- Masked identity-number fields and redacted sensitive number patterns in the live OCR demo response.
- Fixed Official Letter ID extraction when OCR reads `ID Number.` with a period instead of a colon.
- Kept the existing review queue, source-image bounding-box overlays, field validation, reviewer correction history, and audit trail.

## Validation performed in the build environment
- Automated tests: **11 passed**.
- Bundled synthetic benchmark: **3 records evaluated**, no record errors.
- Measured field-level micro F1: **91.67%** on the bundled synthetic ID set.
- Measured average OCR latency: approximately **1.36 seconds/page** on the build machine; all 3 bundled pages completed under 3 seconds.
- The above benchmark is a small synthetic demonstration, not proof of accuracy on FUNSD, SROIE, or production identity documents. CPU performance varies by machine.

## Dataset status
- Synthetic ID images: included (fictional, watermarked samples only).
- FUNSD: not included; download separately and place under `datasets/funsd/`.
- SROIE: not included; download separately and place under `datasets/sroie/`.

## Start
Run `START_HERE.bat` from the extracted project folder. The application initializes its local SQLite database on first launch.


## Metrics and Telugu OCR update

- Benchmark responses now include an explicit straight-through processing (STP) percentage, successful and failed page counts, average/maximum page time, and pages per minute.
- Benchmark STP is reported as an **exact-match proxy**: every labelled field on a successful page must match exactly. This is not the same as production STP, which is based on approved records requiring no review or correction.
- The benchmark dashboard displays field-level precision, recall, F1 (with the 0.85 / 85% target), STP proxy, throughput, timing, and success/failure counts.
- OCR language requests are strict: `eng+tel` fails with an actionable message if either traineddata file is missing; it no longer silently runs English-only.
- `setup_telugu_ocr.ps1` installs missing English and Telugu `tessdata_fast` files on Windows. The default configured language is English for installations that have not yet installed Telugu. Set `VERIKYC_OCR_LANG=eng+tel` after setup to enable bilingual OCR.
- Validation run: backend test suite passed (12 tests).

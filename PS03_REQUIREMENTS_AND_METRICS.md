# PS-03 — Intelligent KYC Document Processing

This project is aligned to the PS-03 functional requirements and success metrics. It is a CPU-oriented prototype and must be evaluated on the target demonstration machine.

## Requirement-to-implementation mapping

| PS-03 requirement | VeriKYC implementation |
|---|---|
| Classify forms, receipts, ID-style cards and letters | `backend/app/services/classifier.py` |
| Extract name, date, ID number and address to structured fields | `backend/app/services/extractor.py`; document-specific rules preserve receipt fields such as merchant and total |
| Validate dates, ID formats, required fields and cross-field rules (including DOB later than document date) | `backend/app/services/validation.py` |
| Route uncertain fields to human review | `backend/app/services/pipeline.py` and `backend/app/routers/reviews_router.py` |
| Highlight source image region for review | OCR word bounding boxes and review UI overlays; a highlight is shown only when a real OCR box exists |
| CPU OCR and image quality handling | OpenCV preprocessing and Tesseract OCR |
| Mask sensitive values in UI/logs and benchmark diagnostics | `backend/app/services/masking.py`, serializers, audit and benchmark endpoints |
| Audit reviewer corrections | audit service and review correction endpoints |
| Skewed/blurred scans | deskew, denoise, blur scoring and quality flags in `preprocessing.py` |
| Telugu fields | Tesseract `tel` traineddata; install with `setup_telugu_ocr.ps1` and request `eng+tel` |

## Success metrics and acceptance targets

1. **Field-level F1 ≥ 0.85 (85%).** The benchmark reports precision, recall, micro-F1, macro-F1 and per-field scores. A wrong non-empty value is counted as both a false positive and false negative; missing values count as false negatives; unlabelled extra predictions count as false positives.
2. **Under 3 seconds per page on CPU.** The benchmark reports average and maximum measured OCR-plus-extraction latency, pages under 3 seconds, and the percentage under the 3-second threshold. The dashboard now exposes the under-3-second percentage directly. Treat 100% under 3 seconds as the target for the measured sample.
3. **Straight-through processing rate.** The benchmark reports an exact-match proxy: a page is straight-through only if every labelled field matches exactly. This proxy is not the production workflow STP. Production STP should be calculated as approved documents requiring no manual review or correction.
4. **Pages per minute on CPU.** Calculated from measured average page latency for the selected sample.

## Benchmark datasets

- **FUNSD:** form-understanding task; evaluate separately.
- **SROIE:** receipt OCR task; evaluate separately. The complete receipt image/box/entity corpus must be supplied locally.
- **Synthetic IDs:** fictional generated ID-card images only; no real identity documents.

Do not combine FUNSD, SROIE and synthetic-ID scores into one accuracy figure because they represent different document tasks. Always report the dataset, sample count, CPU machine, installed OCR languages and measured timing alongside a score.

## Reproducible evaluation

From `backend` with the virtual environment activated:

```powershell
py -m pytest -q
```

Start the app and use **Run a controlled OCR benchmark** on the dashboard, selecting one dataset at a time. The benchmark endpoint is:

```text
POST /api/benchmark/run?limit=25&dataset=synthetic_ids
```

Use `dataset=FUNSD` or `dataset=SROIE` for the other datasets. The benchmark is sample-specific. The bundled synthetic ID sample is a demo sanity check, not evidence of 0.85 F1 on the full FUNSD or SROIE datasets or on real bank KYC traffic.

## Privacy and demo safety

Use only fictional or explicitly authorized test data. Never use real Aadhaar, PAN, passport, bank statements or customer KYC documents in this demonstration. Masking and audit features in this prototype do not make it a certified or production-ready banking KYC system.


## Latest hardening updates

- Raw OCR text returned to the review UI is redacted before display; audit-history values and correction reasons are also masked on API output.
- Benchmark per-field diagnostics mask ID-number values while retaining the underlying exact-match metric calculation.
- Labelled synthetic IDs and labelled phone/mobile numbers are redacted in diagnostic text.
- Added a cross-field rule that flags a date of birth later than the document date.
- Automated test suite: 14 tests pass in the packaged development environment. Re-run tests on the target Windows machine before acceptance.

## Remaining dataset prerequisite

The project ZIP contains FUNSD data and synthetic IDs. It does not contain the complete SROIE receipt image/box/entity corpus; SROIE receipt benchmark readiness therefore remains conditional on obtaining the complete authorized dataset and placing it in the documented folder structure. Do not report SROIE as tested while its source image count is zero.

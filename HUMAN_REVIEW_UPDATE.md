# Human review update

- Added `/review` reviewer workspace with role-based sign-in.
- Added review queue filters and per-document detail view.
- Displays extracted fields, validation results, source page images, and available normalized OCR bounding boxes.
- Supports reasoned field confirmation/correction and refreshes the review state after saving.
- Senior Checker controls: Approve, Return to Operations, Escalate.
- Preserves API role restrictions and requires missing fields to be resolved before approval.
- Added dashboard navigation to the review workspace.

Verification:
- `tests/test_receipt_extraction.py` and `tests/test_synthetic_kyc_extraction.py`: 2 passed.
- Full end-to-end test run was attempted but was interrupted by the execution time limit; full-suite pass is not claimed.

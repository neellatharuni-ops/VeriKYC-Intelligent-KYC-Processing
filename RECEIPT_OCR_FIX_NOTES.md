# VeriKYC receipt OCR benchmark fix

## What changed
- Added dedicated `merchant_name` and `total` receipt extraction rules.
- Added conservative fallbacks for unlabeled merchant, address and total lines in receipt OCR text.
- Receipt extraction now returns the SROIE target fields: `merchant_name`, `document_date`, `address`, and `total` (alongside optional KYC-style fields).
- Added a SROIE-style receipt extraction regression test.
- Updated the benchmark manifest builder to preserve already-normalized `merchant_name` and `document_date` field keys.

## Verification performed
- `PYTHONPATH=backend pytest -q backend/tests/test_receipt_extraction.py backend/tests/test_synthetic_kyc_extraction.py`
- Result: 2 passed.
- The full test suite did not finish within the 120-second execution window, so it is not reported as passing.

## Important dataset note
This ZIP does not contain the SROIE image corpus or the prior 987-record manifest. It contains only three synthetic ID records in `datasets/manifest.jsonl`. To run the 25-sample SROIE benchmark, restore the SROIE source files under `datasets/sroie/{train,test}/{img,box,entities}` (or restore the Hugging Face saved dataset and run `py .\prepare_sroie_hf.py`), then run:

```powershell
py .\scripts_prepare_benchmarks.py
```

After the manifest reports SROIE records, start the app and run the SROIE benchmark again. Do not treat the included synthetic ID samples as SROIE results.

## Accuracy note
The changes add missing receipt-field extraction; they do not guarantee a particular accuracy percentage. Re-run the labelled SROIE benchmark and compare measured field accuracy and text similarity before reporting improvement.

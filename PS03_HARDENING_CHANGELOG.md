# PS-03 Hardening Changelog

This update hardens privacy handling and adds one additional cross-field validation rule to the existing VeriKYC prototype.

## Changes

1. Raw OCR text returned by the document-detail API is redacted before it reaches the browser.
2. Audit history masks identifier fields and redacts sensitive numbers embedded in reviewer reasons, including legacy audit rows.
3. Correction history redacts sensitive numbers in reviewer-entered correction reasons.
4. Benchmark diagnostics mask expected/predicted ID-number strings in per-field records. The benchmark's exact-match calculations are performed before masking and are not changed by display masking.
5. Diagnostic redaction covers common 12-digit identifiers, PAN-like values, labelled synthetic IDs, long numeric runs, and labelled phone/mobile numbers.
6. Cross-field date validation flags a date of birth that occurs after the document date and sends the document for review.
7. Added regression tests for the privacy and cross-field validation changes.

## Verification

Run from `backend` with the virtual environment active:

```powershell
py -m pytest -q
```

Expected result in the build environment: **14 passed**.

## Acceptance caveats

- The 14 passing tests verify the included automated tests; they do not prove 0.85 field F1 on a full production dataset.
- CPU latency must be remeasured on the target machine with the same sample and OCR language settings.
- The complete SROIE image/box/entity corpus is not included in this ZIP. The dashboard must show SROIE as unavailable until the authorized full dataset is installed.
- Telugu support depends on the local Tesseract `tel.traineddata` file. Use `eng+tel` only after `/api/ocr-demo/capabilities` reports Telugu as ready.
- This is a prototype, not a certified banking KYC or government-ID verification service. ID-format checks do not verify authenticity.

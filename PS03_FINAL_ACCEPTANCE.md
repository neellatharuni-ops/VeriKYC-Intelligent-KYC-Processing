# PS-03 Final Acceptance & Evidence Report — VeriKYC

## Scope
This report describes the current packaged prototype. It distinguishes implemented features from benchmark evidence and external dataset prerequisites. A feature is not considered performance-accepted merely because its UI exists.

## Functional requirement mapping

| Requirement | Implementation / evidence | Acceptance status |
|---|---|---|
| Classify form, receipt, ID-style card and letter | OCR-text/layout classifier in `backend/app/services/classifier.py`; four category regression tests in `backend/tests/test_ps03_classification.py` | Implemented; regression tested |
| Extract name, date, ID number and address as structured fields | Rule-driven extraction and API serializers in `backend/app/services/extractor.py` and `serializers.py` | Implemented; validate against each document dataset |
| Date format and calendar validation | `backend/app/services/validation.py` | Implemented |
| ID format validation | Document-category-specific format rules in `validation.py`; format check is not identity authenticity verification | Implemented |
| Mandatory-field validation | Category-specific mandatory field map in `validation.py` | Implemented |
| Cross-field checks | DOB later than document date and application-level cross-document consistency | Implemented |
| Low-confidence review queue | Confidence threshold, validation flags, review task creation and role-based review routes | Implemented |
| Highlight the source image region | OCR word bounding boxes are retained and overlaid in the review UI; if no real box exists the UI reports it unavailable | Implemented when OCR box exists |
| CPU processing under 3 seconds/page | Measured OCR + extraction benchmark with per-page timing | Measured on benchmark sample only; must re-run on target CPU |
| Mask sensitive numbers in UI and logs | Masking helpers, serializers, OCR demo output, audit and benchmark diagnostics | Implemented; tests included |
| Audit every reviewer correction | Append-only audit event includes reviewer, field, previous/current masked value, action and reason | Implemented; verify in live review workflow |
| Skew and blur handling | OpenCV skew estimation/deskew, denoising, adaptive threshold, blur scoring and quality flags | Implemented; test with a representative scan set |
| Telugu fields | Tesseract `tel` traineddata and Telugu extraction aliases/numeral normalization | Supported when `tel.traineddata` is installed; real Telugu accuracy still requires labelled test samples |

## Local benchmark evidence captured during this build

A fresh local run was made against the three bundled fictional synthetic ID cards using Tesseract English OCR and the field-level exact-match evaluator. Results:

- Samples: 3
- Field-level micro-F1: 91.67% (target >= 85%)
- Per-page processing times: approximately 604–837 ms in this build environment
- All three pages completed below 3 seconds
- Straight-through exact-match proxy: 2/3 pages (66.67%); the remaining page correctly contains a low-confidence ID OCR result and should be reviewed

These figures are sample-specific. The benchmark measures OCR + extraction, not upload, PDF rendering, persistence, or reviewer time. Re-run on the target Windows CPU and report the machine, language packs, dataset, sample count, and results.

## Dataset availability

- FUNSD: 199 image/annotation pairs are present in the packaged manifest. FUNSD is a form-understanding dataset; its generic entities are not equivalent to KYC name/DOB/ID/address ground truth. Report OCR/form-understanding results separately and do not misrepresent them as KYC field F1.
- Synthetic IDs: 3 fictional labelled cards are included. This is a sanity-check sample, not statistically sufficient evidence for production accuracy.
- SROIE: the complete receipt image/box/entity corpus is not included. The source repository metadata/helper package is present, but the receipt image count is zero until the authorized corpus is supplied and converted. SROIE cannot be marked benchmark-passed yet.

## Acceptance decision

The prototype implements the requested workflow and has regression coverage. The 85% F1 and <3-second targets are demonstrated only on the three bundled synthetic IDs in this environment. Full PS-03 acceptance remains conditional on: (1) full authorized SROIE corpus installation and receipt evaluation, (2) larger labelled KYC synthetic/form evaluation, (3) Telugu labelled sample evaluation, (4) low-confidence reviewer correction + audit verification on the target machine, and (5) re-measuring CPU latency on the target machine.

Never upload real Aadhaar, PAN, passport, bank statement or customer KYC records to this demo. Use fictional or explicitly authorized test data only. This prototype is not a certified banking identity-verification system.

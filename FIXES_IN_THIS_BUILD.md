# VeriKYC OCR fix build

This update preserves the `verikyc_work/` project layout. Changes: 2x OCR enlargement for small forms; candidate scoring includes label coverage; OCR word boxes are mapped back to original image coordinates; extraction supports label-only rows with values below them; improved document-date and test-ID labels; updated Windows/Telugu setup guide; added a synthetic KYC regression fixture and test.

The included test fixture is synthetic and watermarked. Run tests from `verikyc_work/backend` with `py -m pytest -q`. Telugu OCR still requires the separately installed `tel.traineddata` model.

# VeriKYC Unified Package

This package combines the two uploaded VeriKYC archives into one local application.

## What was combined
- Kept the Human Review build as the base because it contains `backend/app/static/review.html`,
  the `/review` route, and the dashboard navigation link to Human Review.
- Kept the OCR / receipt-processing pipeline and benchmark functionality included in the
  supplied builds.
- The two supplied archives contain the same core OCR/extraction service files. The second
  archive omits the Human Review page/route and removes its dashboard link, so those regressions
  were not carried into this package.

## Run
1. Extract this ZIP.
2. Install Python 3.10+ and Tesseract OCR (see `backend/OCR_SETUP.md`).
3. Double-click `START_HERE.bat`, or run it from PowerShell:
   `.\START_HERE.bat`
4. Open `http://127.0.0.1:8081/`.
5. Human Review is available at `http://127.0.0.1:8081/review`.
6. API documentation is available at `http://127.0.0.1:8081/docs`.

## Important scope note
The uploaded archives are two versions of the FastAPI VeriKYC application. Neither archive
contains the separate React/Vite source project previously described as running on port 5173
(no `package.json`, `vite.config.*`, or React `src/` tree was present). Therefore this package
unifies the two supplied VeriKYC builds (OCR/dashboard + Human Review), but it does not include
the missing separate port-5173 application's source code.

This is a local prototype, not a production identity-verification or compliance system.
Use synthetic or explicitly authorized test documents only.

# VeriKYC Bilingual OCR Demo — Quick Start

## What this demo supports
- English OCR (`eng`)
- Telugu OCR (`tel`)
- Mixed English + Telugu OCR (`eng+tel`)
- KYC application forms, identity-card samples, receipts and official-letter samples
- Field extraction with confidence values, bounding-box metadata and human-review flags

## Run on Windows
1. Install Python 3.11 or newer and Tesseract OCR 5.x.
2. Extract this ZIP to a folder you can write to.
3. Open `VeriKYC_Complete_Website` and double-click `START_HERE.bat` (or run it from PowerShell).
4. Wait for `Uvicorn running on http://127.0.0.1:8081`.
5. Open `http://127.0.0.1:8081/demo` in Chrome or Edge.
6. Choose a synthetic/non-sensitive image, select its document category and choose English, Telugu, or English + Telugu.
7. Click **Process document**. Review extracted values and flags; manually verify every field.

## Telugu language setup
If the page says Telugu traineddata is missing, run PowerShell as your normal Windows user from this project folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup_telugu_ocr.ps1
```

Restart `START_HERE.bat` after setup. The setup script installs language data in the user profile rather than writing into protected Program Files folders.

## Demo limitations and privacy
- This is a prototype for demonstration and evaluation, not a production KYC decision system.
- OCR accuracy depends on image quality, font, layout, language mix and document type. The extraction rules have bilingual label support and Telugu numeral normalization, but they do not guarantee every field will be detected.
- Low-confidence or missing values must be reviewed by a human. Do not treat OCR output as verified identity data.
- Use only synthetic or explicitly non-sensitive test documents. Never upload real Aadhaar, PAN, passport, bank, or other sensitive identity documents to a demo.
- Benchmark metrics are sample-specific and are not a production accuracy guarantee.

## API
- Live demo: `http://127.0.0.1:8081/demo`
- API docs: `http://127.0.0.1:8081/docs`

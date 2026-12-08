# VeriKYC bilingual OCR setup (English + Telugu)

This project uses the Tesseract executable plus language traineddata. `pytesseract` is only a Python wrapper; installing it does not install Tesseract or Telugu. The API reports the languages actually installed.

## Windows 10/11 (PowerShell)

1. Install the Windows Tesseract OCR application. Keep the default folder if possible: `C:\Program Files\Tesseract-OCR`.
2. From the project root, run the included setup helper in a normal (non-Administrator) PowerShell window. It stores `eng` and `tel` traineddata in `%USERPROFILE%\tessdata`, not under `Program Files`:
   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\\setup_telugu_ocr.ps1
   ```
   For a non-default installation path, use `.\\setup_telugu_ocr.ps1 -TesseractDir "D:\\Apps\\Tesseract-OCR"`. Add `-Force` only if you intentionally want to replace existing traineddata.
3. Open PowerShell and verify the executable:
   ```powershell
   & "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
   ```
4. Manual alternative: install Telugu traineddata into the `tessdata` folder:
   ```powershell
   $tess = "C:\Program Files\Tesseract-OCR"
   $data = Join-Path $tess "tessdata"
   Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata_best/raw/main/tel.traineddata" -OutFile (Join-Path $data "tel.traineddata")
   ```
   `tessdata_best` prioritizes recognition quality and may run more slowly. If you prefer the standard speed/quality trade-off, use the `tessdata` repository's `tel.traineddata` instead. Do not rename a different language file to `tel.traineddata`.
5. Confirm both languages are listed:
   ```powershell
   & "$tess\tesseract.exe" --list-langs
   ```
   The output must include `eng` and `tel`.
6. From `VeriKYC_Complete_Website\backend`, configure the executable and run the server:
   ```powershell
   $env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
   $env:VERIKYC_OCR_LANG = "eng+tel"
   py -m uvicorn app.main:app --host 127.0.0.1 --port 8081
   ```
   If port 8081 is already occupied, choose another free port such as 8082 and use that same port in the browser URL.
7. Open `http://127.0.0.1:8081/demo`. The status line should show `languages: eng, tel` and `Telugu traineddata: installed`.

### English-only setup

The default configuration is English (`eng`) so a fresh installation remains usable. After installing Telugu, set `$env:VERIKYC_OCR_LANG = "eng+tel"` for bilingual processing. If Telugu is not installed yet, keep `$env:VERIKYC_OCR_LANG = "eng"`. Selecting Telugu before the traineddata is installed cannot produce Telugu recognition. The service now rejects a requested language set if any requested traineddata is missing. It never silently downgrades `eng+tel` to English-only; choose `eng` explicitly for an English-only run.

## Ubuntu / Debian

```bash
sudo apt-get update
sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-tel
tesseract --list-langs
```

## OCR improvements in this version

- EXIF orientation correction and RGB conversion.
- 2x enlargement for smaller documents, with mild contrast and sharpness enhancement.
- Tesseract PSM 6, 4 and 11 candidate comparison; selection rewards both measured confidence and form-label coverage.
- OCR bounding boxes are converted back to the uploaded image's original pixel dimensions before normalized field boxes are calculated.
- Extraction supports labels printed on a separate line from their values (common in KYC forms), as well as inline `Label: value` patterns.
- Address continuation lines are collected until another recognized field label.

## Troubleshooting

- `Telugu traineddata: not installed`: install `tel.traineddata` in the exact `tessdata` directory used by the active Tesseract executable, then restart the backend.
- `Error opening data file ... tel.traineddata`: check `TESSERACT_CMD`, the `tessdata` directory, and `TESSDATA_PREFIX`. If necessary, set `VERIKYC_TESSDATA_DIR` to `%USERPROFILE%\tessdata` and restart the backend. VeriKYC passes this directory explicitly to Tesseract; do not set `TESSDATA_PREFIX` to your entire user profile.
- A high mean OCR confidence is not proof of correct field extraction. Missing or ambiguous values remain in the review queue. No confidence or bounding box is fabricated when Tesseract cannot map the extracted text to real OCR words.

## Safety and scope

Use synthetic or non-sensitive test documents only. Do not upload real Aadhaar, PAN, passport, or other personal identity documents to this demo. Format validation is not proof of document authenticity; human review is required for ambiguous values.

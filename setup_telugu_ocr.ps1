param(
    [string]$TesseractDir = "$env:ProgramFiles\Tesseract-OCR",
    [string]$UserTessdata = "$env:USERPROFILE\tessdata",
    [switch]$Force
)
$ErrorActionPreference = "Stop"
$tesseract = Join-Path $TesseractDir "tesseract.exe"
if (-not (Test-Path $tesseract)) {
    $cmd = Get-Command tesseract.exe -ErrorAction SilentlyContinue
    if ($cmd) { $tesseract = $cmd.Source }
    else { throw "Tesseract not found. Install Tesseract OCR, or pass -TesseractDir <install folder>." }
}

# Keep traineddata in the current user's profile; no Administrator access required.
New-Item -ItemType Directory -Path $UserTessdata -Force | Out-Null
$installedData = Join-Path (Split-Path $tesseract -Parent) "tessdata"
foreach ($lang in @("eng", "tel")) {
    $target = Join-Path $UserTessdata "$lang.traineddata"
    if ((Test-Path $target) -and -not $Force) {
        Write-Host "$lang traineddata already exists in user folder; leaving it unchanged."
        continue
    }
    $source = Join-Path $installedData "$lang.traineddata"
    if ((Test-Path $source) -and -not $Force) {
        Copy-Item $source $target -Force
        Write-Host "Copied existing $lang traineddata to user folder."
    } else {
        $url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/$lang.traineddata"
        Write-Host "Downloading $lang traineddata to user folder..."
        Invoke-WebRequest -Uri $url -OutFile $target
    }
    if ((Get-Item $target).Length -lt 100000) {
        Remove-Item $target -Force
        throw "The $lang traineddata file appears incomplete."
    }
}
Write-Host "`nInstalled Tesseract languages in user folder:"
& $tesseract --tessdata-dir $UserTessdata --list-langs
if ($LASTEXITCODE -ne 0) { throw "Tesseract could not read the user tessdata folder." }
Write-Host "`nSet these before starting VeriKYC:"
Write-Host "`$env:TESSERACT_CMD = `"$tesseract`""
Write-Host "`$env:VERIKYC_TESSDATA_DIR = `"$UserTessdata`""
Write-Host "`$env:VERIKYC_OCR_LANG = `"eng+tel`""

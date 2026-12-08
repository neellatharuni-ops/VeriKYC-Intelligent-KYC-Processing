# Included benchmark datasets

## FUNSD
The uploaded FUNSD archive is included under `funsd/` with the original
`training_data/` and `testing_data/` split structure, including images and
annotations. The project benchmark preparation script can read these files.

## SROIE (uploaded source package)
The uploaded `ICDAR2019-SROIE-main.zip` is preserved under
`sroie_source/ICDAR2019-SROIE-main/`. Inspection of that archive shows it
contains train/test metadata JSONL, auxiliary text files, and one example
image, but it does **not** contain the complete receipt image/box/entity
directories expected by this project's SROIE benchmark adapter. Therefore
the complete SROIE image benchmark is not claimed as bundled or benchmark-ready.
To run full SROIE image evaluation, obtain the complete authorized SROIE
image/box/entity data and place it under `sroie/{train,test}/{img,box,entities}/`.

## Existing samples
The three fictional samples remain in `synthetic_ids/`. No application
fields, extraction logic, validation logic, OCR logic, or UI files were
intentionally changed for this packaging update.

## Rebuild benchmark manifest
From the project root run:
`py scripts_prepare_benchmarks.py`

FUNSD and SROIE metrics should be reported separately. Follow each dataset's
license and usage terms; use only authorized data for testing.

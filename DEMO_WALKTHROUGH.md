# 3-minute hackathon demo walkthrough

1. Start VeriKYC with `run_demo.bat` (Windows) or follow `README_DEMO.md`.
2. Open `http://127.0.0.1:8000/demo` and show the OCR engine/language readiness line.
3. Upload `datasets/synthetic_ids/synthetic_id_001.png`, select **Identity Card** and **English**, then click **Process document**.
4. Show extracted name, synthetic ID number, DOB and address, plus measured confidence and review status. Expand raw response to show image dimensions and bounding-box data when matched.
5. Open `http://127.0.0.1:8000/api/benchmark/datasets` to show the honest dataset inventory.
6. Open `http://127.0.0.1:8000/docs`, run `POST /api/benchmark/run`, and show the synthetic evaluation results. Current bundled evaluation split: 3 synthetic samples; exact field accuracy is calculated from OCR predictions against the included labels.
7. Explain that FUNSD and SROIE are supported by the normalized manifest adapter but must be downloaded under their respective terms and added locally before reporting those benchmark scores.

**Demo safety:** All bundled identity-card data is fabricated and watermarked. Do not upload real identity documents.

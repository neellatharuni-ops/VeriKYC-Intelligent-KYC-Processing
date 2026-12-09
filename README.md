# VeriKYC — Intelligent KYC Document Processing & Human Review

**Bilingual OCR · Structured Data Extraction · Document Validation · Human Review**

VeriKYC is a local document-intelligence prototype designed to simplify KYC document processing for the BFSI sector. It combines English and Telugu OCR, structured field extraction, validation rules, confidence-based exception handling and human review in a unified web application.

The system processes supported document types, extracts relevant information into structured data, identifies missing or low-confidence fields and routes exceptions for human verification.

> **Project:** PS-03 — Intelligent KYC Document Processing  
> **Domain:** BFSI & FinTech  
> **Platform:** Local web application  
> **Status:** Functional prototype

---

## 1. Key Features

### Document Processing
- Supports classification of forms, receipts, ID-style cards and letters.
- Processes document images using OpenCV and Tesseract OCR.
- Supports English (`eng`), Telugu (`tel`) and bilingual (`eng+tel`) OCR.
- Includes image preprocessing, deskewing and image-quality checks.

### Intelligent Field Extraction
Extracts key information into structured JSON:

- Full name
- Date of birth
- ID number
- Address
- Document date

Includes bilingual label matching, OCR text normalization and field-level confidence information.

### Validation and Exception Handling
- Date-format validation.
- ID-format validation.
- Mandatory-field checks.
- Cross-field validation.
- Missing-field and low-confidence detection.
- Confidence-based human review routing.

### Human Review and Audit
- Role-based KYC Operations Executive and Senior KYC Checker workflows.
- Field confirmation and correction with a mandatory reason.
- Source-image inspection and OCR bounding-box highlighting when coordinates are available.
- Approve, Return and Escalate decisions.
- Audit history for reviewer corrections and decisions.

### Security and Privacy
- Masks sensitive identity-number values in the live OCR interface.
- Redacts sensitive numeric patterns from applicable audit reasons and processing diagnostics.
- Restricts protected ID-number editing through the executive review role.
- Uses fictional or authorized test documents for demonstration.

---

## 2. Application Workflow

```text
Document Upload
      |
      v
Image Preprocessing
      |
      v
Document Classification
      |
      v
Tesseract OCR (English / Telugu)
      |
      v
Structured Field Extraction
      |
      v
Field Validation & Confidence Checks
      |
      +----------------------+
      |                      |
      v                      v
Valid / Ready          Missing or Low Confidence
      |                      |
      v                      v
Processing Status       Human Review Queue
                             |
                             v
                    Executive Verification
                             |
                             v
                    Senior Checker Decision
                             |
                             v
                    Audit History & Reports
```

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| OCR Engine | Tesseract OCR |
| Image Processing | OpenCV |
| OCR Languages | English and Telugu |
| Web Interface | HTML, CSS, JavaScript |
| Database | SQLite |
| ORM | SQLAlchemy |
| Testing | Pytest |
| Benchmarking | Custom dataset adapters and evaluation metrics |

The extraction pipeline uses rule-based field extraction rather than requiring a large language model.

---

## 4. Project Structure

```text
VeriKYC/
├── backend/
│   ├── app/
│   │   ├── routers/
│   │   ├── services/
│   │   ├── static/
│   │   ├── auth.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── models.py
│   │   └── schemas.py
│   ├── tests/
│   ├── data/
│   ├── requirements.txt
│   └── OCR_SETUP.md
├── datasets/
│   ├── funsd/
│   ├── sroie_source/
│   ├── synthetic_ids/
│   ├── manifest.jsonl
│   └── README.md
├── scripts_generate_synthetic_ids.py
├── scripts_prepare_benchmarks.py
├── prepare_sroie_hf.py
├── PS03_FINAL_ACCEPTANCE.md
├── PS03_REQUIREMENTS_AND_METRICS.md
├── README.md
└── START_HERE.bat
```

---

## 5. Installation and Setup — Windows

### Prerequisites

- Windows 10 or later
- Python 3.10+
- Tesseract OCR
- English and Telugu Tesseract language data, if bilingual OCR is required

Refer to [`backend/OCR_SETUP.md`](backend/OCR_SETUP.md) for OCR installation details.

### Step 1: Create a virtual environment

Open PowerShell in the project root:

```powershell
py -m venv backend\.venv
```

### Step 2: Activate the environment

```powershell
.\backend\.venv\Scripts\Activate.ps1
```

### Step 3: Install dependencies

```powershell
py -m pip install -r backend\requirements.txt
```

### Step 4: Start the application

```powershell
cd backend
py -m uvicorn app.main:app --host 127.0.0.1 --port 8081
```

### Step 5: Open the application

| Interface | URL |
|---|---|
| Dashboard | http://127.0.0.1:8081/ |
| Human Review | http://127.0.0.1:8081/review |
| API Documentation | http://127.0.0.1:8081/docs |

The application runs locally on your machine.

---

## 6. Human Review Workflow

The review module provides two demonstration roles.

**KYC Operations Executive**
- Inspects documents in the review queue.
- Confirms extracted field values.
- Corrects permitted fields.
- Provides a reason for each correction.

**Senior KYC Checker**
- Reviews the verification outcome.
- Examines the correction and audit history.
- Makes the final Approve, Return or Escalate decision.

When OCR bounding-box coordinates are available, the corresponding image regions can be highlighted. The interface reports unavailable coordinates rather than generating artificial highlights.

Demo authentication is intended for local hackathon demonstrations only. Replace demonstration authentication before any real deployment. Do not publish reusable demo passwords in a public repository.

---

## 7. Dataset and Benchmark Support

VeriKYC includes dataset adapters and benchmark utilities for evaluating document-processing performance.

| Dataset | Purpose | Current availability |
|---|---|---|
| FUNSD | Form understanding | Training/testing images and annotations included |
| SROIE | Receipt information extraction | Source metadata and helper package included; full image corpus required separately |
| Synthetic IDs | Identity-style document extraction | Three fictional sample images included |

### FUNSD Setup

Download FUNSD from:

https://guillaumejaume.github.io/FUNSD/

Extract the training and testing directories under:

```text
datasets/funsd/
    training_data/
        images/
        annotations/
    testing_data/
        images/
        annotations/
```

Run the manifest builder:

```powershell
py .\scripts_prepare_benchmarks.py
```

### SROIE Setup

The included SROIE source package does not contain the complete receipt image, box and entity corpus required by the benchmark adapter.

The complete authorized dataset must be obtained separately.

Official dataset download:

https://rrc.cvc.uab.es/?ch=13&com=downloads

For the Hugging Face preparation workflow, refer to `prepare_sroie_hf.py` and the dataset instructions.

SROIE receipt fields such as company, date, address and total must be evaluated separately from KYC identity fields. The company name is treated as `merchant_name`, not as a person's full name.

Always follow the dataset's license and usage conditions.

---

## 8. Benchmarking and Performance

The benchmark module provides:

- Field-level precision, recall and F1.
- Per-field metrics.
- Micro-F1 and macro-F1.
- Exact-match evaluation.
- Average and maximum OCR-plus-extraction processing time.
- Pages-per-minute throughput.
- Percentage of measured pages processed within three seconds.

### Available API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/benchmark/datasets` | List available datasets |
| POST | `/api/benchmark/run` | Execute a benchmark |

Example:

```text
POST /api/benchmark/run?limit=25&dataset=synthetic_ids
```

Benchmark runs are bounded to 10–200 records per request.

### Current Recorded Results

| Metric | Recorded result |
|---|---:|
| Automated tests | 19 passed |
| Field-level micro-F1 | 91.67% |
| Average processing time | 662.31 ms/page |
| Maximum processing time | 688.23 ms/page |
| Pages under 3 seconds | 3/3 |
| Throughput | 90.59 pages/minute |
| Bilingual OCR mean confidence | 81.87% |
| Exact-match STP proxy | 66.67% |

**Evaluation context:**

- The F1 and timing results are from a small benchmark containing three synthetic ID samples.
- The field-level F1 exceeds the PS-03 target of 0.85 on this sample, but the sample is too small to establish general KYC accuracy.
- The bilingual OCR confidence is an OCR confidence measurement, not structured field-extraction accuracy.
- The 66.67% result is an exact-match proxy, not a validated production straight-through processing rate.
- The timing measures OCR and extraction, not the complete upload, preprocessing, persistence and human-review workflow.
- Results depend on the local machine and installed OCR language data.

These results are prototype measurements, not production performance guarantees.

---

## 9. Testing

Run the automated test suite from the project root:

```powershell
py -m pytest -q .\backend\tests
```

Latest recorded test execution:

```text
19 passed in 46.05s
```

The tests cover API behavior, extraction, benchmark metrics, classification, validation and privacy-related functionality.

---

## 10. Current Limitations and Future Improvements

The following areas remain important for further development:

1. **Larger evaluation datasets:** Expand labelled KYC test samples to improve confidence in the measured F1 score.
2. **Telugu field extraction:** Improve structured extraction of names, dates and ID numbers from bilingual documents.
3. **Reviewer verification:** Complete end-to-end testing of field corrections and their corresponding audit records.
4. **Image-region verification:** Test bounding-box highlighting across representative document layouts.
5. **SROIE evaluation:** Obtain the complete authorized receipt dataset and report its benchmark independently.
6. **Production readiness:** Strengthen authentication, authorization, deployment security and operational monitoring before real-world use.
7. **Additional languages:** Extend OCR support to more Indian languages.

---

## 11. Privacy and Responsible Use

VeriKYC is a local hackathon prototype and is not certified identity-verification or regulatory-compliance software.

- Use fictional, synthetic or explicitly authorized test documents only.
- Never upload real Aadhaar, PAN, passport, bank statements or customer KYC records to the demonstration environment.
- Do not treat OCR extraction or format validation as proof of document authenticity.
- Human reviewers must verify extracted information against the supplied source document.
- Replace demonstration authentication and review all security controls before any real deployment.

---

## 12. Project Documentation

Additional implementation and acceptance details are available here:

- [`PS03_FINAL_ACCEPTANCE.md`](PS03_FINAL_ACCEPTANCE.md) — Requirement-by-requirement implementation status and acceptance evidence.
- [`PS03_REQUIREMENTS_AND_METRICS.md`](PS03_REQUIREMENTS_AND_METRICS.md) — Requirements mapping, success metrics and evaluation methodology.
- [`PS03_HARDENING_CHANGELOG.md`](PS03_HARDENING_CHANGELOG.md) — Implementation hardening and change history.
- [`DATASET_PACKAGE_STATUS.md`](DATASET_PACKAGE_STATUS.md) — Dataset availability and limitations.
- [`DEMO_WALKTHROUGH.md`](DEMO_WALKTHROUGH.md) — Prototype demonstration steps.
- [`backend/OCR_SETUP.md`](backend/OCR_SETUP.md) — OCR installation and configuration.

---

## 13. Team

**VeriKYC — PS-03: Intelligent KYC Document Processing**

G. Pullaiah College of Engineering and Technology, Kurnool

**Team Lead:** Tharuni Neella

**Team Members:**
- S. Saira Banu
- S. Zubiya Afreen
- P. Spandana
- G. Keerthi
- K. Bhanu Tejaswini Reddy

---

**VeriKYC — Smarter KYC. Faster Processing. Human-Assured Decisions.**
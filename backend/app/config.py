"""Application configuration for VeriKYC backend."""
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("VERIKYC_DATA_DIR", str(BASE_DIR / "data")))
UPLOAD_DIR = Path(os.getenv("VERIKYC_UPLOAD_DIR", str(BASE_DIR / "uploads")))
DEMO_DIR = Path(os.getenv("VERIKYC_DEMO_DIR", str(BASE_DIR / "demo_files")))

for _dir in (DATA_DIR, UPLOAD_DIR, DEMO_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv(
    "VERIKYC_DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'verikyc.db').as_posix()}",
)

SECRET_KEY = os.getenv(
    "VERIKYC_SECRET_KEY",
    "verikyc-hackathon-demo-secret-key-not-for-production",
)

TESSERACT_CMD = os.getenv(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
)
OCR_LANG = os.getenv("VERIKYC_OCR_LANG", "eng")
# Optional per-user traineddata directory (avoids writing under Program Files).
TESSDATA_DIR = os.getenv("VERIKYC_TESSDATA_DIR", str(Path.home() / "tessdata"))
MAX_FILE_SIZE_MB = int(os.getenv("VERIKYC_MAX_FILE_SIZE_MB", "15"))
DEFAULT_CONFIDENCE_THRESHOLD = float(os.getenv("VERIKYC_CONFIDENCE_THRESHOLD", "75.0"))
DEFAULT_BLUR_THRESHOLD = float(os.getenv("VERIKYC_BLUR_THRESHOLD", "80.0"))

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
SUPPORTED_CATEGORIES = [
    "KYC Application Form",
    "Identity Card",
    "Receipt",
    "Official Letter",
]

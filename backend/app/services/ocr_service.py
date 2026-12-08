"""Tesseract OCR service with bounding boxes, confidence extraction, and Telugu readiness."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
import shutil
import math

import pytesseract
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

from ..config import OCR_LANG, TESSERACT_CMD, TESSDATA_DIR


@dataclass
class OCRWord:
    text: str
    confidence: Optional[float]
    x: int
    y: int
    w: int
    h: int
    line_num: int
    block_num: int
    page_number: int
    page_width: int
    page_height: int


@dataclass
class PageOCRResult:
    page_number: int
    text: str
    mean_confidence: Optional[float]
    words: List[OCRWord] = field(default_factory=list)
    engine: str = "Tesseract OCR"
    width: int = 0
    height: int = 0


def resolve_tesseract_binary() -> Optional[str]:
    """Locate the Tesseract executable cleanly without faking availability."""
    if TESSERACT_CMD and Path(TESSERACT_CMD).exists():
        return TESSERACT_CMD
    found = shutil.which("tesseract")
    if found:
        return found
    default_win = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if default_win.exists():
        return str(default_win)
    return None


def _tessdata_config() -> str:
    """Return a Windows-safe explicit tessdata path for pytesseract.

    pytesseract tokenizes its config string before launching Tesseract. Quoted
    backslash paths can be mis-tokenized on Windows, so use forward slashes and
    omit quotes when the path contains no spaces (as in the default user folder).
    """
    data_dir = Path(TESSDATA_DIR).expanduser()
    if not data_dir.is_dir():
        return ""
    normalized = data_dir.resolve().as_posix()
    if any(ch.isspace() for ch in normalized):
        # shlex-compatible quoting; forward slashes avoid Windows backslash escapes.
        normalized = "'" + normalized.replace("'", "'\''") + "'"
    return f"--tessdata-dir {normalized}"


def get_ocr_capabilities() -> Dict[str, object]:
    """Report real Tesseract binary status and installed languages (including Telugu readiness)."""
    exe = resolve_tesseract_binary()
    if not exe:
        return {
            "available": False,
            "executable": None,
            "version": None,
            "languages": [],
            "telugu_ready": False,
            "configured_lang": OCR_LANG,
            "error": "Tesseract executable not found. Install Tesseract OCR or set TESSERACT_CMD.",
        }

    pytesseract.pytesseract.tesseract_cmd = exe
    try:
        version = str(pytesseract.get_tesseract_version())
        langs = pytesseract.get_languages(config=_tessdata_config())
    except Exception as exc:
        return {
            "available": False,
            "executable": exe,
            "version": None,
            "languages": [],
            "telugu_ready": False,
            "configured_lang": OCR_LANG,
            "error": f"Tesseract failed to initialize: {exc}",
        }

    return {
        "available": True,
        "executable": exe,
        "version": version,
        "languages": langs,
        "telugu_ready": "tel" in langs,
        "configured_lang": OCR_LANG,
        "error": None,
    }


def _ocr_candidate_score(result: PageOCRResult) -> float:
    """Balance measured token confidence with useful recognized text volume."""
    word_count = len(result.words)
    if not result.text.strip() or word_count == 0 or result.mean_confidence is None:
        return 0.0
    # Confidence is the primary signal; text volume breaks ties without rewarding
    # arbitrarily long, low-quality output.
    coverage = min(1.0, math.log1p(word_count) / math.log(21))
    label_terms = ("full name", "date of birth", "test id number", "id number",
                   "residential address", "address", "application reference", "email address")
    lowered = result.text.lower()
    label_hits = sum(1 for term in label_terms if term in lowered)
    label_coverage = min(1.0, label_hits / 5.0)
    # OCR completeness matters: a high-confidence result that drops form labels
    # is less useful for key-value extraction than a similarly confident complete result.
    return result.mean_confidence * (0.72 + 0.10 * coverage + 0.18 * label_coverage)


def _run_tesseract_candidate(image: Image.Image, lang: str, psm: int,
                             page_number: int) -> PageOCRResult:
    data = pytesseract.image_to_data(
        image,
        lang=lang,
        config=f"{_tessdata_config()} --oem 3 --psm {psm}".strip(),
        output_type=pytesseract.Output.DICT,
    )
    words: List[OCRWord] = []
    confs: List[float] = []
    lines_map: Dict[tuple, List[str]] = {}

    for i, raw in enumerate(data.get("text", [])):
        raw_word = (raw or "").strip()
        if not raw_word:
            continue
        try:
            conf_val = float(data["conf"][i])
        except (TypeError, ValueError, KeyError):
            conf_val = -1.0
        real_conf = round(conf_val, 2) if conf_val >= 0 else None
        if real_conf is not None:
            confs.append(real_conf)

        block_num = int(data["block_num"][i])
        par_num = int(data["par_num"][i])
        line_num = int(data["line_num"][i])
        words.append(OCRWord(
            text=raw_word,
            confidence=real_conf,
            x=int(data["left"][i]), y=int(data["top"][i]),
            w=int(data["width"][i]), h=int(data["height"][i]),
            line_num=line_num, block_num=block_num,
            page_number=page_number, page_width=image.width,
            page_height=image.height,
        ))
        lines_map.setdefault((block_num, par_num, line_num), []).append(raw_word)

    text = "\n".join(" ".join(tokens) for tokens in lines_map.values()).strip()
    mean_conf = round(sum(confs) / len(confs), 2) if confs else None
    return PageOCRResult(
        page_number=page_number, text=text, mean_confidence=mean_conf,
        words=words, engine=f"Tesseract OCR ({lang}, PSM {psm})",
        width=image.width, height=image.height,
    )


def run_ocr_on_image(
    image_path: Path,
    *,
    page_number: int = 1,
    lang: Optional[str] = None,
) -> PageOCRResult:
    """Try complementary Tesseract layouts and select by measured confidence + text.

    English and Telugu can be requested together with ``eng+tel``. Missing trained
    data is not silently represented as bilingual support: installed languages are
    checked and the actual language used is recorded in the engine field.
    """
    exe = resolve_tesseract_binary()
    if not exe:
        raise RuntimeError(
            "OCR Engine Unavailable: Tesseract binary was not found on this host. "
            "Configure TESSERACT_CMD or install Tesseract OCR."
        )
    pytesseract.pytesseract.tesseract_cmd = exe

    requested_lang = lang or OCR_LANG or "eng"
    try:
        installed_langs = set(pytesseract.get_languages(config=_tessdata_config()))
    except Exception as exc:
        raise RuntimeError(f"Unable to list installed Tesseract languages: {exc}") from exc

    requested_parts = [part.strip() for part in requested_lang.split("+") if part.strip()]
    if not requested_parts:
        raise RuntimeError("No OCR language was requested. Choose eng, tel, or eng+tel.")
    missing_parts = [part for part in requested_parts if part not in installed_langs]
    if missing_parts:
        raise RuntimeError(
            f"Requested OCR language(s) not installed: {', '.join(missing_parts)}. "
            f"Installed languages: {', '.join(sorted(installed_langs)) or 'none'}. "
            "Run setup_telugu_ocr.ps1 to install English and Telugu traineddata, "
            "or choose a language that is installed."
        )
    effective_lang = "+".join(requested_parts)

    with Image.open(str(image_path)) as source:
        # Respect camera orientation and keep the original dimensions for normalized bboxes.
        original = ImageOps.exif_transpose(source).convert("RGB")
        original.load()
    original_size = original.size
    # Small form labels are often lost at native resolution. Upscale 2x and apply
    # mild contrast/sharpness; avoid aggressive thresholding that damages Telugu glyphs.
    scale = 2.0 if max(original.size) < 2400 else 1.0
    img = original.resize((round(original.width * scale), round(original.height * scale)), Image.Resampling.LANCZOS)
    img = ImageEnhance.Contrast(img).enhance(1.12)
    img = ImageEnhance.Sharpness(img).enhance(1.15)

    candidates: List[PageOCRResult] = []
    errors: List[str] = []
    for psm in (6, 4, 11):
        try:
            candidate = _run_tesseract_candidate(img, effective_lang, psm, page_number)
            # Tesseract boxes are from the enlarged working image. Convert them back
            # to original-image pixels so the review UI can overlay them correctly.
            if scale != 1.0:
                for word in candidate.words:
                    word.x = round(word.x / scale); word.y = round(word.y / scale)
                    word.w = max(1, round(word.w / scale)); word.h = max(1, round(word.h / scale))
                    word.page_width, word.page_height = original_size
                candidate.width, candidate.height = original_size
            candidates.append(candidate)
            # Fast path for clean pages: PSM 6 is the common form/card layout.
            # Avoid two extra Tesseract subprocesses when its measured output is
            # already strong; retain fallback layouts for blurred, sparse, or
            # low-confidence scans. This keeps the common CPU path responsive.
            if (psm == 6 and candidate.text.strip() and len(candidate.words) >= 8
                    and candidate.mean_confidence is not None
                    and candidate.mean_confidence >= 80.0):
                break
        except Exception as exc:
            errors.append(f"PSM {psm}: {exc}")

    if not candidates:
        raise RuntimeError("Tesseract OCR failed for all page segmentation modes. " + "; ".join(errors))

    best = max(candidates, key=_ocr_candidate_score)
    return best

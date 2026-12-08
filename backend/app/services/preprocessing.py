"""Image and PDF preprocessing service using PyMuPDF, OpenCV, and Pillow."""
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple
import math

import cv2
import pymupdf
import numpy as np
from PIL import Image


@dataclass
class PreprocessedPageResult:
    page_number: int
    original_image_path: str
    preprocessed_image_path: str
    width: int
    height: int
    blur_score: float
    is_blurry: bool
    quality_status: str
    skew_angle: float
    embedded_pdf_text: str = ""


def _compute_blur_score(gray: np.ndarray) -> float:
    """Laplacian variance as an objective sharpness/blur metric."""
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    return float(lap.var())


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle in degrees using minAreaRect on inverted binary text."""
    try:
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 100:
            return 0.0
        # Subsample for speed on CPU
        if len(coords) > 25000:
            step = max(1, len(coords) // 25000)
            coords = coords[::step]
        rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
        angle = rect[-1]
        if angle < -45:
            angle = 90 + angle
        elif angle > 45:
            angle = angle - 90
        # Only report small plausible document skews
        if abs(angle) > 15.0 or abs(angle) < 0.4:
            return 0.0
        return round(float(angle), 2)
    except Exception:
        return 0.0


def _rotate_image(image: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.4:
        return image
    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos = abs(matrix[0, 0])
    sin = abs(matrix[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))
    matrix[0, 2] += (new_w / 2) - center[0]
    matrix[1, 2] += (new_h / 2) - center[1]
    return cv2.warpAffine(
        image,
        matrix,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def preprocess_image_array(
    bgr_image: np.ndarray,
    *,
    original_out: Path,
    preprocessed_out: Path,
    page_number: int,
    blur_threshold: float = 80.0,
    embedded_pdf_text: str = "",
) -> PreprocessedPageResult:
    """Run grayscale, denoising, deskewing, thresholding, and quality checks on an image."""
    if bgr_image is None or bgr_image.size == 0:
        raise ValueError("Unreadable or empty image data.")

    # Save clean PNG of the original page for UI preview
    cv2.imwrite(str(original_out), bgr_image)

    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    blur_score = round(_compute_blur_score(gray), 2)
    is_blurry = blur_score < blur_threshold

    if blur_score < blur_threshold * 0.6:
        quality_status = "poor"
    elif blur_score < blur_threshold:
        quality_status = "fair"
    else:
        quality_status = "good"

    # Upscale small scans slightly to help Tesseract accuracy on CPU
    h, w = gray.shape[:2]
    if max(h, w) < 1100:
        scale = min(2.0, 1400.0 / max(h, w))
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    skew_angle = _estimate_skew_angle(gray)
    deskewed = _rotate_image(gray, skew_angle)

    # Mild noise reduction + adaptive thresholding for crisp OCR contrast
    denoised = cv2.fastNlMeansDenoising(deskewed, None, h=8, templateWindowSize=7, searchWindowSize=21)
    thresh = cv2.adaptiveThreshold(
        denoised,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    cv2.imwrite(str(preprocessed_out), thresh)

    orig_h, orig_w = bgr_image.shape[:2]
    return PreprocessedPageResult(
        page_number=page_number,
        original_image_path=str(original_out),
        preprocessed_image_path=str(preprocessed_out),
        width=int(orig_w),
        height=int(orig_h),
        blur_score=blur_score,
        is_blurry=is_blurry,
        quality_status=quality_status,
        skew_angle=skew_angle,
        embedded_pdf_text=embedded_pdf_text,
    )


def preprocess_document(
    file_path: Path,
    file_type: str,
    pages_dir: Path,
    blur_threshold: float = 80.0,
) -> List[PreprocessedPageResult]:
    """Convert PDF or image file into preprocessed page images with quality metrics."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    ext = file_type.lower().lstrip(".")
    results: List[PreprocessedPageResult] = []

    if ext == "pdf":
        try:
            pdf_doc = pymupdf.open(str(file_path))
        except Exception as exc:
            raise ValueError(f"Corrupted or unreadable PDF file: {exc}") from exc

        if pdf_doc.page_count == 0:
            pdf_doc.close()
            raise ValueError("PDF document contains zero pages.")

        try:
            for idx in range(pdf_doc.page_count):
                page = pdf_doc.load_page(idx)
                page_num = idx + 1
                embedded_text = (page.get_text("text") or "").strip()
                # Render at 200 DPI for clear OCR + fast CPU performance
                pix = page.get_pixmap(dpi=200, alpha=False)
                img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                if pix.n == 3:
                    bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                elif pix.n == 4:
                    bgr = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
                else:
                    bgr = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

                orig_out = pages_dir / f"page_{page_num}_orig.png"
                prep_out = pages_dir / f"page_{page_num}_prep.png"
                results.append(
                    preprocess_image_array(
                        bgr,
                        original_out=orig_out,
                        preprocessed_out=prep_out,
                        page_number=page_num,
                        blur_threshold=blur_threshold,
                        embedded_pdf_text=embedded_text,
                    )
                )
        finally:
            pdf_doc.close()
        return results

    # Image formats: jpg, jpeg, png
    try:
        with Image.open(str(file_path)) as pil_img:
            pil_img.verify()
        with Image.open(str(file_path)) as pil_img:
            rgb_img = pil_img.convert("RGB")
            bgr = cv2.cvtColor(np.array(rgb_img), cv2.COLOR_RGB2BGR)
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable image file: {exc}") from exc

    orig_out = pages_dir / "page_1_orig.png"
    prep_out = pages_dir / "page_1_prep.png"
    results.append(
        preprocess_image_array(
            bgr,
            original_out=orig_out,
            preprocessed_out=prep_out,
            page_number=1,
            blur_threshold=blur_threshold,
        )
    )
    return results

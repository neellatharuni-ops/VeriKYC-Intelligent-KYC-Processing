from pathlib import Path
import time
from fastapi import APIRouter, HTTPException, Query
from ..config import PROJECT_ROOT
from ..services.benchmark_service import load_manifest, score_record, aggregate
from ..services.ocr_service import run_ocr_on_image
from ..services.extractor import extract_fields_from_pages
from ..services.masking import mask_field_value

router = APIRouter(prefix="/api/benchmark", tags=["OCR Benchmark"])

def _benchmark_stp_count(rows: list[dict]) -> int:
    """Count successful pages whose every evaluated field is an exact match."""
    return sum(
        1 for row in rows
        if row.get("field_checks")
        and all(check.get("exact_match") for check in row.get("field_checks", []))
    )


def _dataset_key(value: str | None) -> str:
    """Normalize UI labels and manifest identifiers to a stable dataset key."""
    import re
    key = re.sub(r"[\s_-]+", "", (value or "").strip().casefold())
    aliases = {
        "funsd": "funsd",
        "sroie": "sroie",
        "syntheticids": "syntheticids",
        "syntheticidcards": "syntheticids",
        "teamgeneratedsyntheticids": "syntheticids",
    }
    return aliases.get(key, key)

@router.get("/datasets")
def dataset_status():
    root = PROJECT_ROOT / "datasets"
    manifest = root / "manifest.jsonl"
    counts = {"FUNSD": 0, "SROIE": 0, "synthetic_ids": 0}
    if manifest.exists():
        try:
            for row in load_manifest(manifest):
                name = _dataset_key(row.get("dataset", "unknown"))
                canonical = {"funsd": "FUNSD", "sroie": "SROIE", "syntheticids": "synthetic_ids"}.get(name)
                if canonical in counts:
                    counts[canonical] += 1
        except Exception:
            pass
    funsd_files = list((root / "funsd").rglob("*.json")) if (root / "funsd").exists() else []
    sroie_images = []
    if (root / "sroie").exists():
        for folder in (root / "sroie").rglob("img"):
            if folder.is_dir():
                sroie_images.extend(p for p in folder.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    synthetic_images = list((root / "synthetic_ids").glob("*.png")) if (root / "synthetic_ids").exists() else []
    return {
        "datasets": [
            {"name": "FUNSD", "type": "forms", "available": bool(funsd_files), "manifest_records": counts["FUNSD"], "source_files": len(funsd_files), "path": "datasets/funsd"},
            {"name": "SROIE", "type": "receipts", "available": bool(sroie_images), "manifest_records": counts["SROIE"], "source_files": len(sroie_images), "path": "datasets/sroie"},
            {"name": "Synthetic ID cards", "type": "identity cards", "available": bool(synthetic_images), "manifest_records": counts["synthetic_ids"], "source_files": len(synthetic_images), "path": "datasets/synthetic_ids"},
        ],
        "manifest_total": sum(counts.values()),
        "manifest_path": "datasets/manifest.jsonl",
        "note": "FUNSD testing/training images and annotations are bundled; synthetic ID samples are bundled. The complete SROIE receipt image/box/entity corpus is not bundled and must be added locally. Results are reported separately.",
    }

@router.post("/run")
def run_benchmark(limit: int = Query(25, ge=1, le=200), dataset: str | None = Query(None)):
    manifest=PROJECT_ROOT/'datasets'/'manifest.jsonl'
    if not manifest.exists():
        raise HTTPException(404,"No datasets/manifest.jsonl found. Add benchmark records as described in datasets/README.md.")
    try:
        rows = load_manifest(manifest)
    except (OSError, ValueError) as exc:
        raise HTTPException(500, f"Unable to read benchmark manifest: {exc}") from exc
    results=[]
    if dataset:
        requested_key = _dataset_key(dataset)
        rows = [row for row in rows if _dataset_key(row.get("dataset", "")) == requested_key]
    total_matching = len(rows)
    rows = rows[:limit]
    if not rows:
        raise HTTPException(400,"The benchmark manifest is empty. Run scripts_prepare_benchmarks.py after adding dataset files.")
    for row in rows:
        image_value = row.get("image")
        if not image_value:
            results.append({"image": None, "dataset": row.get("dataset", "unknown"), "error": "Manifest row is missing the image path."})
            continue
        image = (PROJECT_ROOT / image_value).resolve()
        if not image.is_file() or PROJECT_ROOT.resolve() not in image.parents:
            results.append({"image": str(image_value), "dataset": row.get("dataset", "unknown"), "error": "Image file is missing or its path is outside the project folder."})
            continue
        try:
            started = time.perf_counter()
            page=run_ocr_on_image(image, lang=row.get('language','eng'))
            fields=extract_fields_from_pages(row.get('document_type','KYC Application Form'),[page])
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            pred={k:v.value for k,v in fields.items()}
            score=score_record(row,page.text,pred)
            results.append({"image":row['image'],"dataset":row.get('dataset','unknown'),
                            "processing_time_ms":elapsed_ms,"under_3_seconds":elapsed_ms < 3000,**score})
        except Exception as exc:
            results.append({"image":row.get('image'),"dataset":row.get('dataset','unknown'),"error":str(exc)})
    good=[r for r in results if 'error' not in r]
    # Keep benchmark calculations exact-match based, but never expose raw identifiers
    # in the dashboard's JSON diagnostics or per-record result table.
    for row in good:
        for check in row.get("field_checks", []):
            if check.get("field") == "id_number":
                check["expected"] = mask_field_value("id_number", check.get("expected"))
                check["predicted"] = mask_field_value("id_number", check.get("predicted"))
    groups={}
    for name in sorted(set(r['dataset'] for r in good)):
        groups[name]=aggregate([r for r in good if r['dataset']==name])
    timings=[r["processing_time_ms"] for r in good if "processing_time_ms" in r]
    # Benchmark STP proxy: a page is straight-through only when every labelled
    # field is an exact match and there are no unlabelled non-empty predictions.
    # This is deliberately distinguished from the production workflow's approval STP.
    stp_pages = _benchmark_stp_count(good)
    failed_pages = len(results) - len(good)
    return {"overall":aggregate(good),"by_dataset":groups,"errors":[r for r in results if 'error' in r],
            "evaluated_records":len(results),"matching_manifest_records":total_matching,"limit":limit,
            "performance":{"pages_measured":len(timings),"successful_pages":len(good),
                           "failed_pages":failed_pages,
                           "straight_through_pages":stp_pages,
                           "straight_through_processing_rate_percent":round(100*stp_pages/len(good),2) if good else None,
                           "average_ms_per_page":round(sum(timings)/len(timings),2) if timings else None,
                           "max_ms_per_page":max(timings) if timings else None,
                           "pages_per_minute":round(60000 / (sum(timings) / len(timings)), 2) if timings and sum(timings) > 0 else None,
                           "pages_under_3_seconds":sum(1 for t in timings if t < 3000),
                           "under_3_seconds_rate_percent":round(100*sum(1 for t in timings if t < 3000)/len(timings),2) if timings else None,
                           "stp_definition":"Exact-match benchmark proxy: every labelled field on a successful page must match exactly. Production STP is measured separately from approved documents requiring no review/correction.",
                           "note":"Measured on this host for this run; not a universal CPU guarantee."},
            "note":"This run evaluates only the requested bounded sample. FUNSD, SROIE and synthetic IDs are distinct task categories; do not combine their scores as a single KYC accuracy figure."}

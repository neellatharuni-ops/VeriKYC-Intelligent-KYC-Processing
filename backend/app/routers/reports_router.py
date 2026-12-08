"""Reports & Analytics endpoints calculated from real SQLite data."""
import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import User
from ..services.metrics_service import (
    get_activity_series,
    get_summary_metrics,
    get_validation_analytics,
)

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/summary")
def reports_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_demo: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_summary_metrics(
        db,
        start_date=start_date,
        end_date=end_date,
        include_demo=include_demo,
    )


@router.get("/activity")
def reports_activity(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_activity_series(db, start_date=start_date, end_date=end_date)


@router.get("/validation")
def reports_validation(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_validation_analytics(db, start_date=start_date, end_date=end_date)


@router.get("/export/csv")
def export_report_csv(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    summary = get_summary_metrics(db, start_date=start_date, end_date=end_date)
    activity = get_activity_series(db, start_date=start_date, end_date=end_date)
    val = get_validation_analytics(db, start_date=start_date, end_date=end_date)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["VeriKYC Analytics Summary Report"])
    writer.writerow(["Metric", "Value"])
    writer.writerow(["Total Documents Processed", summary["total_documents"]])
    writer.writerow(["Successfully Approved", summary["approved_count"]])
    writer.writerow(["Pending Human Review", summary["pending_review_count"]])
    writer.writerow(["Incomplete Documents", summary["incomplete_count"]])
    writer.writerow(["Processing Failed", summary["failed_count"]])
    writer.writerow(["Average Processing Time (ms)", summary["avg_processing_time_ms"]])
    writer.writerow(["Straight-Through Processing Rate (%)", summary["stp_rate_percent"]])
    writer.writerow(["Pages Per Minute", summary["pages_per_minute"]])
    writer.writerow(["Average Review Time (min)", summary["avg_review_time_minutes"]])
    writer.writerow(["Average OCR Confidence (%)", summary["ocr_performance"]["avg_ocr_confidence"] or "Unavailable"])
    writer.writerow([])
    writer.writerow(["Document Classification Distribution"])
    writer.writerow(["Category", "Count"])
    for item in activity["classification_distribution"]:
        writer.writerow([item["category"], item["count"]])
    writer.writerow([])
    writer.writerow(["Most Frequently Flagged Fields"])
    writer.writerow(["Field", "Flagged Count"])
    for item in val["flagged_fields"]:
        writer.writerow([item["field"], item["count"]])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="verikyc_analytics_report.csv"'},
    )

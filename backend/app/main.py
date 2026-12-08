"""FastAPI application entry point for VeriKYC."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .auth import seed_demo_users
from .database import Base, SessionLocal, engine, ensure_schema_migrations
from .routers import (
    audit_router,
    auth_router,
    demo_router,
    documents_router,
    reports_router,
    reviews_router,
    settings_router,
    benchmark_router,
    ocr_demo_router,
)
from .services.ocr_service import get_ocr_capabilities


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        seed_demo_users(db)
        settings_router.seed_default_settings(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="VeriKYC – Intelligent KYC Document Processing Platform",
    description="Extract. Validate. Review. Trust. (PS-03 BFSI Prototype)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(documents_router.router)
app.include_router(reviews_router.router)
app.include_router(audit_router.router)
app.include_router(reports_router.router)
app.include_router(settings_router.router)
app.include_router(demo_router.router)
app.include_router(benchmark_router.router)
app.include_router(ocr_demo_router.router)


@app.get("/review", include_in_schema=False)
def review_page():
    return FileResponse(__import__("pathlib").Path(__file__).resolve().parent / "static" / "review.html")


@app.get("/", include_in_schema=False)
def home_page():
    return FileResponse(__import__("pathlib").Path(__file__).resolve().parent / "static" / "dashboard.html")


@app.get("/api/health", tags=["System"])
def health_check():
    db_ok = False
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db_ok = True
        db.close()
    except Exception:
        db_ok = False

    ocr_caps = get_ocr_capabilities()
    return {
        "status": "healthy" if (db_ok and ocr_caps["available"]) else "degraded",
        "service": "VeriKYC API",
        "database_connected": db_ok,
        "ocr": ocr_caps,
    }

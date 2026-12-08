"""Comprehensive backend end-to-end tests for VeriKYC."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile

import pymupdf
from PIL import Image, ImageDraw, ImageFont
import pytest
from fastapi.testclient import TestClient

# Configure isolated temp dirs BEFORE importing app
TEST_TMP = Path(tempfile.mkdtemp(prefix="verikyc_test_"))
os.environ["VERIKYC_DATA_DIR"] = str(TEST_TMP / "data")
os.environ["VERIKYC_UPLOAD_DIR"] = str(TEST_TMP / "uploads")
os.environ["VERIKYC_DEMO_DIR"] = str(TEST_TMP / "demo")
os.environ["VERIKYC_DATABASE_URL"] = f"sqlite:///{(TEST_TMP / 'data' / 'test.db').as_posix()}"

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (1100, 720), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    lines = [
        "NATIONAL IDENTITY CARD",
        "Full Name: Rohan Kulkarni",
        "Date of Birth: 14-09-1996",
        "ID Number: 6123-8841-9012",
        "Address: 19 Park Avenue, Pune, Maharashtra 411001",
    ]
    y = 60
    for ln in lines:
        draw.text((50, y), ln, fill=(0, 0, 0), font=font)
        y += 90
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_sample_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    text = (
        "CUSTOMER KYC APPLICATION FORM\n\n"
        "Full Name: Sneha Patel\n"
        "Date of Birth: 22-04-1994\n"
        "Application Date: 01-12-2026\n"
        "ID Number: KYC-778812\n"
        "Permanent Address: 42 Satellite Road, Ahmedabad, Gujarat 380015\n"
        "Declaration: I confirm the above particulars are accurate.\n"
    )
    page.insert_text((50, 80), text, fontsize=14)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_health_and_ocr_ready(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["database_connected"] is True
    assert body["ocr"]["available"] is True


def test_auth_and_rbac(client: TestClient):
    # Invalid login
    bad = client.post("/api/auth/login", json={"identifier": "exec", "password": "wrong"})
    assert bad.status_code == 401

    exec_res = client.post("/api/auth/demo-login", json={"role": "kyc_executive"})
    assert exec_res.status_code == 200
    exec_token = exec_res.json()["access_token"]

    chk_res = client.post("/api/auth/demo-login", json={"role": "senior_checker"})
    assert chk_res.status_code == 200
    chk_token = chk_res.json()["access_token"]

    # Executive cannot update critical settings
    s_res = client.put(
        "/api/settings",
        json={"settings": {"confidence_threshold": "60.0"}},
        headers={"Authorization": f"Bearer {exec_token}"},
    )
    assert s_res.status_code == 403

    # Senior checker can read and update settings
    g_res = client.get("/api/settings", headers={"Authorization": f"Bearer {chk_token}"})
    assert g_res.status_code == 200
    assert g_res.json()["can_edit_critical"] is True


def test_full_end_to_end_workflow(client: TestClient):
    exec_token = client.post("/api/auth/demo-login", json={"role": "kyc_executive"}).json()["access_token"]
    chk_token = client.post("/api/auth/demo-login", json={"role": "senior_checker"}).json()["access_token"]
    exec_hdr = {"Authorization": f"Bearer {exec_token}"}
    chk_hdr = {"Authorization": f"Bearer {chk_token}"}

    # 1. Load 5 synthetic demo cases
    demo_res = client.post("/api/demo/load", headers=exec_hdr)
    assert demo_res.status_code == 200
    assert len(demo_res.json()["document_ids"]) == 6

    # 2. Reject unsupported and empty files cleanly
    bad_ext = client.post(
        "/api/documents/upload",
        files={"files": ("malware.exe", b"abc", "application/octet-stream")},
        headers=exec_hdr,
    )
    assert bad_ext.status_code == 400

    empty_pdf = client.post(
        "/api/documents/upload",
        files={"files": ("empty.pdf", b"", "application/pdf")},
        headers=exec_hdr,
    )
    assert empty_pdf.status_code == 400

    # 3. Upload & process real synthetic PNG + PDF
    png_bytes = _make_sample_png()
    pdf_bytes = _make_sample_pdf()
    up_res = client.post(
        "/api/documents/upload",
        files=[
            ("files", ("rohan_id_card.png", png_bytes, "image/png")),
            ("files", ("sneha_kyc_form.pdf", pdf_bytes, "application/pdf")),
        ],
        headers=exec_hdr,
    )
    assert up_res.status_code == 200
    uploaded = up_res.json()["uploaded"]
    assert len(uploaded) == 2

    png_doc_id = uploaded[0]["document_id"]
    pdf_doc_id = uploaded[1]["document_id"]

    proc_png = client.post(f"/api/documents/{png_doc_id}/process", headers=exec_hdr)
    assert proc_png.status_code == 200
    png_detail = proc_png.json()
    assert png_detail["document_type"] == "Identity Card"
    fields_by_name = {f["field_name"]: f for f in png_detail["fields"]}
    assert "Rohan" in (fields_by_name["full_name"]["current_value"] or "")
    # ID number must be masked by default
    assert fields_by_name["id_number"]["is_masked"] is True
    assert fields_by_name["id_number"]["display_value"].endswith("9012")
    assert fields_by_name["id_number"]["display_value"].startswith("XXXX")

    proc_pdf = client.post(f"/api/documents/{pdf_doc_id}/process", headers=exec_hdr)
    assert proc_pdf.status_code == 200
    assert proc_pdf.json()["document_type"] == "KYC Application Form"

    # 4. Review queue & RBAC check: Executive cannot approve, Senior Checker can
    rev_list = client.get("/api/reviews", headers=chk_hdr).json()
    assert rev_list["total"] >= 3  # Case 2, Case 3, Case 4A/4B, Case 5

    # Executive cannot edit protected id_number or approve
    forbidden_edit = client.post(
        "/api/reviews/DEMO-1002/correct",
        json={
            "field_name": "id_number",
            "updated_value": "7391-5520-8841",
            "correction_reason": "Testing protected field RBAC",
            "action_type": "edit",
        },
        headers=exec_hdr,
    )
    assert forbidden_edit.status_code == 403

    forbidden_approve = client.post("/api/reviews/DEMO-1005/approve", headers=exec_hdr)
    assert forbidden_approve.status_code == 403

    # Executive corrects permitted field (full_name) on DEMO-1002
    corr_res = client.post(
        "/api/reviews/DEMO-1002/correct",
        json={
            "field_name": "full_name",
            "updated_value": "Meera Nair",
            "correction_reason": "Verified blurred scan spelling manually.",
            "action_type": "edit",
        },
        headers=exec_hdr,
    )
    assert corr_res.status_code == 200

    # Senior Checker approves DEMO-1005
    app_res = client.post(
        "/api/reviews/DEMO-1005/approve",
        json={"reason": "Correction verified against official letter."},
        headers=chk_hdr,
    )
    assert app_res.status_code == 200
    assert app_res.json()["validation_status"] == "APPROVED"

    # 5. Audit history contains correction & approval
    audit_res = client.get("/api/audit/DEMO-1005", headers=chk_hdr)
    assert audit_res.status_code == 200
    actions = [item["action_performed"] for item in audit_res.json()["items"]]
    assert "FIELD_CORRECTED" in actions
    assert "DOCUMENT_APPROVED" in actions

    # 6. Export JSON (masked by default) & CSV
    exp_json = client.get(f"/api/documents/{png_doc_id}/export/json", headers=exec_hdr)
    assert exp_json.status_code == 200
    jbody = exp_json.json()
    assert jbody["sensitive_values_masked"] is True
    assert jbody["fields"]["id_number"]["value"].startswith("XXXX")

    exp_csv = client.get("/api/documents/export/csv", headers=exec_hdr)
    assert exp_csv.status_code == 200
    assert "Document ID" in exp_csv.text

    # 7. Dashboard / Reports summary matches DB
    summary = client.get("/api/reports/summary", headers=chk_hdr).json()
    assert summary["total_documents"] == 8  # 6 demo + 2 uploaded
    assert summary["approved_count"] >= 2

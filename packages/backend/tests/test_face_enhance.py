"""Face enhancement is not implemented, so it is not charged (issue #9)."""

import uuid

from src.credits import FACE_ENHANCE_AVAILABLE, calculate_job_credits, format_credits_breakdown
from src.models import CreditTransaction, ProcessingJob

from .conftest import png_bytes


def test_feature_is_switched_off():
    assert FACE_ENHANCE_AVAILABLE is False


def test_face_enhance_adds_no_credits():
    base = dict(file_size_mb=1.0, scale=2, file_type="image")
    assert calculate_job_credits(**base, face_enhance_enabled=True) == calculate_job_credits(**base, face_enhance_enabled=False)
    items = [i["item"] for i in format_credits_breakdown(**base, face_enhance_enabled=True)["breakdown"]]
    assert "Face Enhancement" not in items


def test_estimate_endpoint_ignores_face_enhance(app_client):
    data = {"file_size_mb": "2", "scale": "2", "file_type": "image"}
    off = app_client.post("/api/v1/jobs/credits/estimate", data=data).json()["credits_required"]
    on = app_client.post("/api/v1/jobs/credits/estimate", data={**data, "face_enhance": "true"}).json()["credits_required"]
    assert on == off


def test_job_with_face_enhance_flag_is_not_charged_for_it(app_client, auth_headers, queued, db_session):
    files = {"file": ("face.png", png_bytes(), "image/png")}
    r = app_client.post("/api/v1/jobs", headers=auth_headers, files=files,
                        data={"scale": "2", "face_enhance_enabled": "true"})
    assert r.status_code == 200, r.text
    job = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    expected = calculate_job_credits(file_size_mb=len(png_bytes()) / 1024 / 1024, scale=2, file_type="image")
    assert job.credits_reserved == expected
    assert job.selected_enhancements["face_enhance"] is False
    reserve = db_session.query(CreditTransaction).filter_by(job_id=job.id, transaction_type="reserve").one()
    assert reserve.credit_amount == -expected

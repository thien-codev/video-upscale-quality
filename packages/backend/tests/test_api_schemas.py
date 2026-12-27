"""Typed schemas for wallet, estimate, supported-scales and transactions; guest rules for download
and cancel; the job status list; and the committed openapi.json."""

import sys
from pathlib import Path

import pytest

from .conftest import make_user, png_bytes

BACKEND = Path(__file__).resolve().parents[1]
API = "/api/v1/jobs"
STATUSES = ["pending", "queued", "processing", "completed", "failed", "cancelled", "expired"]


def _schema(spec, ref):
    return spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]


def _ok_schema(spec, path, method):
    return spec["paths"][path][method]["responses"]["200"]["content"]["application/json"]["schema"]


def _create(client, headers=None):
    return client.post(API, headers=headers or {}, data={"scale": "2"},
                       files={"file": ("a.png", png_bytes(), "image/png")})


# ---- 1. typed schemas ----

def test_wallet_estimate_scales_transactions_have_typed_schemas(app_client):
    spec = app_client.get("/openapi.json").json()
    wallet = _schema(spec, _ok_schema(spec, f"{API}/credits/wallet", "get")["$ref"])
    assert {k: v["type"] for k, v in wallet["properties"].items()} == {
        "subscription_credits": "number", "purchased_credits": "number", "total_credits": "number"}
    assert set(wallet["required"]) == set(wallet["properties"])

    est = _schema(spec, _ok_schema(spec, f"{API}/credits/estimate", "post")["$ref"])
    assert est["properties"]["credits_required"]["type"] == "number"
    item = _schema(spec, est["properties"]["breakdown"]["items"]["$ref"])
    assert item["properties"]["credits"]["type"] == "number"  # was an untyped value

    scales = _schema(spec, _ok_schema(spec, f"{API}/supported-scales", "get")["$ref"])
    assert scales["properties"]["supported_scales"]["items"]["type"] == "integer"
    opt = _schema(spec, scales["properties"]["options"]["items"]["$ref"])
    assert opt["properties"]["scale"]["type"] == "integer"
    param = next(p for p in spec["paths"][f"{API}/supported-scales"]["get"]["parameters"] if p["name"] == "file_type")
    assert param["schema"]["enum"] == ["image", "video"]

    page = _schema(spec, _ok_schema(spec, f"{API}/credits/transactions", "get")["$ref"])
    tx = _schema(spec, page["properties"]["items"]["items"]["$ref"])
    assert tx["properties"]["created_at"]["format"] == "date-time"
    assert tx["properties"]["id"]["format"] == "uuid"
    assert "reserve" in tx["properties"]["type"]["enum"] and "refund" in tx["properties"]["type"]["enum"]


def test_estimate_breakdown_adds_up_to_credits_required(app_client):
    for file_type in ("image", "video"):
        body = app_client.post(f"{API}/credits/estimate", data={"file_size_mb": "4", "scale": "4", "file_type": file_type,
                                                              "denoise": "1"}).json()
        assert all(isinstance(i["credits"], (int, float)) for i in body["breakdown"])
        assert sum(i["credits"] for i in body["breakdown"]) == pytest.approx(body["credits_required"], abs=0.02)


def test_supported_scales_values_and_bad_type(app_client):
    video = app_client.get(f"{API}/supported-scales", params={"file_type": "video"}).json()
    assert video["supported_scales"] == [2, 3, 4] == [o["scale"] for o in video["options"]]
    assert app_client.get(f"{API}/supported-scales", params={"file_type": "audio"}).status_code == 400


def test_wallet_and_transactions_match_the_schema(app_client, auth_headers, queued):
    w = app_client.get(f"{API}/credits/wallet", headers=auth_headers).json()
    assert w == {"subscription_credits": 0.0, "purchased_credits": 30.0, "total_credits": 30.0} or \
        w["total_credits"] == 30.0
    _create(app_client, auth_headers)
    txs = app_client.get(f"{API}/credits/transactions", headers=auth_headers).json()["items"]
    assert [t["type"] for t in txs][:2] == ["reserve", "grant"]
    assert txs[0]["amount"] < 0 < txs[1]["amount"]
    assert txs[0]["created_at"].startswith("20")


# ---- 2. guest rules for download and cancel ----

def test_guest_rules_download_and_cancel(app_client, queued):
    from src.workers import run_job
    r = _create(app_client)
    job_id, token = r.json()["id"], r.json()["access_token"]
    guest = {"X-Job-Token": token}

    # not finished yet: download is a 400 job_not_completed (token is valid)
    d = app_client.get(f"{API}/{job_id}/download", headers=guest)
    assert d.status_code == 400 and d.json()["error"]["code"] == "job_not_completed"
    assert d.json()["error"]["details"]["status"] == "pending"

    # a signed-in user who is not the owner cannot use the job, with or without the token header absent
    other = make_user(app_client, "bobby")
    assert app_client.get(f"{API}/{job_id}/download", headers=other).status_code == 404
    assert app_client.post(f"{API}/{job_id}/cancel", headers=other).status_code == 404
    # ...but the token works for any caller who holds it, signed in or not
    assert app_client.get(f"{API}/{job_id}", headers={**other, **guest}).status_code == 200

    # malformed Authorization is a 401, never a silent guest
    assert app_client.post(f"{API}/{job_id}/cancel", headers={"Authorization": "Bearer nope", **guest}).status_code == 401

    # finish a second guest job: download works with the token only, cancel then conflicts
    r2 = _create(app_client)
    id2, tok2 = r2.json()["id"], r2.json()["access_token"]
    assert run_job(id2)["status"] == "success"
    assert app_client.get(f"{API}/{id2}/download").status_code == 404
    assert app_client.get(f"{API}/{id2}/download", headers={"X-Job-Token": token}).status_code == 404  # another job's token
    assert app_client.get(f"{API}/{id2}/download", headers={"X-Job-Token": tok2}).status_code == 200
    c = app_client.post(f"{API}/{id2}/cancel", headers={"X-Job-Token": tok2})
    assert c.status_code == 409 and c.json()["error"]["code"] == "job_not_cancellable"

    # cancel the pending one: 204, and a second cancel is still 204
    assert app_client.post(f"{API}/{job_id}/cancel", headers=guest).status_code == 204
    assert app_client.post(f"{API}/{job_id}/cancel", headers=guest).status_code == 204
    assert app_client.get(f"{API}/{job_id}", headers=guest).json()["status"] == "cancelled"


def test_guest_cannot_use_account_only_routes(app_client):
    for path in ("/credits/wallet", "/credits/transactions", ""):
        assert app_client.get(f"{API}{path}").status_code == 401


def test_guest_rules_are_documented_in_openapi(app_client):
    spec = app_client.get("/openapi.json").json()
    for path, method, codes in ((f"{API}/{{job_id}}/cancel", "post", {"404", "409"}),
                                (f"{API}/{{job_id}}/download", "get", {"400", "404", "410"})):
        op = spec["paths"][path][method]
        assert codes <= set(op["responses"])
        assert any(p["name"] == "X-Job-Token" and p["in"] == "header" for p in op["parameters"])


# ---- 3. job statuses ----

def test_job_status_enum_lists_every_status_in_code(app_client):
    from src.api_models import ACTIVE_JOB_STATUSES, JOB_STATUSES, TERMINAL_JOB_STATUSES
    assert list(JOB_STATUSES) == STATUSES
    assert set(ACTIVE_JOB_STATUSES) | set(TERMINAL_JOB_STATUSES) == set(STATUSES)
    spec = app_client.get("/openapi.json").json()
    assert spec["components"]["schemas"]["ProcessingJobResponse"]["properties"]["status"]["enum"] == STATUSES


def test_statuses_a_job_really_goes_through(app_client, auth_headers, queued, db_session):
    from src.models import ProcessingJob
    from src.workers import run_job
    seen = []
    job_id = _create(app_client, auth_headers).json()["id"]
    seen.append(app_client.get(f"{API}/{job_id}", headers=auth_headers).json()["status"])
    run_job(job_id)
    seen.append(app_client.get(f"{API}/{job_id}", headers=auth_headers).json()["status"])
    assert seen == ["pending", "completed"]
    # every status the DB holds parses with the response model
    from src.schemas import ProcessingJobResponse
    job = db_session.get(ProcessingJob, __import__("uuid").UUID(job_id))
    for status in STATUSES:
        job.status = status
        assert ProcessingJobResponse.from_job(job).status == status
    # no stage/phase column exists, so the API has no stage field
    assert "stage" not in ProcessingJobResponse.model_fields


# ---- committed spec ----

def test_committed_openapi_json_is_current(app_client):
    sys.path.insert(0, str(BACKEND / "scripts"))
    import export_openapi
    committed = (BACKEND / "docs" / "openapi.json").read_text(encoding="utf-8")
    assert committed == export_openapi.render(), "run: PYTHONPATH=. python scripts/export_openapi.py"

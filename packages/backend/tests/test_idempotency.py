"""Idempotency-Key on job creation (issue #28)."""

from .conftest import make_user, png_bytes


def _post(client, headers, key=None, name="a.png", path="/api/v1/jobs"):
    h = dict(headers)
    if key:
        h["Idempotency-Key"] = key
    return client.post(path, headers=h, data={"scale": "2"}, files={"file": (name, png_bytes(), "image/png")})


def _finish_all(db):
    """Free plans allow one running job: mark jobs finished so the next upload is not limited."""
    from src.models import ProcessingJob
    db.query(ProcessingJob).filter(ProcessingJob.status.in_(("pending", "queued", "processing"))).update(
        {ProcessingJob.status: "completed"}, synchronize_session=False)
    db.commit()


def _wallet(db):
    from src.models import CreditWallet
    return db.query(CreditWallet).one().total_credits


def test_same_key_creates_one_job_and_one_reserve(app_client, db_session, queued):
    from src.models import CreditTransaction, ProcessingJob
    headers = make_user(app_client)
    before = _wallet(db_session)
    a = _post(app_client, headers, key="retry-1")
    b = _post(app_client, headers, key="retry-1")
    assert a.status_code == 200 and b.status_code == 200, b.text
    assert a.json()["id"] == b.json()["id"]
    assert db_session.query(ProcessingJob).count() == 1
    assert db_session.query(CreditTransaction).filter_by(transaction_type="reserve").count() == 1
    assert _wallet(db_session) == before - a.json()["credits_reserved"]
    assert len(queued) == 1  # queued once


def test_different_keys_create_two_jobs(app_client, db_session, queued):
    headers = make_user(app_client)
    a = _post(app_client, headers, key="k1")
    _finish_all(db_session)
    b = _post(app_client, headers, key="k2")
    assert a.json()["id"] != b.json()["id"]


def test_no_key_always_creates_a_job(app_client, db_session, queued):
    headers = make_user(app_client)
    a = _post(app_client, headers)
    _finish_all(db_session)
    assert a.json()["id"] != _post(app_client, headers).json()["id"]


def test_same_key_from_another_user_is_a_different_job(app_client, db_session, queued):
    a = _post(app_client, make_user(app_client, "alice"), key="shared")
    b = _post(app_client, make_user(app_client, "bobby"), key="shared")
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["id"] != b.json()["id"]


def test_key_reused_for_different_batch_size_is_conflict(app_client, db_session, queued):
    headers = make_user(app_client)
    first = _post(app_client, headers, key="same-key")
    assert first.status_code == 200
    files = [("files", ("a.png", png_bytes(), "image/png")), ("files", ("b.png", png_bytes(), "image/png"))]
    r = app_client.post("/api/v1/jobs/batch", headers={**headers, "Idempotency-Key": "same-key"},
                        data={"scale": "2"}, files=files)
    assert r.status_code == 409 and r.json()["error"]["code"] == "idempotency_conflict"


def test_batch_retry_returns_the_same_jobs(app_client, db_session, queued):
    headers = make_user(app_client)
    files = [("files", ("a.png", png_bytes(), "image/png"))]
    h = {**headers, "Idempotency-Key": "batch-1"}
    r1 = app_client.post("/api/v1/jobs/batch", headers=h, data={"scale": "2"}, files=files).json()
    r2 = app_client.post("/api/v1/jobs/batch", headers=h, data={"scale": "2"}, files=files).json()
    assert [j["id"] for j in r1["jobs"]] == [j["id"] for j in r2["jobs"]]


def test_guest_requests_ignore_the_key(app_client, db_session, queued):
    a = _post(app_client, {}, key="g")
    b = _post(app_client, {}, key="g")  # guests are not limited to one running job
    assert a.json()["id"] != b.json()["id"]

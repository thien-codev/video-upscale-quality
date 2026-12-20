"""Cursor pagination on every list endpoint (issue #22)."""

from datetime import datetime, timedelta
from uuid import uuid4

from .conftest import make_user


def _insert_jobs(db, user_id, n, start=datetime(2026, 1, 1)):
    from src.models import ProcessingJob
    for i in range(n):
        db.add(ProcessingJob(
            id=uuid4(), user_id=user_id, job_type="image_upscale", status="completed",
            input_filename=f"f{i}.png", input_file_type="image", input_file_path=f"jobs/x/{i}.png",
            config={"scale": 2}, retention_until=datetime(2030, 1, 1),
            created_at=start + timedelta(seconds=i),  # same second for some: ties need the id
        ))
    db.commit()


def _all_pages(client, headers, path, limit):
    seen, cursor = [], None
    while True:
        params = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        body = client.get(path, headers=headers, params=params).json()
        seen.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return seen


def test_pages_through_120_jobs_without_gaps_or_repeats(app_client, db_session):
    from src.models import User
    headers = make_user(app_client)
    user = db_session.query(User).one()
    _insert_jobs(db_session, user.id, 120)
    # 40 jobs share the same created_at: ordering must fall back to id
    from src.models import ProcessingJob
    same = datetime(2026, 2, 1)
    for j in db_session.query(ProcessingJob).limit(40).all():
        j.created_at = same
    db_session.commit()

    items = _all_pages(app_client, headers, "/api/v1/jobs", 7)
    ids = [j["id"] for j in items]
    assert len(ids) == 120 and len(set(ids)) == 120


def test_last_page_has_null_next_cursor(app_client, db_session):
    from src.models import User
    headers = make_user(app_client)
    _insert_jobs(db_session, db_session.query(User).one().id, 5)
    first = app_client.get("/api/v1/jobs", headers=headers, params={"limit": 3}).json()
    assert len(first["items"]) == 3 and first["next_cursor"]
    last = app_client.get("/api/v1/jobs", headers=headers, params={"limit": 3, "cursor": first["next_cursor"]}).json()
    assert len(last["items"]) == 2 and last["next_cursor"] is None
    exact = app_client.get("/api/v1/jobs", headers=headers, params={"limit": 5}).json()
    assert len(exact["items"]) == 5 and exact["next_cursor"] is None


def test_cursor_is_stable_when_new_items_arrive(app_client, db_session):
    from src.models import User
    headers = make_user(app_client)
    _insert_jobs(db_session, db_session.query(User).one().id, 10)
    page1 = app_client.get("/api/v1/jobs", headers=headers, params={"limit": 4}).json()
    _insert_jobs(db_session, db_session.query(User).one().id, 3, start=datetime(2027, 1, 1))  # newer items
    page2 = app_client.get("/api/v1/jobs", headers=headers, params={"limit": 4, "cursor": page1["next_cursor"]}).json()
    first_ids = {j["id"] for j in page1["items"]}
    assert not first_ids & {j["id"] for j in page2["items"]}
    assert len(page2["items"]) == 4


def test_invalid_cursor_is_400(app_client, auth_headers):
    r = app_client.get("/api/v1/jobs", headers=auth_headers, params={"cursor": "%%%not-a-cursor"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_cursor"


def test_limit_is_bounded(app_client, auth_headers):
    assert app_client.get("/api/v1/jobs", headers=auth_headers, params={"limit": 0}).status_code == 422
    assert app_client.get("/api/v1/jobs", headers=auth_headers, params={"limit": 101}).status_code == 422


def test_transactions_use_the_same_shape(app_client, auth_headers):
    body = app_client.get("/api/v1/jobs/credits/transactions", headers=auth_headers, params={"limit": 1}).json()
    assert set(body) == {"items", "next_cursor"}
    assert len(body["items"]) == 1  # the welcome grant
    assert body["next_cursor"] is None

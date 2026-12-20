"""Every route has a typed response, and the app config endpoint (issue #25)."""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_every_route_has_a_response_schema(app_client):
    spec = app_client.get("/openapi.json").json()
    missing = []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if method == "head":  # no body by definition
                continue
            ok = False
            for code, resp in op["responses"].items():
                if code in ("204", "302"):
                    ok = True
                content = resp.get("content", {})
                if code.startswith("2") and any(c.get("schema") for c in content.values()):
                    schema = next(c["schema"] for c in content.values() if c.get("schema"))
                    ok = ok or bool(schema.get("$ref") or schema.get("properties") or schema.get("items")
                                    or schema.get("type") in ("string", "array") or schema.get("anyOf"))
            if not ok:
                missing.append(f"{method.upper()} {path}")
    assert missing == []


def test_check_script_passes():
    out = subprocess.run([sys.executable, "scripts/check_openapi_responses.py"], cwd=BACKEND,
                         capture_output=True, text=True, env={**__import__("os").environ, "PYTHONPATH": "."})
    assert out.returncode == 0, out.stdout[-800:]
    assert "0 without a typed success response" in out.stdout


def test_error_shape_is_documented_on_routes(app_client):
    spec = app_client.get("/openapi.json").json()
    op = spec["paths"]["/api/v1/jobs"]["post"]
    assert "ErrorResponse" in op["responses"]["402"]["content"]["application/json"]["schema"]["$ref"]


def test_app_config_is_public_and_complete(app_client):
    r = app_client.get("/api/v1/app/config")
    assert r.status_code == 200
    body = r.json()
    assert body["minimum_app_version"] == "1.0.0"
    assert set(body["features"]) >= {"google_sign_in", "apple_sign_in", "in_app_purchases", "push_notifications",
                                    "checkout", "resumable_upload", "password_sign_in", "face_enhance"}
    assert body["features"]["apple_sign_in"] is False  # no Apple client ID configured in tests
    assert body["limits"]["max_file_size_mb"] == 5000


def test_app_config_reflects_settings(app_client, monkeypatch):
    from src.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "minimum_app_version", "2.3.0")
    monkeypatch.setattr(s, "apple_client_ids", ["com.example.upscale"])
    body = app_client.get("/api/v1/app/config").json()
    assert body["minimum_app_version"] == "2.3.0"
    assert body["features"]["apple_sign_in"] is True

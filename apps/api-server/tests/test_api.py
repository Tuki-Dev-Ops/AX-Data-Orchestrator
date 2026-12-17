import logging

from fastapi.testclient import TestClient

from udcp.main import app


@app.get("/api/v1/_test/boom")
def boom():
    raise RuntimeError("db password=hunter2 at postgresql://u:hunter2@h/db")


@app.get("/api/v1/_test/no-tenant")
def no_tenant():
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from udcp.db import engine
    with Session(engine) as s, s.begin():  # deliberately skips tenant_session
        s.execute(text("select count(*) from platform.jobs"))


client = TestClient(app, raise_server_exceptions=False)
TRACE = "0af7651916cd43dd8448eb211c80319c"


def test_health_uses_real_db():
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["components"]["postgres"] == "HEALTHY"
    assert len(r.headers["x-trace-id"]) == 32


def test_traceparent_is_propagated():
    r = client.get("/api/v1/health", headers={"traceparent": f"00-{TRACE}-b7ad6b7169203331-01"})
    assert r.headers["x-trace-id"] == TRACE


def test_openapi_served_and_framework_errors_use_common_model():
    assert client.get("/api/v1/openapi.json").status_code == 200
    r = client.get("/api/v1/nope")
    assert r.status_code == 404 and r.json()["error_code"] == "VAL.NOT_FOUND"
    assert r.headers["content-type"].startswith("application/problem+json")
    r = client.post("/api/v1/health")
    assert r.status_code == 405 and r.json()["error_code"] == "VAL.METHOD_NOT_ALLOWED"


def test_unexpected_error_does_not_leak(caplog):
    with caplog.at_level(logging.ERROR, logger="udcp"):
        r = client.get("/api/v1/_test/boom", headers={"traceparent": f"00-{TRACE}-b7ad6b7169203331-01"})
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["error_code"] == "INTERNAL.UNEXPECTED" and body["trace_id"] == TRACE
    assert r.headers["x-trace-id"] == TRACE
    assert body["technical_detail"] is None
    assert "hunter2" not in r.text
    assert "hunter2" not in caplog.text and "[REDACTED]" in caplog.text


def test_state_machine_meta():
    assert client.get("/api/v1/meta/state-machines").json()["job"]["initial"] == "QUEUED"


def test_missing_tenant_context_maps_to_common_error():
    # RLS evaluates current_tenant() only when a row is checked; an empty table returns 0 rows without error.
    from conftest import make_tenant, new_job
    new_job(make_tenant())
    r = client.get("/api/v1/_test/no-tenant")
    assert r.status_code == 500 and r.json()["error_code"] == "TENANT.CONTEXT_MISSING"
    assert r.json()["error_message"].startswith("테넌트")

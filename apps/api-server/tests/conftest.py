"""Tests run against the real compose Postgres (make up + make migrate). No DB mocks."""
import os
import uuid
from pathlib import Path

import pytest

for line in (Path(__file__).resolve().parents[3] / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from sqlalchemy import text  # noqa: E402

from udcp.db import tenant_session  # noqa: E402
from udcp.provisioning import create_tenant  # noqa: E402


def make_tenant() -> uuid.UUID:
    return create_tenant("zz_test_" + uuid.uuid4().hex[:12], "test")  # only udcp_system may create tenants


@pytest.fixture
def tenant() -> uuid.UUID:
    return make_tenant()


@pytest.fixture
def other_tenant() -> uuid.UUID:
    return make_tenant()


def new_job(tid: uuid.UUID, **cols) -> uuid.UUID:
    with tenant_session(tid) as s:
        return s.execute(text("insert into platform.jobs (tenant_id, kind, state) values (:t, 'test', :st) returning id"),
                         {"t": tid, "st": cols.get("state", "QUEUED")}).scalar_one()

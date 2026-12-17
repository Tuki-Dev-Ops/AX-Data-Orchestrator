import uuid
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from .config import DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


@contextmanager
def tenant_session(tenant_id: uuid.UUID):
    """One transaction scoped to a tenant. RLS policies read app.tenant_id; unset => queries fail (fail-closed)."""
    with Session(engine) as s, s.begin():
        s.execute(text("select set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        yield s

"""Alembic env: raw-SQL migrations as udcp_migrator, creating objects as udcp_owner (never as the app role)."""
from alembic import context
from sqlalchemy import create_engine, text

from udcp.config import db_url

with create_engine(db_url("migrator")).connect() as conn:
    conn.execute(text("set role udcp_owner"))  # objects end up owned by the NOLOGIN owner role
    conn.commit()
    context.configure(connection=conn, version_table_schema="platform", transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()

"""UDCP database schema. Secret material lives only in `secrets.ciphertext`; the key never touches the DB."""
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc)


TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    role: Mapped[str] = mapped_column(String(40))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class Provider(Base):
    """A template (preset or user-defined). Holds no credentials."""
    __tablename__ = "providers"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    service_type: Mapped[str] = mapped_column(String(40))
    connector_type: Mapped[str] = mapped_column(String(40))
    default_endpoint: Mapped[str | None] = mapped_column(String(500))
    auth_methods: Mapped[list] = mapped_column(JSONB, default=list)
    defaults: Mapped[dict] = mapped_column(JSONB, default=dict)
    default_headers: Mapped[dict] = mapped_column(JSONB, default=dict)
    test_path: Mapped[str | None] = mapped_column(String(500))
    docs_url: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    cost_per_call: Mapped[float] = mapped_column(Float, default=0.0)
    is_preset: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class Integration(Base):
    """An actual connection to a provider in one environment."""
    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("name", "environment"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    service_type: Mapped[str] = mapped_column(String(40))
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    endpoint: Mapped[str | None] = mapped_column(String(500))
    auth_method: Mapped[str] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(String(20))
    # DRAFT -> CONNECTED | AUTH_FAILED | DISCONNECTED | INVALID_CONFIG (set only by real tests)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    enabled: Mapped[bool] = mapped_column(default=True)
    approved: Mapped[bool] = mapped_column(default=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # non-secret settings only
    last_tested_at: Mapped[datetime | None] = mapped_column(TS)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    updated_at: Mapped[datetime] = mapped_column(TS, default=now, onupdate=now)


class Secret(Base):
    __tablename__ = "secrets"
    __table_args__ = (UniqueConstraint("integration_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    environment: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(Integer)
    key_id: Mapped[str] = mapped_column(String(40))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)  # wiped on revoke
    masked: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | superseded | revoked
    expires_at: Mapped[datetime | None] = mapped_column(TS)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(TS)
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class SecretAccessLog(Base):
    __tablename__ = "secret_access_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    secret_id: Mapped[int | None] = mapped_column(ForeignKey("secrets.id", ondelete="SET NULL"))
    integration_id: Mapped[int | None] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(30))  # create|rotate|use|reveal|revoke|rekey|denied
    reason: Mapped[str | None] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(String(20))
    at: Mapped[datetime] = mapped_column(TS, default=now)


class ConnectionTest(Base):
    __tablename__ = "connection_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    result: Mapped[str] = mapped_column(String(30))
    http_status: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    checks: Mapped[list] = mapped_column(JSONB, default=list)
    message: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(TS, default=now)


class UsageLog(Base):
    __tablename__ = "usage_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    operation: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    records: Mapped[int] = mapped_column(Integer, default=0)
    est_cost: Mapped[float] = mapped_column(Float, default=0.0)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(TS, default=now, index=True)


class EventLog(Base):
    """Messages are passed through redact() before insert."""
    __tablename__ = "event_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    integration_id: Mapped[int | None] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(10))
    event: Mapped[str] = mapped_column(String(60))
    message: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(TS, default=now, index=True)


class Grant(Base):
    """Per-integration permissions on top of the user's role."""
    __tablename__ = "integration_grants"
    __table_args__ = (UniqueConstraint("integration_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    permissions: Mapped[list] = mapped_column(JSONB, default=list)


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id"))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    published: Mapped[bool] = mapped_column(default=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    last_run_at: Mapped[datetime | None] = mapped_column(TS)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class DatasetRow(Base):
    __tablename__ = "dataset_rows"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int | None] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSONB)
    collected_at: Mapped[datetime] = mapped_column(TS, default=now)


class CollectionRun(Base):
    __tablename__ = "collection_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    records: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(TS, default=now)
    finished_at: Mapped[datetime | None] = mapped_column(TS)

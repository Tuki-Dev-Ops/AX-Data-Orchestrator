"""Relational database connectors. Fetch runs one read-only statement with a row cap."""
import time

import psycopg
import pymysql
from psycopg.rows import dict_row

from .base import Connector, ConnectorError, FetchResult, TestResult, ms_since, network_precheck, register

MAX_ROWS = 10_000


def single_statement(sql: str) -> str:
    """Reject stacked statements (`select 1; drop table x`). Quote-aware; trailing ';' allowed."""
    s = sql.strip().rstrip(";").strip()
    quote = None
    for ch in s:
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
        elif ch == ";":
            raise ConnectorError("INVALID_CONFIG", "only a single SQL statement is allowed")
    if not s:
        raise ConnectorError("INVALID_CONFIG", "query is empty")
    return s


class _SqlConnector(Connector):
    capabilities = ("test", "fetch", "schema", "health", "usage")
    default_port = 0

    def validate_config(self):
        errs = [f"missing {k}" for k in ("host", "database", "username") if not self.config.get(k)]
        try:
            int(self.config.get("port") or self.default_port)
        except (TypeError, ValueError):
            errs.append("port must be a number")
        return errs

    @property
    def port(self):
        return int(self.config.get("port") or self.default_port)

    def classify(self, e: Exception) -> str:
        raise NotImplementedError

    def probe_sql(self) -> str:
        raise NotImplementedError

    def test_connection(self):
        errs = self.validate_config()
        checks = [{"name": "config", "ok": not errs, "detail": "; ".join(errs) or "valid"}]
        if errs:
            return TestResult("INVALID_CONFIG", "; ".join(errs), checks=checks)
        failed = network_precheck(self.config["host"], self.port, self.timeout, checks)
        if failed:
            return failed
        t = time.monotonic()
        try:
            self.connect()
            row = self._query(self.probe_sql(), 1)[0]
        except Exception as e:
            result = self.classify(e)
            checks.append({"name": "auth", "ok": result not in ("AUTH_FAILED", "PERMISSION_DENIED"), "detail": str(e)})
            return TestResult(result, str(e), latency_ms=ms_since(t), checks=checks)
        finally:
            self.disconnect()
        ms = ms_since(t)
        checks += [{"name": "auth", "ok": True, "detail": f"logged in as {row.get('usr')}"},
                   {"name": "permissions", "ok": True, "detail": "read query executed"},
                   {"name": "latency", "ok": True, "detail": f"{ms} ms", "ms": ms}]
        return TestResult("SUCCESS", str(row.get("ver", ""))[:200], latency_ms=ms, checks=checks)

    def fetch(self, params):
        """params: query, limit (<= 10000)."""
        sql = single_statement(params.get("query", ""))
        limit = min(int(params.get("limit") or 1000), MAX_ROWS)
        self.usage["calls"] += 1
        return FetchResult(self._query(sql, limit), {"limit": limit})


@register
class PostgresConnector(_SqlConnector):
    type_key = "postgres"
    default_port = 5432

    def connect(self):
        self.conn = psycopg.connect(
            host=self.config["host"], port=self.port, dbname=self.config["database"], user=self.config["username"],
            password=self.secret.get("password"), sslmode=self.config.get("ssl_mode", "prefer"),
            connect_timeout=int(self.timeout), row_factory=dict_row,
            options=f"-c statement_timeout={int(self.timeout * 1000)} -c default_transaction_read_only=on")

    def disconnect(self):
        if getattr(self, "conn", None):
            self.conn.close()
            self.conn = None

    def _query(self, sql, limit):
        with self.conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchmany(limit) if cur.description else []

    def probe_sql(self):
        return "select current_user as usr, version() as ver"

    def classify(self, e):
        m = str(e).lower()
        if isinstance(e, psycopg.errors.InsufficientPrivilege) or "permission denied" in m:
            return "PERMISSION_DENIED"
        if "password authentication failed" in m or "no password supplied" in m or "authentication failed" in m:
            return "AUTH_FAILED"
        if "timeout" in m or "timed out" in m:
            return "TIMEOUT"
        if isinstance(e, ConnectorError):
            return e.result
        return "CONNECTION_FAILED"

    def fetch(self, params):
        with self:
            return super().fetch(params)

    def fetch_schema(self):
        with self:
            rows = self._query("""select table_schema, table_name, column_name, data_type
                from information_schema.columns where table_schema not in ('pg_catalog','information_schema')
                order by table_schema, table_name, ordinal_position""", MAX_ROWS)
        return _group_columns(rows)


@register
class MySqlConnector(_SqlConnector):
    type_key = "mysql"
    default_port = 3306

    def connect(self):
        mode = self.config.get("ssl_mode", "prefer")
        tls = {"ssl": {}, "ssl_verify_cert": mode == "verify-full", "ssl_verify_identity": mode == "verify-full"} \
            if mode in ("require", "verify-full") else {}
        self.conn = pymysql.connect(
            host=self.config["host"], port=self.port, user=self.config["username"],
            password=self.secret.get("password") or "", database=self.config["database"],
            connect_timeout=int(self.timeout), read_timeout=int(self.timeout),
            cursorclass=pymysql.cursors.DictCursor, **tls)
        with self.conn.cursor() as cur:
            cur.execute("SET SESSION TRANSACTION READ ONLY")

    def disconnect(self):
        if getattr(self, "conn", None):
            self.conn.close()
            self.conn = None

    def _query(self, sql, limit):
        with self.conn.cursor() as cur:
            cur.execute(sql)
            return list(cur.fetchmany(limit)) if cur.description else []

    def probe_sql(self):
        return "select current_user() as usr, version() as ver"

    def classify(self, e):
        code = e.args[0] if isinstance(e, pymysql.err.MySQLError) and e.args else None
        if code == 1045:
            return "AUTH_FAILED"
        if code in (1044, 1142, 1227):
            return "PERMISSION_DENIED"
        if code == 2013 or "timed out" in str(e).lower():
            return "TIMEOUT"
        if isinstance(e, ConnectorError):
            return e.result
        return "CONNECTION_FAILED"

    def fetch(self, params):
        with self:
            return super().fetch(params)

    def fetch_schema(self):
        with self:
            rows = self._query("""select table_schema, table_name, column_name, data_type
                from information_schema.columns where table_schema = database()
                order by table_name, ordinal_position""", MAX_ROWS)
        return _group_columns([{k.lower(): v for k, v in r.items()} for r in rows])


def _group_columns(rows):
    tables: dict = {}
    for r in rows:
        tables.setdefault(f"{r['table_schema']}.{r['table_name']}", []).append(
            {"column": r["column_name"], "type": r["data_type"]})
    return {"tables": tables}

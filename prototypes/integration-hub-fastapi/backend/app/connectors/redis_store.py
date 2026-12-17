import time

import redis

from .base import Connector, FetchResult, TestResult, ms_since, network_precheck, register


@register
class RedisConnector(Connector):
    type_key = "redis"
    capabilities = ("test", "fetch", "schema", "health", "usage")

    def validate_config(self):
        errs = [] if self.config.get("host") else ["missing host"]
        try:
            int(self.config.get("port") or 6379)
            int(self.config.get("database") or 0)
        except (TypeError, ValueError):
            errs.append("port and database must be numbers")
        return errs

    def connect(self):
        self.client = redis.Redis(
            host=self.config["host"], port=int(self.config.get("port") or 6379),
            db=int(self.config.get("database") or 0), username=self.config.get("username") or None,
            password=self.secret.get("password") or None,
            ssl=self.config.get("ssl_mode") in ("require", "verify-full"),
            ssl_cert_reqs="required" if self.config.get("ssl_mode") == "verify-full" else "none",
            socket_timeout=self.timeout, socket_connect_timeout=self.timeout, decode_responses=True)

    def disconnect(self):
        if getattr(self, "client", None):
            self.client.close()
            self.client = None

    @staticmethod
    def classify(e):
        if isinstance(e, redis.AuthenticationError) or "WRONGPASS" in str(e) or "NOAUTH" in str(e):
            return "AUTH_FAILED"
        if isinstance(e, redis.exceptions.NoPermissionError) or "NOPERM" in str(e):
            return "PERMISSION_DENIED"
        if isinstance(e, redis.TimeoutError):
            return "TIMEOUT"
        return "CONNECTION_FAILED"

    def test_connection(self):
        errs = self.validate_config()
        checks = [{"name": "config", "ok": not errs, "detail": "; ".join(errs) or "valid"}]
        if errs:
            return TestResult("INVALID_CONFIG", "; ".join(errs), checks=checks)
        failed = network_precheck(self.config["host"], int(self.config.get("port") or 6379), self.timeout, checks)
        if failed:
            return failed
        t = time.monotonic()
        try:
            self.connect()
            self.client.ping()
            self.client.dbsize()  # needs read permission on the keyspace
        except redis.RedisError as e:
            result = self.classify(e)
            checks.append({"name": "auth", "ok": result not in ("AUTH_FAILED", "PERMISSION_DENIED"), "detail": str(e)})
            return TestResult(result, str(e), latency_ms=ms_since(t), checks=checks)
        finally:
            self.disconnect()
        ms = ms_since(t)
        checks += [{"name": "auth", "ok": True, "detail": "PING ok"},
                   {"name": "permissions", "ok": True, "detail": "DBSIZE ok"},
                   {"name": "latency", "ok": True, "detail": f"{ms} ms", "ms": ms}]
        return TestResult("SUCCESS", "PONG", latency_ms=ms, checks=checks)

    def fetch(self, params):
        """params: pattern='*', limit=100. Returns key/type/value rows."""
        limit = min(int(params.get("limit") or 100), 10_000)
        rows = []
        with self:
            c = self.client
            for key in c.scan_iter(match=params.get("pattern") or "*", count=200):
                t = c.type(key)
                value = {"string": lambda: c.get(key), "hash": lambda: c.hgetall(key),
                         "list": lambda: c.lrange(key, 0, 99), "set": lambda: sorted(c.smembers(key)),
                         "zset": lambda: c.zrange(key, 0, 99, withscores=True)}.get(t, lambda: None)()
                rows.append({"key": key, "type": t, "value": value})
                if len(rows) >= limit:
                    break
        self.usage["calls"] += 1
        return FetchResult(rows)

    def fetch_schema(self):
        with self:
            return {"dbsize": self.client.dbsize(), "keyspace": self.client.info("keyspace")}

"""HTTP connectors: REST (also used for SaaS / Custom), GraphQL, outbound Webhook."""
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from .base import Connector, ConnectorError, FetchResult, TestResult, ms_since, network_precheck, register, rows_from

RATE_HEADERS = ("x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset", "retry-after",
                "anthropic-ratelimit-requests-remaining", "x-ratelimit-remaining-requests")
NEEDED_SECRET = {"api_key": ["api_key"], "bearer": ["access_token"], "basic": ["password"],
                 "oauth2": ["access_token"]}


def classify_status(code: int, headers=None) -> str:
    if code < 400:
        return "SUCCESS"
    if code == 401:
        return "AUTH_FAILED"
    if code == 429 or (code == 403 and (headers or {}).get("x-ratelimit-remaining") == "0"):
        return "RATE_LIMITED"
    if code == 403:
        return "PERMISSION_DENIED"
    if code in (408, 504):
        return "TIMEOUT"
    if code in (400, 404, 405, 422):
        return "INVALID_CONFIG"
    return "CONNECTION_FAILED"


@register
class RestConnector(Connector):
    type_key = "rest"
    capabilities = ("test", "fetch", "health", "usage")

    def validate_config(self) -> list[str]:
        errs = []
        u = urlparse(self.endpoint)
        if u.scheme not in ("http", "https") or not u.hostname:
            errs.append("endpoint must be an http(s) URL")
        method = self.config.get("auth_method", "none")
        errs += [f"missing credential: {n}" for n in NEEDED_SECRET.get(method, []) if not self.secret.get(n)]
        if method == "basic" and not self.config.get("username"):
            errs.append("missing username")
        return errs

    def _auth(self):
        method = self.config.get("auth_method", "none")
        headers = dict(self.config.get("headers") or {})
        params, auth = {}, None
        if method == "api_key":
            if self.config.get("location") == "query":
                params[self.config.get("query_param") or "api_key"] = self.secret["api_key"]
            else:
                headers[self.config.get("header_name") or "X-API-Key"] = self.secret["api_key"]
        elif method in ("bearer", "oauth2"):
            headers["Authorization"] = f"Bearer {self.secret['access_token']}"
        elif method == "basic":
            auth = (self.config["username"], self.secret["password"])
        elif method == "custom":
            headers.update(self.secret.get("headers") or {})
            params.update(self.secret.get("params") or {})
        return headers, params, auth

    def request(self, method: str, path: str = "", **kw) -> httpx.Response:
        if path.startswith(("http://", "https://")):
            raise ConnectorError("INVALID_CONFIG", "path must be relative to the integration endpoint")
        url = self.endpoint + ("/" + path.lstrip("/") if path else "")
        headers, params, auth = self._auth()
        headers.update(kw.pop("headers", {}) or {})
        params.update(kw.pop("params", {}) or {})
        self.usage["calls"] += 1
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as c:
                r = c.request(method, url, headers=headers, params=params, auth=auth, **kw)
        except Exception:
            self.usage["errors"] += 1
            raise
        self.usage["bytes"] += len(r.content)
        self.usage["rate_limit"] = {h: r.headers[h] for h in RATE_HEADERS if h in r.headers}
        if r.status_code >= 400:
            self.usage["errors"] += 1
        return r

    # hooks for subclasses
    def _probe(self) -> httpx.Response:
        return self.request("GET", self.config.get("test_path") or "")

    def _verify(self, r: httpx.Response) -> str | None:
        """Return an error message if a 2xx response is still not what this connector expects."""
        return None

    def test_connection(self) -> TestResult:
        errs = self.validate_config()
        checks = [{"name": "config", "ok": not errs, "detail": "; ".join(errs) or "valid"}]
        if errs:
            return TestResult("INVALID_CONFIG", "; ".join(errs), checks=checks)
        u = urlparse(self.endpoint)
        failed = network_precheck(u.hostname, u.port or (443 if u.scheme == "https" else 80), self.timeout, checks)
        if failed:
            return failed
        t = time.monotonic()
        try:
            r = self._probe()
        except httpx.TimeoutException:
            checks.append({"name": "endpoint", "ok": False, "detail": "request timed out"})
            return TestResult("TIMEOUT", f"no response within {self.timeout}s", checks=checks)
        except httpx.TransportError as e:
            checks.append({"name": "endpoint", "ok": False, "detail": str(e)})
            return TestResult("CONNECTION_FAILED", f"request failed: {e}", checks=checks)
        except ConnectorError as e:
            checks.append({"name": "endpoint", "ok": False, "detail": e.message})
            return TestResult(e.result, e.message, e.http_status, ms_since(t), checks)
        ms = ms_since(t)
        result = classify_status(r.status_code, r.headers)
        problem = self._verify(r) if result == "SUCCESS" else None
        if problem:
            result = "INVALID_CONFIG"
        checks += [
            {"name": "endpoint", "ok": True, "detail": f"{r.request.method} {r.request.url.copy_with(query=None)}"},
            {"name": "auth", "ok": result not in ("AUTH_FAILED", "PERMISSION_DENIED"), "detail": r.status_code},
            {"name": "response_status", "ok": result == "SUCCESS", "detail": r.status_code},
            {"name": "latency", "ok": True, "detail": f"{ms} ms", "ms": ms},
            {"name": "rate_limit", "ok": result != "RATE_LIMITED", "detail": self.usage["rate_limit"] or "no headers"},
        ]
        msg = problem or f"HTTP {r.status_code}"
        if result != "SUCCESS" and not problem:
            msg += f": {r.text[:300]}"
        return TestResult(result, msg, r.status_code, ms, checks)

    def _raise_for(self, r: httpx.Response):
        if r.status_code >= 400:
            raise ConnectorError(classify_status(r.status_code, r.headers), f"HTTP {r.status_code}: {r.text[:300]}",
                                 r.status_code)

    def fetch(self, params: dict) -> FetchResult:
        """params: path, method=GET, query={}, body=None, data_path='items.list'."""
        r = self.request(params.get("method", "GET").upper(), params.get("path", ""),
                         params=params.get("query") or {}, json=params.get("body"))
        self._raise_for(r)
        return FetchResult(rows_from(r.json(), params.get("data_path")), {"http_status": r.status_code})


@register
class GraphQLConnector(RestConnector):
    type_key = "graphql"
    capabilities = ("test", "fetch", "schema", "health", "usage")

    def _probe(self):
        return self.request("POST", "", json={"query": "{ __typename }"})

    def _verify(self, r):
        try:
            body = r.json()
        except ValueError:
            return "endpoint did not return JSON (not a GraphQL endpoint?)"
        if body.get("errors") and not body.get("data"):
            return f"GraphQL error: {str(body['errors'])[:300]}"
        return None

    def fetch(self, params):
        """params: query, variables={}, data_path='data.<field>'."""
        r = self.request("POST", "", json={"query": params["query"], "variables": params.get("variables") or {}})
        self._raise_for(r)
        body = r.json()
        if body.get("errors"):
            raise ConnectorError("INVALID_CONFIG", f"GraphQL error: {str(body['errors'])[:300]}")
        return FetchResult(rows_from(body, params.get("data_path") or "data"))

    def fetch_schema(self):
        r = self.request("POST", "", json={"query": "{ __schema { queryType { name } types { name kind } } }"})
        self._raise_for(r)
        return r.json().get("data", {})


@register
class WebhookConnector(RestConnector):
    """Outbound webhook: delivery test only."""
    type_key = "webhook"
    capabilities = ("test", "health", "usage")

    def _probe(self):
        return self.request("POST", "", json={"event": "udcp.test", "sent_at": datetime.now(timezone.utc).isoformat()})

    def fetch(self, params):
        return Connector.fetch(self, params)

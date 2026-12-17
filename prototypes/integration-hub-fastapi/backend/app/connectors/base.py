"""Connector contract. Every external service implements this; the hub never special-cases a provider."""
import socket
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field

RESULTS = ("SUCCESS", "AUTH_FAILED", "CONNECTION_FAILED", "TIMEOUT", "RATE_LIMITED", "INVALID_CONFIG",
           "PERMISSION_DENIED")

REGISTRY: dict[str, type["Connector"]] = {}


def register(cls):
    REGISTRY[cls.type_key] = cls
    return cls


@dataclass
class TestResult:
    __test__ = False  # not a pytest class
    result: str
    message: str = ""
    http_status: int | None = None
    latency_ms: int | None = None
    checks: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


@dataclass
class FetchResult:
    rows: list
    meta: dict = field(default_factory=dict)


class NotSupported(Exception):
    pass


class ConnectorError(Exception):
    def __init__(self, result: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.result, self.message, self.http_status = result, message, http_status


def ms_since(t: float) -> int:
    return int((time.monotonic() - t) * 1000)


def network_precheck(host: str, port: int, timeout: float, checks: list) -> TestResult | None:
    """DNS + TCP reachability. Returns a failed TestResult, or None when the host is reachable."""
    t = time.monotonic()
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        checks.append({"name": "dns", "ok": True, "detail": f"{host} -> {infos[0][4][0]}", "ms": ms_since(t)})
    except socket.gaierror as e:
        checks.append({"name": "dns", "ok": False, "detail": str(e)})
        return TestResult("CONNECTION_FAILED", f"DNS lookup failed for {host}: {e}", checks=checks)
    t = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            checks.append({"name": "network", "ok": True, "detail": f"tcp {host}:{port}", "ms": ms_since(t)})
    except TimeoutError:
        checks.append({"name": "network", "ok": False, "detail": "tcp connect timed out"})
        return TestResult("TIMEOUT", f"TCP connect to {host}:{port} timed out", checks=checks)
    except OSError as e:
        checks.append({"name": "network", "ok": False, "detail": str(e)})
        return TestResult("CONNECTION_FAILED", f"TCP connect to {host}:{port} failed: {e}", checks=checks)
    return None


class Connector(ABC):
    type_key = ""
    capabilities: tuple = ()

    def __init__(self, endpoint: str | None, config: dict, secret: dict, timeout: float = 10):
        self.endpoint = (endpoint or "").rstrip("/")
        self.config = config or {}
        self.secret = secret or {}
        self.timeout = timeout
        self.usage = {"calls": 0, "errors": 0, "bytes": 0, "rate_limit": {}}

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    @abstractmethod
    def validate_config(self) -> list[str]:
        ...

    @abstractmethod
    def test_connection(self) -> TestResult:
        ...

    def fetch(self, params: dict) -> FetchResult:
        raise NotSupported(f"{self.type_key} connector does not support fetch")

    def fetch_schema(self) -> dict:
        raise NotSupported(f"{self.type_key} connector does not support schema discovery")

    def health_check(self) -> dict:
        r = self.test_connection()
        return {"healthy": r.result == "SUCCESS", "result": r.result, "latency_ms": r.latency_ms}

    def get_usage(self) -> dict:
        return dict(self.usage)

    def get_capabilities(self) -> list[str]:
        return list(self.capabilities)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.disconnect()


def rows_from(data, path: str | None = None) -> list[dict]:
    """Pick a list out of a JSON payload by dot path and normalise it to a list of dicts."""
    for part in filter(None, (path or "").split(".")):
        data = data.get(part) if isinstance(data, dict) else None
    if data is None:
        return []
    if isinstance(data, dict):
        data = [data]
    return [x if isinstance(x, dict) else {"value": x} for x in data]

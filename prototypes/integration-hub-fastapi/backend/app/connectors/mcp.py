"""MCP server over Streamable HTTP (JSON-RPC 2.0; response may be JSON or an SSE stream)."""
import json

from .base import ConnectorError, FetchResult, register
from .http import RestConnector, classify_status

PROTOCOL_VERSION = "2025-06-18"


def parse_jsonrpc(r) -> dict:
    if r.headers.get("content-type", "").startswith("text/event-stream"):
        msgs = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:") and line[5:].strip()]
        msgs = [m for m in msgs if "id" in m]
        if not msgs:
            raise ConnectorError("INVALID_CONFIG", "SSE stream had no JSON-RPC response")
        return msgs[-1]
    try:
        return r.json()
    except ValueError:
        raise ConnectorError("INVALID_CONFIG", "response is not JSON-RPC (not an MCP endpoint?)")


@register
class McpConnector(RestConnector):
    type_key = "mcp"
    capabilities = ("test", "fetch", "schema", "health", "usage")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.session_id = None
        self.server_info = None
        self._id = 0

    def _post(self, payload: dict):
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
             "MCP-Protocol-Version": PROTOCOL_VERSION}
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return self.request("POST", "", json=payload, headers=h)

    def _initialize(self):
        self._id += 1
        r = self._post({"jsonrpc": "2.0", "id": self._id, "method": "initialize", "params": {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "udcp-integration-hub", "version": "0.1.0"}}})
        if r.status_code < 400:
            self.session_id = r.headers.get("mcp-session-id")
        return r

    def rpc(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        r = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})
        if r.status_code >= 400:
            raise ConnectorError(classify_status(r.status_code, r.headers), f"HTTP {r.status_code}: {r.text[:300]}",
                                 r.status_code)
        msg = parse_jsonrpc(r)
        if "error" in msg:
            raise ConnectorError("INVALID_CONFIG", f"MCP error: {msg['error']}")
        return msg.get("result", {})

    def connect(self):
        r = self._initialize()
        if r.status_code >= 400:
            raise ConnectorError(classify_status(r.status_code, r.headers), f"initialize failed: HTTP {r.status_code}",
                                 r.status_code)
        self.server_info = parse_jsonrpc(r).get("result", {}).get("serverInfo")
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def disconnect(self):
        if self.session_id:
            try:
                self.request("DELETE", "", headers={"Mcp-Session-Id": self.session_id})
            except Exception:
                pass  # session cleanup is best-effort; the server expires it anyway
            self.session_id = None

    def _probe(self):
        r = self._initialize()
        self.disconnect()
        return r

    def _verify(self, r):
        try:
            msg = parse_jsonrpc(r)
        except ConnectorError as e:
            return e.message
        if "error" in msg:
            return f"MCP initialize error: {msg['error']}"
        if "protocolVersion" not in msg.get("result", {}):
            return "initialize response missing protocolVersion (not an MCP server?)"
        return None

    def fetch_schema(self):
        with self:
            return {"server": self.server_info, "tools": self.rpc("tools/list").get("tools", [])}

    def fetch(self, params):
        """params: {"tool": name, "arguments": {...}} | {"method": "tools/list" | "resources/list"}."""
        if params.get("tool"):
            res = self.rpc("tools/call", {"name": params["tool"], "arguments": params.get("arguments") or {}})
            rows = []
            for item in res.get("content", []):
                if item.get("type") == "text":
                    try:
                        data = json.loads(item["text"])
                        rows += data if isinstance(data, list) else [data]
                    except ValueError:
                        rows.append({"text": item["text"]})
                else:
                    rows.append(item)
            if res.get("structuredContent") and not rows:
                rows = [res["structuredContent"]]
            return FetchResult([r if isinstance(r, dict) else {"value": r} for r in rows],
                               {"is_error": res.get("isError", False)})
        method = params.get("method", "tools/list")
        key = method.split("/")[0]
        return FetchResult(self.rpc(method).get(key, []))

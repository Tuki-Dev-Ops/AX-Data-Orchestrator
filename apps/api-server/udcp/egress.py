"""Outbound HTTP for connection tests, with SSRF/egress control (security review S1, S5, S6).

- The host is resolved once here; every address must be globally routable unless host:port is on the egress
  allowlist (UDCP_EGRESS_ALLOWLIST="host:port,..."). The request then goes to that exact IP with the original
  Host header and TLS SNI, so a second DNS answer (rebinding) cannot redirect it.
- Redirects are never followed, response bodies are capped, and the resolved IP is never returned to callers.
"""
import ipaddress
import logging
import os
import socket
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

import httpx

logging.getLogger("httpx").setLevel(logging.WARNING)  # INFO lines carry full URLs
logging.getLogger("httpcore").setLevel(logging.WARNING)

MAX_BODY = 64 * 1024
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
DEADLINE = 15.0  # wall clock for the whole exchange; per-read timeouts alone let a trickling server hold a worker
# IPv6 ranges that embed or tunnel to IPv4 (local NAT64, IPv4-compatible, SIIT, 6to4, Teredo): their IPv4 part could be private.
TUNNELS = [ipaddress.ip_network(n) for n in ("64:ff9b:1::/48", "::/96", "::ffff:0:0:0/96", "2002::/16", "2001::/32")]
# Well-known NAT64 prefix (RFC 6052): DNS64 networks answer with these. RFC 6052 forbids embedding non-global IPv4
# here, and we still check the embedded address, so a NAT64 answer is judged exactly like the IPv4 it stands for.
NAT64 = ipaddress.ip_network("64:ff9b::/96")


class Blocked(Exception):
    """Destination not allowed (non-global address, bad scheme). Message is safe to show; no IPs."""


@dataclass
class Reply:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)  # lower-case names


def allowlist() -> set[str]:
    return {x.strip().lower() for x in os.environ.get("UDCP_EGRESS_ALLOWLIST", "").split(",") if x.strip()}


def _global(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        elif any(ip in n for n in TUNNELS):
            return False
    return ip.is_global and not ip.is_multicast


def resolve(url: str) -> tuple[str, str, int, str]:
    """Return (scheme, host, port, pinned ip). Raises Blocked or socket.gaierror."""
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    if u.scheme not in ("https", "http") or not host or u.username or u.password:
        raise Blocked("only http(s) URLs without embedded credentials are allowed")
    port = u.port or (443 if u.scheme == "https" else 80)
    return u.scheme, host, port, pin(host, port, plain=u.scheme == "http")


DNS_TIMEOUT = 5.0


def _lookup(host: str, port: int):
    try:
        return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        return e


def pin(host: str, port: int, *, plain: bool) -> str:
    """Resolve host once and return the IP to connect to. Unencrypted (plain) traffic and non-global
    addresses are only allowed for allowlisted host:port. Raises Blocked or socket.gaierror."""
    allowed = f"{host.lower()}:{port}" in allowlist()
    if plain and not allowed:
        raise Blocked("unencrypted connections are only allowed for allowlisted internal hosts")
    # getaddrinfo ignores our deadlines and a hostile name server can answer slowly: wait at most DNS_TIMEOUT for it
    box: list = []
    t = threading.Thread(target=lambda: box.append(_lookup(host, port)), daemon=True)
    t.start()
    t.join(DNS_TIMEOUT)
    if not box:
        raise socket.gaierror("DNS lookup timed out")
    if isinstance(box[0], BaseException):
        raise box[0]
    infos = box[0]
    ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not allowed and (not ips or not all(_global(ip) for ip in ips)):
        raise Blocked("destination resolves to a private, loopback, link-local or reserved address")
    return str(ips[0])


def get(url: str, headers: dict[str, str]) -> Reply:
    scheme, host, port, ip = resolve(url)
    u = urlsplit(url)
    netloc = (f"[{ip}]" if ":" in ip else ip) + f":{port}"
    pinned = urlunsplit((scheme, netloc, u.path or "/", u.query, ""))
    # httpx timeouts are per operation, so a server trickling its TLS handshake or headers could hold a worker far
    # past DEADLINE. The trace hook hands us the live socket; a timer cuts it when the whole exchange runs over.
    socks: list[socket.socket] = []

    def trace(event: str, info: dict) -> None:
        if event in ("connection.connect_tcp.complete", "connection.start_tls.complete") and info.get("return_value"):
            if (s := info["return_value"].get_extra_info("socket")) is not None:
                socks.append(s)

    def cut() -> None:
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    start = time.monotonic()
    timer = threading.Timer(DEADLINE, cut)
    timer.start()
    try:
        with httpx.Client(follow_redirects=False, timeout=TIMEOUT, trust_env=False) as c:
            clean = {k: v for k, v in headers.items() if k.lower() not in ("host", "accept-encoding")}
            # identity: a few KB of gzip must not inflate past MAX_BODY before the cap can look at it
            req = c.build_request("GET", pinned, headers={**clean, "Host": u.netloc.rsplit("@", 1)[-1],
                                                          "Accept-Encoding": "identity"},
                                  extensions={"sni_hostname": host, "trace": trace})
            r = c.send(req, stream=True)
            try:
                body = b""
                for chunk in r.iter_raw():
                    if time.monotonic() - start > DEADLINE:
                        raise httpx.ReadTimeout("overall deadline exceeded")
                    body += chunk
                    if len(body) >= MAX_BODY:
                        break
                if time.monotonic() - start > DEADLINE:  # the cut ends a close-delimited body as a clean EOF
                    raise httpx.ReadTimeout("overall deadline exceeded")
                return Reply(r.status_code, body[:MAX_BODY], {k.lower(): v for k, v in r.headers.items()})
            finally:
                r.close()
    except httpx.TransportError:
        if time.monotonic() - start >= DEADLINE:  # the timer cut the socket: report it as the timeout it is
            raise httpx.ReadTimeout("overall deadline exceeded") from None
        raise
    finally:
        timer.cancel()

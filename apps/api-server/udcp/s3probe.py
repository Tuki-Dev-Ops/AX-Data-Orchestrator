"""S3-compatible storage connection test: one SigV4-signed ListObjectsV2 (max-keys=1) on the bucket (stage 2b).

The request goes through egress.get (pinned IP, no redirects, capped body), so the signature must cover the exact
Host header egress sends (the URL's netloc). Only the error <Code> is read from the reply; object names never leave.
"""
import hashlib
import hmac
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, quote, urlsplit

from . import egress

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
CODES = {  # S3 error <Code> -> (connection state, error code)
    "InvalidAccessKeyId": ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    "SignatureDoesNotMatch": ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    "ExpiredToken": ("AUTH_FAILED", "AUTH.EXPIRED"),
    "AccessDenied": ("PERMISSION_DENIED", "PERM.DENIED"),
    "AllAccessDisabled": ("PERMISSION_DENIED", "PERM.DENIED"),
    "NoSuchBucket": ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
    "PermanentRedirect": ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"),  # bucket lives in another region
    "AuthorizationHeaderMalformed": ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"),  # usually the wrong region
    "SlowDown": ("RATE_LIMITED", "RATE.LIMITED"),
    "RequestTimeTooSkewed": ("CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),  # server clock far from ours
}


def _h(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def _q(s: str) -> str:
    return quote(s, safe="-_.~")


def sign(method: str, url: str, region: str, access_key: str, secret_key: str,
         now: datetime | None = None) -> dict[str, str]:
    """AWS Signature Version 4 headers for a request with an empty body."""
    u = urlsplit(url)
    amz = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    date = amz[:8]
    headers = {"host": u.netloc, "x-amz-content-sha256": EMPTY_SHA256, "x-amz-date": amz}
    signed = ";".join(sorted(headers))
    query = "&".join(sorted(f"{_q(k)}={_q(v)}" for k, v in parse_qsl(u.query, keep_blank_values=True)))
    canonical = "\n".join([method, quote(u.path or "/", safe="/-_.~"), query,
                           "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, EMPTY_SHA256])
    scope = f"{date}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = _h(_h(_h(_h(("AWS4" + secret_key).encode(), date), region), "s3"), "aws4_request")
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    return {"x-amz-date": amz, "x-amz-content-sha256": EMPTY_SHA256,
            "Authorization": f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed}, "
                             f"Signature={signature}"}


def url(cfg: dict) -> str:
    q = "?list-type=2&max-keys=1"
    if cfg.get("endpoint"):  # S3-compatible service: path-style
        return f"{cfg['endpoint']}/{cfg['bucket']}{q}"
    return f"https://{cfg['bucket']}.s3.{cfg['region']}.amazonaws.com/{q}"  # AWS: virtual-hosted


def probe(cfg: dict, secret: dict) -> egress.Reply:
    target = url(cfg)
    headers = sign("GET", target, cfg["region"], secret["username"], secret["password"])
    try:
        return egress.get(target, headers)
    finally:
        headers.clear()


def classify(status: int | None, body: bytes) -> tuple[str, str | None]:
    if status is not None and 200 <= status < 300:  # a captive portal also says 200: require an S3 listing
        return ("CONNECTED", None) if b"<ListBucketResult" in (body or b"") else \
            ("CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE")
    m = re.search(rb"<Code>([A-Za-z]{1,64})</Code>", body or b"")
    if m and m.group(1).decode() in CODES:
        return CODES[m.group(1).decode()]
    if status in (429, 503):
        return "RATE_LIMITED", "RATE.LIMITED"
    if status == 403:
        return "PERMISSION_DENIED", "PERM.DENIED"
    if status in (301, 307, 404):
        return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
    return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"

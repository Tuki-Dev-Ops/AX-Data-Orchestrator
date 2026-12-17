"""S3-compatible object storage (AWS S3, MinIO)."""
import csv
import io
import json
import time
from urllib.parse import urlparse

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, ConnectTimeoutError, EndpointConnectionError, ReadTimeoutError

from .base import Connector, FetchResult, TestResult, ms_since, network_precheck, register

AUTH_CODES = {"InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidToken", "ExpiredToken", "InvalidClientTokenId"}


@register
class S3Connector(Connector):
    type_key = "s3"
    capabilities = ("test", "fetch", "schema", "health", "usage")

    def validate_config(self):
        errs = [f"missing credential: {k}" for k in ("access_key_id", "secret_access_key") if not self.secret.get(k)]
        if self.endpoint and urlparse(self.endpoint).scheme not in ("http", "https"):
            errs.append("endpoint must be an http(s) URL (empty for AWS)")
        return errs

    def connect(self):
        self.client = boto3.client(
            "s3", endpoint_url=self.endpoint or None, region_name=self.config.get("region") or "us-east-1",
            aws_access_key_id=self.secret["access_key_id"], aws_secret_access_key=self.secret["secret_access_key"],
            config=Config(connect_timeout=self.timeout, read_timeout=self.timeout, retries={"max_attempts": 1},
                          s3={"addressing_style": "path"} if self.endpoint else {}))

    @staticmethod
    def classify(e):
        if isinstance(e, (ConnectTimeoutError, ReadTimeoutError)):
            return "TIMEOUT"
        if isinstance(e, EndpointConnectionError):
            return "CONNECTION_FAILED"
        if isinstance(e, ClientError):
            code = e.response.get("Error", {}).get("Code", "")
            if code in AUTH_CODES:
                return "AUTH_FAILED"
            if code in ("AccessDenied", "AllAccessDisabled", "403"):
                return "PERMISSION_DENIED"
            if code in ("NoSuchBucket", "404", "InvalidBucketName"):
                return "INVALID_CONFIG"
            if code in ("SlowDown", "TooManyRequests", "503"):
                return "RATE_LIMITED"
        return "CONNECTION_FAILED"

    def test_connection(self):
        errs = self.validate_config()
        checks = [{"name": "config", "ok": not errs, "detail": "; ".join(errs) or "valid"}]
        if errs:
            return TestResult("INVALID_CONFIG", "; ".join(errs), checks=checks)
        u = urlparse(self.endpoint or "https://s3.amazonaws.com")
        failed = network_precheck(u.hostname, u.port or (443 if u.scheme == "https" else 80), self.timeout, checks)
        if failed:
            return failed
        t = time.monotonic()
        bucket = self.config.get("bucket")
        try:
            self.connect()
            if bucket:
                self.client.list_objects_v2(Bucket=bucket, MaxKeys=1)
            else:
                self.client.list_buckets()
        except Exception as e:
            result = self.classify(e)
            checks.append({"name": "auth", "ok": result not in ("AUTH_FAILED", "PERMISSION_DENIED"), "detail": str(e)})
            return TestResult(result, str(e), latency_ms=ms_since(t), checks=checks)
        ms = ms_since(t)
        checks += [{"name": "auth", "ok": True, "detail": "signature accepted"},
                   {"name": "permissions", "ok": True, "detail": f"list {'objects in ' + bucket if bucket else 'buckets'}"},
                   {"name": "latency", "ok": True, "detail": f"{ms} ms", "ms": ms}]
        return TestResult("SUCCESS", f"bucket '{bucket}' readable" if bucket else "buckets listable",
                          latency_ms=ms, checks=checks)

    def fetch(self, params):
        """params: bucket?, key? (.json/.jsonl/.csv parsed into rows) or prefix/limit to list objects."""
        self.connect()
        bucket = params.get("bucket") or self.config.get("bucket")
        self.usage["calls"] += 1
        if params.get("key"):
            body = self.client.get_object(Bucket=bucket, Key=params["key"])["Body"].read()
            self.usage["bytes"] += len(body)
            text, key = body.decode("utf-8", "replace"), params["key"].lower()
            if key.endswith(".csv"):
                rows = list(csv.DictReader(io.StringIO(text)))
            elif key.endswith(".jsonl"):
                rows = [json.loads(line) for line in text.splitlines() if line.strip()]
            elif key.endswith(".json"):
                data = json.loads(text)
                rows = data if isinstance(data, list) else [data]
            else:
                rows = [{"key": params["key"], "content": text[:100_000]}]
            return FetchResult([r if isinstance(r, dict) else {"value": r} for r in rows])
        res = self.client.list_objects_v2(Bucket=bucket, Prefix=params.get("prefix", ""),
                                          MaxKeys=min(int(params.get("limit") or 1000), 1000))
        return FetchResult([{"key": o["Key"], "size": o["Size"], "last_modified": o["LastModified"].isoformat(),
                             "etag": o["ETag"].strip('"')} for o in res.get("Contents", [])])

    def fetch_schema(self):
        self.connect()
        return {"buckets": [b["Name"] for b in self.client.list_buckets().get("Buckets", [])]}

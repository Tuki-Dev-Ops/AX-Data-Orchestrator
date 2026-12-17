"""S3-compatible storage connections: SigV4 known-answer vector, then real signed calls to the local SeaweedFS S3."""
import json
import os
from datetime import datetime, timezone

import pytest

import kc
from test_connections import client, run_test, user  # noqa: F401  (user is a fixture)
from test_members import h, workspace
from udcp import s3probe

S3_PORT = os.environ.get("S3_PORT", "18333")
ENDPOINT = f"http://127.0.0.1:{S3_PORT}"
AK, SK, BUCKET = os.environ.get("S3_ACCESS_KEY"), os.environ.get("S3_SECRET_KEY"), os.environ.get("S3_BUCKET_RAW")
needs_stack = pytest.mark.skipif(not (kc.reachable() and AK), reason="SKIPPED: stack or S3 credentials missing")


def test_sigv4_matches_the_aws_documented_example():
    # docs.aws.amazon.com/AmazonS3/latest/API/sig-v4-header-based-auth.html, "GET Bucket (List Objects)"
    hdrs = s3probe.sign("GET", "https://examplebucket.s3.amazonaws.com/?max-keys=2&prefix=J", "us-east-1",
                        "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                        datetime(2013, 5, 24, tzinfo=timezone.utc))
    assert hdrs["Authorization"].endswith(
        "Signature=34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")


def test_aws_default_uses_virtual_hosted_https():
    assert s3probe.url({"endpoint": None, "bucket": "my-bucket", "region": "ap-northeast-2"}) == \
        "https://my-bucket.s3.ap-northeast-2.amazonaws.com/?list-type=2&max-keys=1"


@pytest.fixture
def ws(user, monkeypatch):  # noqa: F811
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{S3_PORT}")
    owner = user()
    return owner, workspace(owner)


def s3(owner, tid, ak, sk, bucket=None, endpoint=ENDPOINT, status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "s3", "name": "s3-" + os.urandom(3).hex(), "config": {"endpoint": endpoint, "bucket": bucket or BUCKET},
        "secret": {"username": ak, "password": sk}})
    assert r.status_code == status, r.text
    return r.json()


@needs_stack
@pytest.mark.parametrize("ak_ok,sk_ok,bucket,state,code", [
    (True, True, None, "CONNECTED", None),
    (True, False, None, "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (False, True, None, "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (True, True, "no-such-bucket-zz", "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
])
def test_real_signed_requests(ws, ak_ok, sk_ok, bucket, state, code):
    owner, tid = ws
    c = s3(owner, tid, AK if ak_ok else "AKIAWRONGWRONGWRONG0", SK if sk_ok else "wrong-secret-" + "x" * 30, bucket)
    assert SK not in json.dumps(c)
    res = run_test(owner, tid, c["id"])
    assert (res["result"], res["error_code"]) == (state, code)


@needs_stack
def test_private_endpoint_blocked_and_config_validated(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    res = run_test(owner, tid, s3(owner, tid, "a", "b", endpoint="https://10.0.0.5")["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")
    s3(owner, tid, "a", "b", endpoint="https://ref.supabase.co/storage/v1/s3")  # a base path is allowed
    s3(owner, tid, "a", "b", bucket="Bad_Bucket", status=422)
    s3(owner, tid, "a", "b", endpoint="https://s3.example.com?", status=422)
    for bad in ("https://s3.example.com/a/../b", "https://s3.example.com/%2e%2e", "https://s3.example.com/a\\b",
                "https://s3.example.com/a b"):
        s3(owner, tid, "a", "b", endpoint=bad, status=422)


@needs_stack
def test_moving_an_aws_bucket_or_region_destroys_the_key(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    c = s3(owner, tid, "a", "b", endpoint=None, bucket="my-bucket")
    r = client.patch(f"/api/v1/connections/{c['id']}", headers=h(owner, tid),
                     json={"config": {"bucket": "someone-elses-bucket"}})
    assert r.json()["state"] == "NOT_CONFIGURED" and r.json()["secret_hint"] is None


def test_error_codes_map_from_the_body():
    body = b"<Error><Code>AccessDenied</Code><Message>x</Message></Error>"
    assert s3probe.classify(403, body) == ("PERMISSION_DENIED", "PERM.DENIED")
    assert s3probe.classify(301, b"<Error><Code>PermanentRedirect</Code></Error>")[1] == "VAL.INVALID_CONFIG"
    assert s3probe.classify(200, b"<html>captive portal</html>") == ("CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE")


@needs_stack
@pytest.mark.parametrize("preset,endpoint,region", [
    ("s3", None, "us-east-1"),
    ("backblaze_b2", "https://s3.us-west-004.backblazeb2.com", "us-west-004"),
    ("gcs", None, None),        # endpoint and region come from the preset
    ("tigris", None, None),
    ("storj", None, None),
    ("oci_object_storage", "https://axaxnpcrorw5.compat.objectstorage.us-ashburn-1.oraclecloud.com", "us-ashburn-1"),
])
def test_real_service_rejects_an_invalid_key(user, preset, endpoint, region):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    cfg = {"bucket": "udcp-probe-zz"} | ({"endpoint": endpoint} if endpoint else {}) | ({"region": region} if region else {})
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": preset, "name": "p", "config": cfg,
        "secret": {"username": "AKIAUDCPINVALID00000", "password": "invalid" * 6}})
    assert r.status_code == 201, r.text
    res = run_test(owner, tid, r.json()["id"])
    if res["result"] in ("TIMEOUT", "CONNECTION_FAILED") and res["error_code"] != "VAL.INVALID_CONFIG":
        pytest.skip(f"SKIPPED: {preset} not reachable from this network ({res['error_code']})")
    assert (res["result"], res["error_code"]) == ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS")


def test_every_preset_is_public_and_complete(user):  # noqa: F811
    from udcp.presets import PRESETS
    listed = {p["key"]: p for p in client.get("/api/v1/connection-presets", headers=h(user())).json()}
    assert set(listed) == set(PRESETS)
    for p in listed.values():
        assert p["name"] and p["category"] and p["kind"] and (p["docs_url"] or p["key"] == "custom_rest")

import logging

from udcp.redact import install, redact

CANARIES = [
    "sk-ant-api03-AAAAAAAAAAAAAAAAAAAA", "ghp_AAAAAAAAAAAAAAAAAAAAAAAA", "AKIAABCDEFGHIJKLMNOP",
    "Bearer abcdefghijklmnop", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlc2ln",
]


def test_redact_patterns():
    for c in CANARIES:
        assert c not in redact(f"value {c} end"), c
    assert "s3cr3t" not in redact("postgresql://user:s3cr3t@host:5432/db")
    assert "s3cr3t" not in redact('{"api_key": "s3cr3t"}')
    assert redact("plain message") == "plain message"


def test_log_record_factory_redacts_args_and_traceback(caplog):
    install()
    log = logging.getLogger("udcp.test")
    with caplog.at_level(logging.INFO):
        log.info("key %s", CANARIES[0])
        try:
            raise ValueError(f"token={CANARIES[1]}")
        except ValueError:
            log.exception("failed")
    assert CANARIES[0] not in caplog.text and CANARIES[1] not in caplog.text

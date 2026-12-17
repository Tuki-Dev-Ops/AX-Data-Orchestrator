"""Provider presets: HTTP APIs checked with one authenticated GET (2a), and kind="postgres"/"mysql" checked by logging in, kind="s3" by one signed list request (2b).

Presets hold no credentials. Endpoints and test paths follow each provider's public API docs (docs_url).
Header names that carry credentials are fixed here, never taken from user config (S7).
"""
PRESETS: dict[str, dict] = {
    "anthropic": dict(name="Anthropic", category="AI", endpoint="https://api.anthropic.com/v1", test_path="/models",
                      auth=["api_key"], key_header="x-api-key", headers={"anthropic-version": "2023-06-01"},
                      key_label="API 키", key_placeholder="sk-ant-…", docs_url="https://docs.anthropic.com/en/api/overview"),
    "openai": dict(name="OpenAI", category="AI", endpoint="https://api.openai.com/v1", test_path="/models",
                   auth=["bearer"], key_label="API 키", key_placeholder="sk-…",
                   docs_url="https://platform.openai.com/docs/api-reference/authentication"),
    "gemini": dict(name="Google Gemini", category="AI", endpoint="https://generativelanguage.googleapis.com/v1beta",
                   test_path="/models", auth=["api_key"], key_header="x-goog-api-key", key_label="API 키",
                   key_placeholder="AIza…", docs_url="https://ai.google.dev/gemini-api/docs/api-key"),
    "github": dict(name="GitHub", category="개발", endpoint="https://api.github.com", test_path="/user",
                   auth=["bearer"], headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                   key_label="개인 액세스 토큰", key_placeholder="github_pat_…",
                   docs_url="https://docs.github.com/en/rest/authentication/authenticating-to-the-rest-api"),
    "notion": dict(name="Notion", category="업무", endpoint="https://api.notion.com/v1", test_path="/users/me",
                   auth=["bearer"], headers={"Notion-Version": "2022-06-28"}, key_label="통합 토큰",
                   key_placeholder="ntn_…", docs_url="https://developers.notion.com/reference/authentication"),
    "slack": dict(name="Slack", category="업무", endpoint="https://slack.com/api", test_path="/auth.test",
                  auth=["bearer"], ok_field="ok", key_label="봇 토큰", key_placeholder="xoxb-…",
                  docs_url="https://api.slack.com/methods/auth.test"),
    "stripe": dict(name="Stripe", category="결제", endpoint="https://api.stripe.com/v1", test_path="/balance",
                   auth=["bearer"], key_label="제한된 API 키", key_placeholder="rk_live_…",
                   docs_url="https://docs.stripe.com/keys"),
    "firecrawl": dict(name="Firecrawl", category="수집", endpoint="https://api.firecrawl.dev",
                      test_path="/v2/team/credit-usage", auth=["bearer"], key_label="API 키", key_placeholder="fc-…",
                      docs_url="https://docs.firecrawl.dev/api-reference/endpoint/credit-usage"),
    "brightdata": dict(name="Bright Data", category="수집", endpoint="https://api.brightdata.com",
                       test_path="/zone/get_active_zones", auth=["bearer"], key_label="API 키", key_placeholder="",
                       docs_url="https://docs.brightdata.com/api-reference/account-management-api/Get_active_Zones"),
    "postgresql": dict(name="PostgreSQL", category="데이터베이스", kind="postgres", endpoint=None, test_path=None,
                       auth=["basic"], key_label="비밀번호", key_placeholder="",
                       docs_url="https://www.postgresql.org/docs/current/libpq-connect.html"),
    "mysql": dict(name="MySQL", category="데이터베이스", kind="mysql", endpoint=None, test_path=None,
                  auth=["basic"], key_label="비밀번호", key_placeholder="",
                  docs_url="https://dev.mysql.com/doc/refman/8.4/en/connecting.html"),
    "s3": dict(name="S3 호환 저장소", category="파일 저장소", kind="s3", endpoint=None, test_path=None,
               auth=["basic"], user_label="액세스 키 ID", key_label="시크릿 키", key_placeholder="",
               docs_url="https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_access-keys.html"),
    "custom_rest": dict(name="직접 입력한 REST API", category="직접 입력", endpoint=None, test_path=None,
                        auth=["api_key", "bearer", "basic", "none"], key_label="키", key_placeholder="", docs_url=None),
}

# Slack-style APIs answer 200 with ok=false; map their error names to connection results.
SLACK_ERRORS = {"invalid_auth": "AUTH_FAILED", "not_authed": "AUTH_FAILED", "token_revoked": "AUTH_FAILED",
                "account_inactive": "AUTH_FAILED", "missing_scope": "PERMISSION_DENIED", "ratelimited": "RATE_LIMITED"}


def public(key: str, p: dict) -> dict:
    return {"key": key, **{k: p.get(k) for k in ("name", "category", "auth", "key_label", "key_placeholder", "docs_url",
                                                 "user_label")},
            "kind": p.get("kind", "http"), "custom": p["endpoint"] is None and "kind" not in p}

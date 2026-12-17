"""Provider presets: HTTP APIs checked with one authenticated GET (2a), and kind="postgres"/"mysql" checked by logging in, kind="s3" by one signed list request, kind="redis" by AUTH+PING,
kind="clickhouse" by SELECT 1 over HTTPS, kind="mongodb" by SCRAM-SHA-256 login + ping,
kind="sqlserver" by a TDS 7.4 login (2b).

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
    "custom_rest": dict(name="직접 입력한 REST API", category="직접 입력", endpoint=None, test_path=None,
                        auth=["api_key", "bearer", "basic", "none"], key_label="키", key_placeholder="", docs_url=None),
}



# ---- protocol families (ADR-0011): one connector per wire protocol, one preset per service --------------------------
# defaults pre-fill the form and fill gaps on save; hints are input examples only. Notes are shown under the form.
def _db(kind: str, name: str, docs: str, port: int, sslmode: str = "verify-full", host: str = "", note: str = "",
        user: str = "", srv: bool = False) -> dict:
    return dict(name=name, category="데이터베이스", kind=kind, endpoint=None, test_path=None, auth=["basic"],
                key_label="비밀번호", key_placeholder="", docs_url=docs,
                defaults={"port": port, "sslmode": sslmode} | ({"srv": True} if srv else {}),
                hints={"host": host, "user": user}, note=note)


def _s3(name: str, docs: str, endpoint: str | None = None, region: str = "us-east-1", hint: str = "",
        note: str = "") -> dict:
    return dict(name=name, category="파일 저장소", kind="s3", endpoint=None, test_path=None, auth=["basic"],
                user_label="액세스 키 ID", key_label="시크릿 키", key_placeholder="", docs_url=docs,
                defaults={"endpoint": endpoint, "region": region}, hints={"endpoint": hint or endpoint or ""}, note=note)


PRESETS |= {
    # SQL Server TDS 7.4: PRELOGIN + LOGIN7 (TLS inside the TDS handshake) on our own pinned socket
    "sqlserver": _db("sqlserver", "SQL Server", "https://learn.microsoft.com/sql/database-engine/configure-windows/configure-sql-server-encryption",
                     1433, host="sql.example.com", user="sa"),
    "azure_sql": _db("sqlserver", "Azure SQL Database", "https://learn.microsoft.com/azure/azure-sql/database/connect-query-content-reference-guide",
                     1433, host="myserver.database.windows.net",
                     note="서버의 네트워킹 설정에서 이 서버의 IP를 방화벽 규칙에 추가해야 해요. 데이터베이스 이름을 꼭 넣으세요."),
    # MongoDB wire protocol: SCRAM-SHA-256 login + ping over OP_MSG on our own pinned socket
    "mongodb": _db("mongodb", "MongoDB", "https://www.mongodb.com/docs/manual/core/security-scram/", 27017,
                   host="mongo.example.com"),
    "mongodb_atlas": _db("mongodb", "MongoDB Atlas", "https://www.mongodb.com/docs/atlas/connect-to-database-deployment/",
                         27017, host="cluster0.xxxxx.mongodb.net", srv=True,
                         note="Atlas의 mongodb+srv:// 주소에서 @ 뒤의 클러스터 주소만 넣으세요. Network Access에 이 서버의 IP를 허용해야 해요."),
    "ferretdb": _db("mongodb", "FerretDB", "https://docs.ferretdb.io/security/authentication/", 27017,
                    host="ferretdb.example.com"),
    # Redis protocol (RESP): AUTH + PING over our own pinned socket
    "redis": _db("redis", "Redis", "https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/", 6379,
                 host="redis.example.com", user="default"),
    "upstash_redis": _db("redis", "Upstash Redis", "https://upstash.com/docs/redis/howto/connectwithupstashredis", 6379,
                         host="xxx-12345.upstash.io", user="default",
                         note="Upstash 콘솔의 Endpoint와 Password를 쓰세요. TLS가 기본으로 켜져 있어요."),
    "valkey": _db("redis", "Valkey", "https://valkey.io/topics/acl/", 6379, host="valkey.example.com", user="default"),
    "aiven_valkey": _db("redis", "Aiven for Valkey", "https://aiven.io/docs/products/valkey/howto/connect-python", 0,
                        host="valkey-xxx.aivencloud.com", user="default",
                        note="포트는 서비스마다 달라요. 인증서 확인이 실패하면 Aiven 콘솔의 CA 인증서를 넣어 주세요."),
    # ClickHouse HTTP interface: SELECT 1 through the shared egress client
    "clickhouse": _db("clickhouse", "ClickHouse", "https://clickhouse.com/docs/interfaces/http", 8443,
                      host="clickhouse.example.com", user="default"),
    "clickhouse_cloud": _db("clickhouse", "ClickHouse Cloud", "https://clickhouse.com/docs/cloud/connect-to-clickhouse", 8443,
                            host="xxxx.ap-northeast-1.aws.clickhouse.cloud", user="default",
                            note="콘솔의 Connect에서 HTTPS 정보를 쓰세요. 무료 체험 서비스도 같은 방식으로 연결돼요."),
    # PostgreSQL wire
    "postgresql": _db("postgres", "PostgreSQL", "https://www.postgresql.org/docs/current/libpq-connect.html", 5432,
                      host="db.example.com"),
    "neon": _db("postgres", "Neon", "https://neon.com/docs/connect/connect-securely", 5432,
                host="ep-xxx-123456.ap-southeast-1.aws.neon.tech"),
    "supabase_db": _db("postgres", "Supabase (Postgres)",
                       "https://supabase.com/docs/guides/database/connecting-to-postgres", 5432, "require",
                       host="aws-0-ap-northeast-2.pooler.supabase.com", user="postgres.<프로젝트 ref>",
                       note="Supavisor(풀러) 주소를 쓰세요. 직접 연결 주소는 IPv6 전용이에요. Supabase는 자체 CA를 써서 "
                            "기본값이 '암호화만'이에요. 대시보드의 CA 인증서를 넣으면 인증서까지 확인해요."),
    "aiven_pg": _db("postgres", "Aiven for PostgreSQL", "https://aiven.io/docs/products/postgresql/howto/list-code-samples",
                    0, "require", host="pg-xxx.aivencloud.com",
                    note="포트는 서비스마다 달라요. Aiven 콘솔의 CA 인증서를 넣으면 인증서까지 확인해요."),
    "cockroachdb": _db("postgres", "CockroachDB Cloud",
                       "https://www.cockroachlabs.com/docs/cockroachcloud/connect-to-your-cluster", 26257,
                       host="xxx.aws-ap-southeast-1.cockroachlabs.cloud"),
    "yugabytedb": _db("postgres", "YugabyteDB Aeon", "https://docs.yugabyte.com/preview/yugabyte-cloud/cloud-connect/",
                      5433, "require", host="xxx.aws.yugabyte.cloud",
                      note="클러스터의 CA 인증서(root.crt)를 넣으면 인증서까지 확인해요."),
    # MySQL wire
    "mysql": _db("mysql", "MySQL", "https://dev.mysql.com/doc/refman/8.4/en/connecting.html", 3306,
                 host="db.example.com"),
    "mariadb": _db("mysql", "MariaDB", "https://mariadb.com/docs/server/connect/", 3306, host="db.example.com"),
    "tidb": _db("mysql", "TiDB Cloud", "https://docs.pingcap.com/tidbcloud/secure-connections-to-serverless-clusters",
                4000, host="gateway01.ap-northeast-1.prod.aws.tidbcloud.com", user="<prefix>.root"),
    "aiven_mysql": _db("mysql", "Aiven for MySQL", "https://aiven.io/docs/products/mysql/howto/connect-with-python",
                       0, host="mysql-xxx.aivencloud.com",
                       note="포트는 서비스마다 달라요. Aiven은 자체 CA를 써서 Aiven 콘솔의 CA 인증서를 꼭 넣어야 해요."),
    # S3 API
    "s3": _s3("AWS S3", "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_access-keys.html",
              region="ap-northeast-2", note="엔드포인트를 비워 두면 AWS S3로 연결해요."),
    "cloudflare_r2": _s3("Cloudflare R2", "https://developers.cloudflare.com/r2/api/s3/tokens/", region="auto",
                         hint="https://<계정 ID>.r2.cloudflarestorage.com"),
    "backblaze_b2": _s3("Backblaze B2", "https://www.backblaze.com/docs/cloud-storage-s3-compatible-api",
                        region="us-west-004", hint="https://s3.us-west-004.backblazeb2.com",
                        note="엔드포인트와 리전은 버킷 상세 화면에 나와요."),
    "tigris": _s3("Tigris", "https://www.tigrisdata.com/docs/sdks/s3/", "https://t3.storage.dev", "auto"),
    "gcs": _s3("Google Cloud Storage", "https://cloud.google.com/storage/docs/interoperability",
               "https://storage.googleapis.com", "auto", note="Cloud Storage 설정의 상호 운용성 탭에서 HMAC 키를 만드세요."),
    "supabase_storage": _s3("Supabase Storage", "https://supabase.com/docs/guides/storage/s3/authentication",
                            region="ap-northeast-2", hint="https://<프로젝트 ref>.supabase.co/storage/v1/s3"),
    "storj": _s3("Storj", "https://storj.dev/dcs/api/s3/s3-compatible-gateway", "https://gateway.storjshare.io"),
    "oci_object_storage": _s3("Oracle Cloud Object Storage",
                              "https://docs.oracle.com/iaas/Content/Object/Tasks/s3compatibleapi.htm",
                              region="ap-seoul-1", hint="https://<네임스페이스>.compat.objectstorage.ap-seoul-1.oraclecloud.com"),
    "wasabi": _s3("Wasabi", "https://docs.wasabi.com/docs/what-are-the-service-urls-for-wasabi-s-different-storage-regions",
                  "https://s3.wasabisys.com"),
    "minio": _s3("MinIO (직접 운영)", "https://min.io/docs/minio/linux/developers/python/minio-py.html",
                 hint="https://minio.example.com"),
}

# Slack-style APIs answer 200 with ok=false; map their error names to connection results.
SLACK_ERRORS = {"invalid_auth": "AUTH_FAILED", "not_authed": "AUTH_FAILED", "token_revoked": "AUTH_FAILED",
                "account_inactive": "AUTH_FAILED", "missing_scope": "PERMISSION_DENIED", "ratelimited": "RATE_LIMITED"}


def public(key: str, p: dict) -> dict:
    return {"key": key, **{k: p.get(k) for k in ("name", "category", "auth", "key_label", "key_placeholder", "docs_url",
                                                 "user_label", "defaults", "hints", "note")},
            "kind": p.get("kind", "http"), "custom": p["endpoint"] is None and "kind" not in p}

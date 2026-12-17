import type { IconName } from '../../lib/icons'

// Services with a preset whose protocol (PG, MySQL, SQL Server, MongoDB, Redis, ClickHouse, S3, REST) is verified against real servers by the test suite;
// per-service live calls are not all verified (R2, Wasabi, hosted DBs: see progress.md). Protocol shown = how, not just who.
export const PG = ['PostgreSQL', 'Neon', 'Supabase', 'CockroachDB', 'YugabyteDB', 'Aiven']
export const MYSQL = ['MySQL', 'MariaDB', 'TiDB Cloud']
export const S3 = ['AWS S3', 'Cloudflare R2', 'Backblaze B2', 'Google Cloud Storage', 'Tigris', 'Storj', 'Oracle Object Storage', 'MinIO']
export const REDIS = ['Redis', 'Upstash Redis', 'Valkey', 'Aiven for Valkey']
export const CLICKHOUSE = ['ClickHouse', 'ClickHouse Cloud']
export const MONGO = ['MongoDB', 'MongoDB Atlas', 'FerretDB']
export const MSSQL = ['SQL Server', 'Azure SQL Database']
export const AI = ['Anthropic', 'OpenAI', 'Google Gemini']
export const WORK = ['GitHub', 'Notion', 'Slack', 'Stripe', 'Firecrawl', 'Bright Data']
export const SOON = ['GraphQL', '웹훅', 'MCP', 'Oracle Database', 'Elasticsearch']
export type Service = [name: string, how: string, icon: IconName]
export const DATA: Service[] = [...PG.map((n): Service => [n, 'PostgreSQL 방식', 'db']), ...MYSQL.map((n): Service => [n, 'MySQL 방식', 'db']), ...MSSQL.map((n): Service => [n, 'SQL Server 방식', 'db']), ...MONGO.map((n): Service => [n, 'MongoDB 방식', 'db']), ...REDIS.map((n): Service => [n, 'Redis 방식', 'db']), ...CLICKHOUSE.map((n): Service => [n, 'ClickHouse HTTP', 'db']), ...S3.map((n): Service => [n, 'S3 호환 저장소', 'box'])]
export const APIS: Service[] = [['REST API 직접 입력', '어떤 REST API든', 'code'], ...AI.map((n): Service => [n, 'AI API', 'spark']), ...WORK.map((n): Service => [n, 'REST API', 'plug'])]
export const TOTAL = DATA.length + APIS.length

export const PRODUCTS = [
  { to: '/services/connect', title: '데이터 연결', desc: 'API·데이터베이스·파일 저장소를 한곳에', icon: 'plug', live: true },
  { to: '/services/agent', title: 'AI Agent', desc: '말로 요청하면 가공 방법을 제안해요', icon: 'spark', live: false },
  { to: '/services/automation', title: '데이터 가공 자동화', desc: '정한 때마다 모으고 정리해서 보내요', icon: 'refresh', live: false },
] as const
export const LINKS = [['/integrations', '연결 서비스'], ['/security', '보안']] as const

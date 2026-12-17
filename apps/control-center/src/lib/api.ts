import { auth } from './auth'

// Common error model (docs/architecture/05): operators see error_message (Korean) and the trace id.
export type Problem = { error_code: string; error_message: string; recovery_action: string; trace_id: string }
export class ApiError extends Error {
  readonly problem: Problem
  constructor(problem: Problem) {
    super(problem.error_message)
    this.problem = problem
  }
}

export type Membership = { tenant_id: string; slug: string; name: string; role: Role }
export type Role = 'owner' | 'admin' | 'editor' | 'viewer'
export type Me = { sub: string; email: string | null; memberships: Membership[] }
export type Member = { user_sub: string; email: string | null; role: Role; created_at: string }
export type Invitation = { id: string; email: string; role: Role; created_at: string; expires_at: string }
export type AuditEvent = {
  seq: number; occurred_at: string; actor_sub: string | null; action: string
  target_type: string | null; target_id: string | null; detail: Record<string, unknown>
}
export type ConnState = 'NOT_CONFIGURED' | 'CONFIGURED' | 'CONNECTED' | 'DEGRADED' | 'AUTH_FAILED' | 'CONNECTION_FAILED'
  | 'TIMEOUT' | 'RATE_LIMITED' | 'PERMISSION_DENIED' | 'DISABLED'
export type TestResult = { result: ConnState; error_code: string | null; http_status: number | null; latency_ms: number; at: string; superseded?: boolean }
export type Connection = {
  id: string; preset: string; name: string; auth_type: AuthType; config: Record<string, unknown>; state: ConnState
  last_test: TestResult | null; secret_hint: string | null; secret_version: number | null; created_at: string
}
export type AuthType = 'api_key' | 'bearer' | 'basic' | 'none'
export type Preset = {
  key: string; name: string; category: string; auth: AuthType[]; key_label: string; key_placeholder: string
  docs_url: string | null; custom: boolean; kind: 'http' | 'postgres' | 'mysql' | 's3' | 'redis' | 'clickhouse' | 'mongodb' | 'sqlserver'; user_label?: string | null
  defaults?: { port?: number; sslmode?: string; endpoint?: string | null; region?: string; srv?: boolean } | null
  hints?: { host?: string; user?: string; endpoint?: string } | null; note?: string | null
}
export type AuditPage = { chain_intact: boolean; first_broken_seq: number | null; events: AuditEvent[] }

export async function api<T>(path: string, init: RequestInit & { tenant?: string } = {}): Promise<T> {
  const user = await auth.getUser()
  const headers = new Headers(init.headers)
  if (user) headers.set('Authorization', `Bearer ${user.access_token}`)
  if (init.tenant) headers.set('X-Tenant-Id', init.tenant)
  if (init.body) headers.set('Content-Type', 'application/json')
  const r = await fetch(`/api/v1${path}`, { ...init, headers })
  if (r.status === 204) return undefined as T
  const body = await r.json().catch(() => null)
  if (!r.ok) {
    throw new ApiError(body?.error_code ? body : {
      error_code: 'NET.UNREACHABLE', error_message: 'API 서버에 연결할 수 없습니다.',
      recovery_action: 'RETRY_BACKOFF', trace_id: r.headers.get('x-trace-id') ?? '',
    })
  }
  return body as T
}

import { useCallback, useEffect, useState } from 'react'
import { api, type AuthType, type Connection, type Preset, type Role, type TestResult } from '../lib/api'
import { Dialog } from '../lib/dialog'
import { BRANDS } from '../lib/brands'
import { BrandMark, Icon } from '../lib/icons'
import { ago, RESULT_TEXT, STATE } from '../lib/labels'
import { Avatar, btn, Card, Chip, ErrorBox, Field, input, PageTitle, select } from '../lib/ui'

const AUTH_KO: Record<AuthType, string> = { api_key: 'API 키 (헤더)', bearer: 'Bearer 토큰', basic: '아이디와 비밀번호', none: '인증 없음' }

export function Sources({ tenant, role }: { tenant: string; role: Role }) {
  const [list, setList] = useState<Connection[] | null>(null)
  const [presets, setPresets] = useState<Preset[]>([])
  const [error, setError] = useState<unknown>(null)
  const [adding, setAdding] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const [rotating, setRotating] = useState<Connection | null>(null)
  const [deleting, setDeleting] = useState<Connection | null>(null)
  const [testing, setTesting] = useState<string | null>(null)
  const [results, setResults] = useState<Record<string, TestResult>>({})
  const canEdit = role !== 'viewer'

  const load = useCallback(() => api<Connection[]>('/connections', { tenant }).then(setList, setError), [tenant])
  useEffect(() => {
    void load()
    api<Preset[]>('/connection-presets').then(setPresets, setError)
  }, [load])

  const presetName = (k: string) => presets.find((p) => p.key === k)?.name ?? k

  async function check(c: Connection) {
    setTesting(c.id)
    setError(null)
    try {
      const r = await api<TestResult>(`/connections/${c.id}/test`, { tenant, method: 'POST' })
      setResults((m) => ({ ...m, [c.id]: r }))
      await load()
    } catch (e) {
      setError(e)
    } finally {
      setTesting(null)
    }
  }

  return (
    <>
      <PageTitle title="데이터 연결" sub="연결에 쓴 키는 암호화해서 보관하고, 다시 보여 주지 않아요."
        action={canEdit && <button className={btn('primary', 'md')} onClick={() => setAdding(true)}><Icon name="plus" className="size-5" />데이터 연결</button>} />
      <ErrorBox error={error} />

      {list && list.length === 0 ? (
        <Card className="py-16 text-center">
          <p className="text-[19px] font-bold">아직 연결한 데이터가 없어요</p>
          <p className="mt-2 text-[15px] text-sub">API, PostgreSQL·MySQL·SQL Server·MongoDB·Redis·ClickHouse, S3 호환 저장소를 연결하면 한곳에 모아 원하는 표로 가공할 수 있어요.</p>
          {canEdit && <button className={`${btn('primary', 'lg')} mt-8`} onClick={() => setAdding(true)}>첫 데이터 연결하기</button>}
        </Card>
      ) : (
        <Card className="p-2 md:p-2">
          <ul>
            {(list ?? []).map((c) => {
              const [label, tone] = STATE[c.state]
              const expanded = open === c.id
              const r = results[c.id]
              return (
                <li key={c.id} className="rounded-[18px] transition-colors hover:bg-grey-50">
                  <button className="flex w-full items-center gap-4 px-4 py-4 text-left" aria-expanded={expanded}
                    onClick={() => setOpen(expanded ? null : c.id)}>
                    <Mark name={presetName(c.preset)} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[17px] font-semibold">{c.name}</span>
                      <span className="block truncate text-[14px] text-sub">
                        {presetName(c.preset)}{c.secret_hint && ` · ${c.secret_hint}`}
                        {c.last_test && ` · ${ago(c.last_test.at)} 확인`}
                      </span>
                    </span>
                    <Chip tone={tone}>{label}</Chip>
                    <Icon name="chevron" className={`size-5 text-grey-400 transition-transform ${expanded ? 'rotate-90' : ''}`} />
                  </button>
                  {expanded && (
                    <div className="px-4 pb-5 pl-[72px]">
                      {r && (
                        <p role="status" className={`mb-4 text-[15px] font-medium ${r.result === 'CONNECTED' ? 'text-ok' : 'text-err'}`}>
                          {r.superseded ? '확인하는 동안 키가 바뀌었어요. 다시 확인해 주세요.' : RESULT_TEXT[r.result]}
                          {r.result === 'CONNECTED' && ` · ${r.latency_ms}ms`}
                        </p>
                      )}
                      {canEdit ? (
                        <div className="flex flex-wrap gap-2">
                          <button className={btn('weak', 'sm')} disabled={testing === c.id || c.state === 'NOT_CONFIGURED'} onClick={() => void check(c)}>
                            {testing === c.id ? '확인하는 중…' : '연결 확인'}
                          </button>
                          {c.auth_type !== 'none' && <button className={btn('grey', 'sm')} onClick={() => setRotating(c)}>키 바꾸기</button>}
                          <button className={btn('danger', 'sm')} onClick={() => setDeleting(c)}>삭제</button>
                        </div>
                      ) : <p className="text-[14px] text-sub">뷰어는 연결을 볼 수만 있어요.</p>}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </Card>
      )}

      <AddDialog open={adding} presets={presets} tenant={tenant} onClose={() => setAdding(false)}
        onDone={(id, r) => { setAdding(false); setOpen(id); setResults((m) => ({ ...m, [id]: r })); void load() }} />
      <RotateDialog conn={rotating} tenant={tenant} onClose={() => setRotating(null)}
        onDone={() => { setRotating(null); void load() }} />
      <Dialog open={!!deleting} onClose={() => setDeleting(null)} title={`${deleting?.name ?? ''} 연결을 삭제할까요?`}>
        <p className="text-[16px] leading-relaxed text-body">저장된 키를 바로 파기해요. 되돌릴 수 없어요.</p>
        <div className="mt-7 grid grid-cols-2 gap-2">
          <button className={btn('grey', 'lg')} onClick={() => setDeleting(null)}>취소</button>
          <button className={btn('primary', 'lg')} onClick={async () => {
            try { await api(`/connections/${deleting!.id}`, { tenant, method: 'DELETE' }) } catch (e) { setError(e) }
            setDeleting(null)
            void load()
          }}>삭제하기</button>
        </div>
      </Dialog>
    </>
  )
}

type Secret = { value?: string; username?: string; password?: string }

function SecretFields({ auth, label, placeholder, value, onChange, userLabel, userHint }:
  { auth: AuthType; label: string; placeholder: string; value: Secret; onChange: (s: Secret) => void; userLabel?: string | null; userHint?: string }) {
  const common = { className: input, autoComplete: 'off', spellCheck: false, required: true }
  if (auth === 'none') return null
  if (auth === 'basic') {
    return (
      <>
        <Field label={userLabel ?? '아이디'}><input {...common} placeholder={userHint} autoComplete="off" value={value.username ?? ''} onChange={(e) => onChange({ ...value, username: e.target.value })} /></Field>
        <Field label={userLabel ? label : '비밀번호'} hint={userLabel ? '저장한 뒤에는 다시 보여 드리지 않아요.' : undefined}><input {...common} type="password" autoComplete="new-password" value={value.password ?? ''} onChange={(e) => onChange({ ...value, password: e.target.value })} /></Field>
      </>
    )
  }
  return (
    <Field label={label} hint="저장한 뒤에는 다시 보여 드리지 않아요.">
      <input {...common} type="password" autoComplete="new-password" placeholder={placeholder}
        value={value.value ?? ''} onChange={(e) => onChange({ value: e.target.value })} />
    </Field>
  )
}

function AddDialog({ open, presets, tenant, onClose, onDone }:
  { open: boolean; presets: Preset[]; tenant: string; onClose: () => void; onDone: (id: string, r: TestResult) => void }) {
  const [preset, setPreset] = useState<Preset | null>(null)
  const [name, setName] = useState('')
  const [auth, setAuth] = useState<AuthType>('bearer')
  const [secret, setSecret] = useState<Secret>({})
  const [cfg, setCfg] = useState({ endpoint: '', test_path: '/', header_name: 'X-API-Key' })
  const [db, setDb] = useState({ host: '', port: '5432', database: '', sslmode: 'verify-full', ca_pem: '', srv: false })
  const [s3, setS3] = useState({ endpoint: '', bucket: '', region: 'ap-northeast-2' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  function reset() { setPreset(null); setSecret({}); setError(null); setBusy(false) }
  function pick(p: Preset) {
    const d = p.defaults ?? {}
    setPreset(p); setName(p.name); setAuth(p.auth[0]); setSecret({})
    setDb({ host: '', port: d.port ? String(d.port) : '', database: '', sslmode: d.sslmode ?? 'verify-full', ca_pem: '', srv: !!d.srv })
    setS3({ endpoint: d.endpoint ?? '', bucket: '', region: d.region ?? 'us-east-1' })
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!preset) return
    setBusy(true)
    setError(null)
    try {
      const config = preset.kind === 's3'
        ? { bucket: s3.bucket, region: s3.region, ...(s3.endpoint ? { endpoint: s3.endpoint } : {}) }
        : preset.kind !== 'http'
        ? { host: db.host, ...(db.srv ? {} : { port: Number(db.port) }), sslmode: db.sslmode, ...(preset.kind === 'mongodb' ? { srv: db.srv } : {}), ...(preset.kind !== 'redis' && db.database ? { database: db.database } : {}), ...(db.ca_pem.trim() ? { ca_pem: db.ca_pem } : {}) }
        : preset.custom
          ? { endpoint: cfg.endpoint, test_path: cfg.test_path, ...(auth === 'api_key' ? { header_name: cfg.header_name } : {}) }
          : {}
      const c = await api<Connection>('/connections', { tenant, method: 'POST', body: JSON.stringify({
        preset: preset.key, name, auth_type: auth, config, ...(auth !== 'none' ? { secret } : {}) }) })
      setSecret({})
      const r = await api<TestResult>(`/connections/${c.id}/test`, { tenant, method: 'POST' })
      reset()
      onDone(c.id, r)
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  const groups = [...new Set(presets.map((p) => p.category))]
  return (
    <Dialog open={open} onClose={() => { reset(); onClose() }} title={preset ? `${preset.name} 연결` : '어떤 서비스를 연결할까요?'}>
      {!preset ? (
        <div className="-mx-3 max-h-[60vh] overflow-y-auto">
          {groups.map((g) => (
            <div key={g} className="mb-3">
              <p className="px-3 pb-1 text-[13px] font-semibold text-sub">{g}</p>
              {presets.filter((p) => p.category === g).map((p) => (
                <button key={p.key} onClick={() => pick(p)} className="flex w-full items-center gap-3.5 rounded-2xl px-3 py-3 text-left hover:bg-grey-50">
                  <Mark name={p.name} /><span className="flex-1 text-[16px] font-semibold">{p.name}</span>
                  <Icon name="chevron" className="size-5 text-grey-400" />
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <form onSubmit={submit} className="grid gap-5">
          <Field label="이름" hint="워크스페이스 안에서 이 연결을 부를 이름이에요.">
            <input className={input} value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} />
          </Field>
          {preset.custom && (
            <>
              <Field label="API 주소" hint="https로 시작하는 기본 주소예요.">
                <input className={input} type="url" placeholder="https://api.example.com" value={cfg.endpoint}
                  onChange={(e) => setCfg({ ...cfg, endpoint: e.target.value })} required />
              </Field>
              <Field label="연결 확인에 쓸 경로" hint="키가 맞으면 200을 돌려주는 GET 경로를 적어 주세요.">
                <input className={input} value={cfg.test_path} onChange={(e) => setCfg({ ...cfg, test_path: e.target.value })} required pattern="^/.*" />
              </Field>
              <Field label="인증 방식">
                <select className={`${select} h-14 rounded-2xl text-[17px]`} value={auth} onChange={(e) => { setAuth(e.target.value as AuthType); setSecret({}) }}>
                  {preset.auth.map((a) => <option key={a} value={a}>{AUTH_KO[a]}</option>)}
                </select>
              </Field>
              {auth === 'api_key' && (
                <Field label="키를 넣을 헤더 이름">
                  <input className={input} value={cfg.header_name} onChange={(e) => setCfg({ ...cfg, header_name: e.target.value })} required pattern="^[A-Za-z0-9-]+$" />
                </Field>
              )}
            </>
          )}
          {preset.kind === 's3' && (
            <>
              <Field label="버킷 이름">
                <input className={input} value={s3.bucket} spellCheck={false} onChange={(e) => setS3({ ...s3, bucket: e.target.value })} required pattern="^[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9]$" />
              </Field>
              <Field label="리전" hint="AWS가 아니면 서비스가 안내한 값을 적어 주세요.">
                <input className={input} value={s3.region} spellCheck={false} onChange={(e) => setS3({ ...s3, region: e.target.value })} required pattern="^[a-z0-9\-]{2,30}$" />
              </Field>
              <Field label="엔드포인트 (선택)" hint="AWS S3면 비워 두세요. 다른 S3 호환 서비스는 기본 주소를 적어 주세요.">
                <input className={input} type="url" placeholder={preset.hints?.endpoint || 'https://s3.example.com'} value={s3.endpoint} onChange={(e) => setS3({ ...s3, endpoint: e.target.value })} />
              </Field>
            </>
          )}
          {['postgres', 'mysql', 'redis', 'clickhouse', 'mongodb', 'sqlserver'].includes(preset.kind) && (
            <>
              {preset.kind === 'mongodb' && (
                <label className="flex cursor-pointer items-center gap-3 rounded-2xl bg-grey-50 px-4 py-3 text-[15px] text-body">
                  <input type="checkbox" className="size-5 accent-[var(--color-primary)]" checked={db.srv} onChange={(e) => setDb({ ...db, srv: e.target.checked })} />
                  <span><span className="font-semibold">mongodb+srv 주소</span> · 클러스터 주소만 넣으면 DNS로 서버와 포트를 찾아요.</span>
                </label>
              )}
              <div className={db.srv ? 'grid' : 'grid grid-cols-[1fr_7rem] gap-3'}>
                <Field label="호스트" hint={db.srv ? '예: cluster0.xxxxx.mongodb.net' : '데이터베이스 서버 주소예요.'}>
                  <input className={input} placeholder={preset.hints?.host || 'db.example.com'} value={db.host} spellCheck={false}
                    onChange={(e) => setDb({ ...db, host: e.target.value })} required pattern="^[A-Za-z0-9](?:[A-Za-z0-9.\-]*[A-Za-z0-9])?$" />
                </Field>
                {!db.srv && (
                  <Field label="포트">
                    <input className={input} inputMode="numeric" value={db.port} onChange={(e) => setDb({ ...db, port: e.target.value })} required pattern="^[0-9]{1,5}$" />
                  </Field>
                )}
              </div>
              {preset.kind !== 'redis' && (
                <Field label={preset.kind === 'mongodb' ? '인증 데이터베이스 (선택)' : ['clickhouse', 'sqlserver'].includes(preset.kind) ? '데이터베이스 이름 (선택)' : '데이터베이스 이름'}
                  hint={preset.kind === 'mongodb' ? '사용자를 만든 데이터베이스예요. 비워 두면 admin으로 확인해요.' : preset.kind === 'clickhouse' ? '비워 두면 default 데이터베이스로 확인해요.' : preset.kind === 'sqlserver' ? '비워 두면 master로 확인해요. Azure SQL은 데이터베이스 이름을 넣어 주세요.' : undefined}>
                  <input className={input} value={db.database} spellCheck={false} placeholder={preset.kind === 'mongodb' ? 'admin' : preset.kind === 'clickhouse' ? 'default' : preset.kind === 'sqlserver' ? 'master' : undefined}
                    onChange={(e) => setDb({ ...db, database: e.target.value })} required={!['clickhouse', 'mongodb', 'sqlserver'].includes(preset.kind)} maxLength={63} />
                </Field>
              )}
              <Field label="보안 연결" hint={preset.kind === 'redis' || preset.kind === 'mongodb' ? '로그인과 ping만 보내고, 데이터는 읽거나 바꾸지 않아요.' : preset.kind === 'clickhouse' ? 'SELECT 1만 보내고, 데이터는 읽거나 바꾸지 않아요.' : '읽기 전용으로 로그인만 확인하고, 데이터는 바꾸지 않아요.'}>
                <select className={`${select} h-14 rounded-2xl text-[17px]`} value={db.sslmode} onChange={(e) => setDb({ ...db, sslmode: e.target.value })}>
                  <option value="verify-full">인증서까지 확인 (권장)</option>
                  {preset.kind === 'postgres' && <option value="require">암호화만</option>}
                  <option value="disable">암호화 안 함 (허용된 내부 주소만)</option>
                </select>
              </Field>
              {db.sslmode !== 'disable' && preset.kind !== 'clickhouse' && (
                <details className="rounded-2xl bg-grey-50 px-4 py-3">
                  <summary className="cursor-pointer text-[15px] font-semibold text-body">자체 CA 인증서 (선택)</summary>
                  <p className="mt-2 text-[13px] leading-relaxed text-sub">서비스가 자체 CA를 쓰면 콘솔에서 받은 CA 인증서(PEM)를 붙여 넣으세요. 공개 정보라 키처럼 숨기지 않아요.</p>
                  <textarea className={`${input} mt-2 h-28 py-3 font-mono text-[12px]`} spellCheck={false} placeholder="-----BEGIN CERTIFICATE-----"
                    value={db.ca_pem} onChange={(e) => setDb({ ...db, ca_pem: e.target.value })} maxLength={6000} />
                </details>
              )}
            </>
          )}
          {preset.note && <p className="rounded-2xl bg-grey-50 px-4 py-3 text-[14px] leading-relaxed text-body">{preset.note}</p>}
          <SecretFields auth={auth} label={preset.key_label} placeholder={preset.key_placeholder} value={secret} onChange={setSecret} userLabel={preset.user_label} userHint={preset.hints?.user || undefined} />
          {preset.docs_url && (
            <a href={preset.docs_url} target="_blank" rel="noreferrer" className="w-fit text-[14px] font-semibold text-primary-text hover:underline">
              {preset.kind !== 'http' ? '연결 설정 안내' : '키는 어디서 받나요?'}
            </a>
          )}
          <ErrorBox error={error} />
          <div className="mt-2 grid grid-cols-[auto_1fr] gap-2">
            <button type="button" className={btn('grey', 'lg')} onClick={() => setPreset(null)}>이전</button>
            <button className={btn('primary', 'lg')} disabled={busy}>{busy ? '연결 확인 중…' : '저장하고 연결 확인'}</button>
          </div>
        </form>
      )}
    </Dialog>
  )
}

function RotateDialog({ conn, tenant, onClose, onDone }: { conn: Connection | null; tenant: string; onClose: () => void; onDone: () => void }) {
  const [secret, setSecret] = useState<Secret>({})
  const [error, setError] = useState<unknown>(null)
  const close = () => { setSecret({}); setError(null); onClose() }
  return (
    <Dialog open={!!conn} onClose={close} title="새 키로 바꿀까요?">
      {conn && (
        <form className="grid gap-5" onSubmit={async (e) => {
          e.preventDefault()
          try {
            await api(`/connections/${conn.id}/secret`, { tenant, method: 'PUT', body: JSON.stringify({ secret }) })
            setSecret({})
            onDone()
          } catch (err) { setError(err) }
        }}>
          <p className="text-[15px] leading-relaxed text-body">새 키를 저장하면 이전 키는 더 이상 쓰지 않아요. 저장한 뒤 연결을 다시 확인해 주세요.</p>
          <SecretFields auth={conn.auth_type} label="새 키" placeholder="" value={secret} onChange={setSecret} />
          <ErrorBox error={error} />
          <button className={btn('primary', 'lg')}>저장하기</button>
        </form>
      )}
    </Dialog>
  )
}

// The service's real logo where we have one (lib/brands.ts), otherwise the plain initial.
function Mark({ name }: { name: string }) {
  return BRANDS[name] ? <BrandMark name={name} /> : <Avatar text={name} />
}

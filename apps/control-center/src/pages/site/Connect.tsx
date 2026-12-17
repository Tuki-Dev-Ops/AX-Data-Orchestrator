import type { CSSProperties } from 'react'
import type { ConnState } from '../../lib/api'
import { BrandMark, Icon, type IconName } from '../../lib/icons'
import { RESULT_TEXT, STATE } from '../../lib/labels'
import { Chip } from '../../lib/ui'
import { AI, CLICKHOUSE, MONGO, MSSQL, MYSQL, PG, REDIS, S3, WORK } from './data'
import { CtaBand, Features, PageHero, SiteShell, type SiteProps } from './Shell'

// What each protocol family checks when a connection is saved. Mirrors the real probes (dbprobe, mongoprobe, mssqlprobe, s3probe, egress).
const FAMILIES: [IconName, string, string, string[]][] = [
  ['db', 'PostgreSQL 방식', '로그인만 해 보고 바로 끊어요. 조회나 변경은 하지 않아요.', PG],
  ['db', 'MySQL 방식', '로그인만 해 보고 바로 끊어요. 평문 비밀번호를 보내는 인증 방식은 거절해요.', MYSQL],
  ['db', 'SQL Server 방식', '로그인만 해 보고 바로 끊어요. 암호화를 요청했는데 서버가 못 하면 비밀번호를 보내지 않아요.', MSSQL],
  ['db', 'MongoDB 방식', '로그인(SCRAM)과 ping만 보내요. 서버도 비밀번호를 아는지 함께 확인해요.', MONGO],
  ['db', 'Redis 방식', '로그인과 PING만 보내요. 키나 값은 읽지 않아요.', REDIS],
  ['db', 'ClickHouse', 'HTTPS로 SELECT 1을 한 번 보내요. 테이블은 읽지 않아요.', CLICKHOUSE],
  ['box', 'S3 호환 저장소', '서명한 요청으로 버킷 목록을 한 건만 읽어 봐요. 시크릿 키는 보내지 않아요.', S3],
  ['code', 'REST API', '정해 둔 경로로 요청을 한 번 보내고, 응답 코드로 결과를 판단해요.', ['직접 입력한 REST API', ...AI, ...WORK]],
]
const RESULTS: ConnState[] = ['CONNECTED', 'AUTH_FAILED', 'PERMISSION_DENIED', 'RATE_LIMITED', 'TIMEOUT', 'CONNECTION_FAILED', 'DEGRADED']

export function Connect(p: SiteProps) {
  return (
    <SiteShell {...p} title="데이터 연결">
      <PageHero {...p} title={<>어디에 있든,<br />연결 방식 그대로</>} visual={<CheckSample />}
        lead="API, 데이터베이스, 파일 저장소를 키 하나로 연결해요. 저장하는 순간 실제로 접속해 보고, 됐는지 안 됐는지 그 자리에서 알려 드려요." />

      <Features title={<>여덟 가지 방식으로<br />연결해요</>} lead="서비스마다 따로 만들지 않고 연결 방식 단위로 지원해요. 같은 방식을 쓰는 서비스는 그대로 연결돼요."
        items={FAMILIES.map(([i, t, d, list]) => [i, t, <>{d}<span className="mt-5 flex flex-wrap gap-2">{list.map((s) => (
          <span key={s} className={`inline-flex h-9 items-center gap-2 rounded-xl bg-white pr-3 text-[13px] font-semibold text-body ring-1 ring-grey-200 ${s.startsWith('직접') ? 'pl-3' : 'pl-1'}`}>
            {!s.startsWith('직접') && <BrandMark plain name={s} className="size-7 rounded-lg" />}{s}
          </span>))}</span></>])} />

      <section className="bg-grey-50">
        <div className="mx-auto grid max-w-[1200px] gap-12 px-6 py-24 md:grid-cols-[5fr_7fr] md:gap-16 md:py-32">
          <div>
            <h2 data-reveal className="text-[30px] font-bold leading-[1.25] tracking-[-0.03em] md:sticky md:top-28 md:text-[42px]">결과는<br />있는 그대로 알려 드려요</h2>
            <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-5 max-w-md text-[17px] leading-[1.75] text-body md:sticky md:top-[15.5rem]">‘연결됨’은 실제 접속에 성공했을 때만 보여 드려요. 실패하면 무엇을 고치면 되는지 같이 알려 드려요.</p>
          </div>
          <ul className="grid gap-2">
            {RESULTS.map((r, n) => (
              <li key={r} data-reveal style={{ '--i': n } as CSSProperties} className="flex flex-col gap-2 rounded-2xl bg-white px-5 py-4 ring-1 ring-grey-200 sm:flex-row sm:items-center sm:gap-4">
                <span className="w-32 shrink-0"><Chip tone={STATE[r][1]}>{STATE[r][0]}</Chip></span>
                <span className="text-[15px] text-body">{RESULT_TEXT[r]}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <CtaBand {...p} title="첫 데이터를 연결해 보세요" />
    </SiteShell>
  )
}

function CheckSample() {
  const rows: [string, string, ConnState][] = [['결제 DB', 'PostgreSQL · Neon', 'CONNECTED'], ['파일 보관함', 'S3 · Cloudflare R2', 'CONNECTED'], ['고객 문의', 'REST API · Slack', 'AUTH_FAILED']]
  return (
    <div aria-hidden="true" className="grid gap-3">
      {rows.map(([n, how, r]) => (
        <div key={n} className="flex items-center gap-4 rounded-2xl bg-white p-4 shadow-[0_1px_2px_rgb(0_23_51/0.05),0_6px_16px_rgb(0_23_51/0.06)]">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary-weak text-primary"><Icon name={how.startsWith('S3') ? 'box' : how.startsWith('REST') ? 'plug' : 'db'} className="size-5" /></span>
          <span className="flex-1 leading-tight"><span className="block text-[15px] font-semibold text-ink">{n}</span><span className="text-[13px] text-sub">{how}</span></span>
          <Chip tone={STATE[r][1]}>{STATE[r][0]}</Chip>
        </div>
      ))}
      <p className="rounded-2xl bg-err-weak px-4 py-3 text-[14px] text-err">{RESULT_TEXT.AUTH_FAILED}</p>
    </div>
  )
}

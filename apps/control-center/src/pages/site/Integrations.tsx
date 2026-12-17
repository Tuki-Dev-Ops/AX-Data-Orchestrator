import type { CSSProperties } from 'react'
import { Icon } from '../../lib/icons'
import { AI, MYSQL, PG, S3, TOTAL, WORK, type Service } from './data'
import { CtaBand, ServiceTile, SiteShell, SoonList, type SiteProps } from './Shell'

const GROUPS: [string, Service[]][] = [
  ['데이터베이스', [...PG.map((n): Service => [n, 'PostgreSQL 방식', 'db']), ...MYSQL.map((n): Service => [n, 'MySQL 방식', 'db'])]],
  ['파일 저장소', S3.map((n): Service => [n, 'S3 호환 저장소', 'box'])],
  ['AI', AI.map((n): Service => [n, 'AI API', 'spark'])],
  ['업무 · 개발 · 수집', [['REST API 직접 입력', '어떤 REST API든', 'code'], ...WORK.map((n): Service => [n, 'REST API', 'plug'])]],
]

export function Integrations(p: SiteProps) {
  return (
    <SiteShell {...p} title="연결 서비스">
      <section className="border-b border-grey-100 bg-grey-50">
        <div className="mx-auto max-w-[1200px] px-6 py-16 md:py-24">
          <h1 data-reveal className="text-[36px] font-bold leading-[1.2] tracking-[-0.035em] md:text-[52px]">지금 바로 연결되는<br />{TOTAL}개 서비스</h1>
          <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-6 max-w-[36rem] text-[17px] leading-[1.75] text-body md:text-[19px]">
            PostgreSQL·MySQL·S3·REST 연결 방식은 실제 서버로 검증했고, 서비스마다 주소와 보안 설정의 기본값을 채워 두었어요. 같은 방식을 쓰는 다른 서비스도 그대로 연결돼요.
          </p>
        </div>
      </section>

      <div className="mx-auto grid max-w-[1200px] gap-16 px-6 py-20 md:py-24">
        {GROUPS.map(([g, list]) => (
          <section key={g} data-reveal>
            <h2 className="flex items-baseline gap-3 text-[22px] font-bold md:text-[26px]">{g}<span className="text-[16px] font-semibold text-sub tabular-nums">{list.length}</span></h2>
            <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {list.map((s) => <ServiceTile key={s[0]} s={s} />)}
            </ul>
          </section>
        ))}
        <div className="grid gap-6 border-t border-grey-200 pt-10">
          <SoonList />
          <p className="flex items-start gap-2 text-[15px] leading-[1.7] text-body">
            <Icon name="code" className="mt-1 size-4 shrink-0 text-primary" />
            찾는 서비스가 없나요? ‘REST API 직접 입력’으로 주소와 키만 있으면 대부분의 API를 연결할 수 있어요.
          </p>
        </div>
      </div>

      <CtaBand {...p} title="쓰는 서비스를 연결해 보세요" />
    </SiteShell>
  )
}

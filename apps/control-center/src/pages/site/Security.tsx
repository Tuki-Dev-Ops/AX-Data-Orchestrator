import { Icon } from '../../lib/icons'
import { Chip } from '../../lib/ui'
import { CtaBand, Features, PageHero, SiteShell, type SiteProps } from './Shell'

// Each line describes what the running system does today (vault, RLS, audit chain, egress guard, probes).
export function Security(p: SiteProps) {
  return (
    <SiteShell {...p} title="보안">
      <PageHero {...p} title={<>키를 맡기는 일이라<br />처음부터 이렇게 만들었어요</>} visual={<VaultSample />}
        lead="연결에 쓰는 키는 회사의 열쇠와 같아요. Nexus는 키를 보관하고, 쓰고, 기록하는 모든 단계를 처음부터 따로 설계했어요." />
      <Features title={<>키와 워크스페이스를<br />지키는 방법</>} items={[
        ['lock', '키는 암호화해서 보관해요', '키마다 별도 암호화 키로 잠그고(AES-256-GCM), 그 암호화 키는 데이터베이스와 따로 둬요. 저장한 키는 다시 보여 주지 않아요.'],
        ['key', '연결 대상이 바뀌면 키를 폐기해요', '주소, 보안 설정, 인증서를 바꾸면 저장된 키를 지우고 다시 입력받아요.'],
        ['shield', '워크스페이스끼리 섞이지 않아요', '데이터베이스가 워크스페이스마다 행 단위로 막아요. 워크스페이스 정보 없이 실행된 조회는 실패해요.'],
        ['refresh', '내부망으로 새어 나가지 않아요', '연결 확인 요청은 공인 주소로만 보내고, 다른 주소로 넘기는 응답은 따라가지 않아요.'],
        ['check', '연결 확인은 읽기만 해요', '데이터베이스는 로그인만 해 보고, 저장소는 목록 한 건만 읽어요. 데이터를 바꾸지 않아요.'],
        ['log', '누가 무엇을 했는지 남아요', '초대, 권한 변경, 키 변경을 모두 기록해요. 기록이 바뀌면 몇 번째부터인지 찾아내요.'],
      ]} />
      <CtaBand {...p} />
    </SiteShell>
  )
}

function VaultSample() {
  const log: [string, string][] = [['키를 바꿨어요', '방금'], ['서비스를 연결했어요', '12분 전'], ['팀원을 초대했어요', '1시간 전']]
  return (
    <div aria-hidden="true" className="grid gap-3">
      <div className="flex items-center gap-4 rounded-2xl bg-white p-4 shadow-[0_1px_2px_rgb(0_23_51/0.05),0_6px_16px_rgb(0_23_51/0.06)]">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary-weak text-primary"><Icon name="key" className="size-5" /></span>
        <span className="flex-1 leading-tight"><span className="block text-[15px] font-semibold text-ink">Stripe 결제 키</span><span className="font-mono text-[13px] text-sub">••••••••4f2a</span></span>
        <Chip tone="ok">암호화됨</Chip>
      </div>
      <div className="rounded-2xl bg-white p-4 shadow-[0_1px_2px_rgb(0_23_51/0.05),0_6px_16px_rgb(0_23_51/0.06)]">
        <p className="flex items-center gap-2 text-[14px] font-semibold text-ink"><Icon name="log" className="size-4 text-primary" />활동 기록</p>
        <ul className="mt-3 divide-y divide-grey-100 text-[14px]">
          {log.map(([t, w]) => <li key={t} className="flex items-center justify-between py-2.5"><span className="text-body">{t}</span><span className="text-[13px] text-sub">{w}</span></li>)}
        </ul>
      </div>
    </div>
  )
}

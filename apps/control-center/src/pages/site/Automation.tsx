import type { CSSProperties } from 'react'
import { CtaBand, FactList, PageHero, SiteShell, Split, type SiteProps } from './Shell'
import { AutomationSample } from './visuals'

// Planned feature (rule 1): the page says it is not open yet.
const STEPS = [
  ['레시피로 저장해요', '한 번 만든 표의 가공 방법을 레시피로 저장해요. 어떤 데이터를 어떻게 묶었는지가 그대로 담겨요.'],
  ['때를 정해요', '매일 아침, 매주 월요일처럼 다시 돌릴 때를 정해요. 그때마다 새 데이터를 모아 같은 방식으로 정리해요.'],
  ['결과를 받아요', '정리된 표를 원하는 곳으로 보내요. 실패하면 어디서 멈췄는지 알려 드려요.'],
]

export function Automation(p: SiteProps) {
  return (
    <SiteShell {...p} title="데이터 가공 자동화">
      <PageHero {...p} live={false} title={<>한 번 정한 가공을,<br />정한 때마다</>} visual={<AutomationSample />}
        lead="매주 손으로 내려받아 붙이던 표를 레시피 하나로 끝내요. 정한 시간에 새 데이터를 모아 같은 방식으로 정리해서 보내 드려요." />

      <section className="mx-auto max-w-[1200px] px-6 py-24 md:py-32">
        <h2 data-reveal className="text-[30px] font-bold leading-[1.25] md:text-[40px]">세 단계면 돼요</h2>
        <ol className="mt-12 grid gap-10 md:grid-cols-3 md:gap-12">
          {STEPS.map(([t, d], i) => (
            <li key={t} data-reveal style={{ '--i': i } as CSSProperties} className="relative border-t-2 border-grey-200 pt-6">
              <span className="step-rule -top-0.5" />
              <h3 className="text-[22px] font-bold">{t}</h3>
              <p className="mt-3 text-[16px] leading-[1.75] text-body">{d}</p>
            </li>
          ))}
        </ol>
      </section>

      <Split grey title={<>결과는<br />이렇게 받아요</>}>
        <FactList items={[
          ['table', '엑셀', '정리된 표를 엑셀 파일로 받아요. 팀 메일로 바로 보낼 수도 있어요.'],
          ['code', '팀 전용 API', '다른 시스템에서 최신 결과를 API로 가져가요. 워크스페이스 밖에서는 열리지 않아요.'],
          ['link', '레시피 URL', '가공 방법만 담긴 주소예요. 키와 데이터는 들어가지 않아서 공유해도 안전해요.'],
        ]} />
      </Split>

      <CtaBand {...p} title="자동화가 열리기 전에 데이터부터 연결해 두세요" />
    </SiteShell>
  )
}

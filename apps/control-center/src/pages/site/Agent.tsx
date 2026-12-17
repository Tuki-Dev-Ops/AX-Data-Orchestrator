import type { CSSProperties } from 'react'
import { CtaBand, FactList, PageHero, SiteShell, Split, type SiteProps } from './Shell'
import { AgentSample } from './visuals'

// Planned feature (rule 1): every claim here is how it is being built, and the page says it is not open yet.
const STEPS = [
  ['말로 요청해요', '‘지난달 결제를 고객별로 묶어 줘’처럼 평소 말투로 적으면 돼요. 표 이름이나 컬럼 이름을 몰라도 괜찮아요.'],
  ['방법을 골라요', 'AI Agent가 연결된 데이터를 살펴보고 정리 방법을 몇 가지 제안해요. 어떤 데이터를 쓰는지 함께 보여 드려요.'],
  ['표로 받아요', '고른 방법대로 표 하나를 만들어요. 마음에 들면 레시피로 저장해 다음에도 같은 방식으로 쓸 수 있어요.'],
]

export function Agent(p: SiteProps) {
  return (
    <SiteShell {...p} title="AI Agent">
      <PageHero {...p} live={false} title={<>말하면,<br />가공 방법을 골라 드려요</>} visual={<AgentSample />}
        lead="AI Agent는 연결한 데이터를 대신 살펴보고, 요청에 맞는 정리 방법을 제안해요. 쿼리를 몰라도 원하는 표를 받을 수 있어요." />

      <section className="mx-auto max-w-[1200px] px-6 py-24 md:py-32">
        <h2 data-reveal className="text-[30px] font-bold leading-[1.25] md:text-[40px]">이렇게 일해요</h2>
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

      <Split grey title={<>맡겨도 되도록<br />이렇게 만들어요</>}>
        <FactList items={[
          ['check', '고른 방법만 실행해요', 'AI Agent는 제안까지만 해요. 무엇을 실행할지는 항상 사람이 골라요.'],
          ['key', '키는 AI에게 건네지 않아요', '연결에 쓴 키는 암호화된 보관소에 있고, AI Agent에게는 보이지 않아요.'],
          ['shield', '데이터 속 문장을 명령으로 믿지 않아요', '수집한 데이터나 다른 AI의 답에 지시처럼 보이는 문장이 있어도 따르지 않아요.'],
          ['layers', '어떻게 만들었는지 남아요', '표를 만든 방법은 레시피로 남아요. 레시피에는 키와 데이터가 들어가지 않아요.'],
        ]} />
      </Split>

      <CtaBand {...p} title="AI Agent가 열리기 전에 데이터부터 연결해 두세요" />
    </SiteShell>
  )
}

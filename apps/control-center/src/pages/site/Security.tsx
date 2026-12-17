import { CtaBand, FactList, PageHero, SiteShell, Split, type SiteProps } from './Shell'

// Each line describes what the running system does today (vault, RLS, audit chain, egress guard, probes).
export function Security(p: SiteProps) {
  return (
    <SiteShell {...p} title="보안">
      <PageHero {...p} title={<>키를 맡기는 일이라<br />처음부터 이렇게 만들었어요</>}
        lead="연결에 쓰는 키는 회사의 열쇠와 같아요. Nexus는 키를 보관하고, 쓰고, 기록하는 모든 단계를 처음부터 따로 설계했어요." />

      <Split title={<>키와<br />워크스페이스</>}>
        <FactList items={[
          ['lock', '키는 암호화해서 보관해요', '키마다 별도 암호화 키로 잠그고(AES-256-GCM), 그 암호화 키는 데이터베이스와 따로 둬요. 저장한 키는 다시 보여 주지 않아요.'],
          ['key', '연결 대상이 바뀌면 키를 폐기해요', '주소, 보안 설정, 인증서를 바꾸면 저장된 키를 지우고 다시 입력받아요. 키가 다른 곳으로 새어 나가지 않게요.'],
          ['shield', '다른 워크스페이스와 섞이지 않아요', '데이터베이스가 워크스페이스마다 행 단위로 막아요. 워크스페이스 정보 없이 실행된 조회는 실패해요.'],
        ]} />
      </Split>

      <Split grey title={<>연결과<br />기록</>}>
        <FactList items={[
          ['refresh', '내부망으로 새어 나가지 않아요', '연결 확인 요청은 공인 주소로만 보내고, 다른 주소로 넘기는 응답은 따라가지 않아요.'],
          ['check', '연결 확인은 읽기만 해요', '데이터베이스는 로그인만 해 보고, 저장소는 목록 한 건만 읽어요. 데이터를 바꾸지 않아요.'],
          ['link', '인증서까지 확인해요', '서버 인증서를 확인하는 보안 연결이 기본이에요. 자체 CA를 쓰는 서비스는 CA 인증서를 넣어 확인할 수 있어요.'],
          ['log', '누가 무엇을 했는지 남아요', '초대, 권한 변경, 키 변경을 모두 기록해요. 기록이 바뀌면 몇 번째부터인지 찾아내요.'],
        ]} />
      </Split>

      <CtaBand {...p} />
    </SiteShell>
  )
}

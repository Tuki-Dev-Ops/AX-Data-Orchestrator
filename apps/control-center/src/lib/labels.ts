import type { ConnState } from './api'
import type { Tone } from './ui'

export const STATE: Record<ConnState, [string, Tone]> = {
  NOT_CONFIGURED: ['키 입력 필요', 'grey'], CONFIGURED: ['확인 전', 'grey'], CONNECTED: ['연결됨', 'ok'],
  DEGRADED: ['불안정', 'warn'], AUTH_FAILED: ['키가 맞지 않음', 'err'], PERMISSION_DENIED: ['권한 부족', 'err'],
  RATE_LIMITED: ['요청 한도 초과', 'warn'], TIMEOUT: ['응답 없음', 'warn'], CONNECTION_FAILED: ['연결 실패', 'err'],
  DISABLED: ['꺼짐', 'grey'],
}

export const RESULT_TEXT: Record<ConnState, string> = {
  CONNECTED: '연결됐어요.', AUTH_FAILED: '키가 맞지 않아요. 키를 다시 확인해 주세요.',
  PERMISSION_DENIED: '키는 맞지만 권한이 부족해요. 키의 권한 범위를 확인해 주세요.',
  RATE_LIMITED: '요청이 너무 많다고 해요. 잠시 후 다시 확인해 주세요.', TIMEOUT: '응답이 오지 않았어요. 잠시 후 다시 확인해 주세요.',
  CONNECTION_FAILED: '서비스에 연결하지 못했어요. 주소와 설정을 확인해 주세요.', DEGRADED: '연결이 불안정해요.',
  CONFIGURED: '아직 확인하지 않았어요.', NOT_CONFIGURED: '키를 입력해 주세요.', DISABLED: '꺼져 있어요.',
}

export const ACTION_KO: Record<string, string> = {
  'tenant.created': '워크스페이스를 만들었어요', 'invitation.created': '팀원을 초대했어요', 'invitation.revoked': '초대를 취소했어요',
  'member.joined': '팀원이 참여했어요', 'member.role_changed': '역할을 바꿨어요', 'member.removed': '팀원을 내보냈어요',
  'member.left': '팀원이 나갔어요', 'connection.created': '서비스를 연결했어요', 'connection.updated': '연결 설정을 바꿨어요',
  'connection.deleted': '연결을 삭제했어요', 'secret.rotated': '키를 바꿨어요',
}

export function ago(iso: string) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return '방금'
  if (s < 3600) return `${Math.floor(s / 60)}분 전`
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`
  return new Date(iso).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric' })
}

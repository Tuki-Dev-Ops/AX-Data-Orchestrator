"""Outbound email. Invitation links carry the token in the URL fragment (#) so it never reaches server logs."""
import smtplib
from email.message import EmailMessage

from .config import CONSOLE_URL, MAIL_FROM, SMTP_HOST, SMTP_PORT


def send_invitation(to: str, workspace: str, inviter: str | None, role: str, token: str) -> None:
    link = f"{CONSOLE_URL}/invite#token={token}"
    msg = EmailMessage()
    msg["From"], msg["To"] = MAIL_FROM, to
    msg["Subject"] = f"[UDCP] '{workspace}' 워크스페이스에 초대되었습니다"
    msg.set_content(
        f"{inviter or '관리자'}님이 '{workspace}' 워크스페이스에 {role} 역할로 초대했습니다.\n\n"
        f"아래 링크를 열고 이 이메일 주소({to})의 Google 계정으로 로그인하면 참여됩니다.\n{link}\n\n"
        "링크는 7일 동안 유효하며 한 번만 쓸 수 있습니다. 요청한 적이 없다면 이 메일을 무시하세요.\n")
    # shortcut: synchronous SMTP inside the request; move to the outbox + worker when the job runner lands.
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
        s.send_message(msg)

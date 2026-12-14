import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid


def build_message(
    *, from_name, from_email, to, cc, subject, body_text,
    in_reply_to=None, references=None, attachments=None,
) -> EmailMessage:
    """Build a standards-compliant email.
    `to`/`cc`: lists of (name, address). `attachments`: list of (filename, content_type, bytes)."""
    message = EmailMessage()
    message["From"] = formataddr((from_name or "", from_email))
    message["To"] = ", ".join(formataddr(a) for a in to)
    if cc:
        message["Cc"] = ", ".join(formataddr(a) for a in cc)
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=from_email.rsplit("@", 1)[-1])

    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = f"{references} {in_reply_to}" if references else in_reply_to

    message.set_content(body_text or "")

    for filename, content_type, data in attachments or []:
        maintype, _, subtype = (content_type or "").partition("/")
        if not maintype or not subtype:
            maintype, subtype = "application", "octet-stream"
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

    return message


def send(account, password: str, message: EmailMessage, recipients: list[str]) -> None:
    context = ssl.create_default_context()
    if account.smtp_port == 465:
        server = smtplib.SMTP_SSL(account.smtp_host, 465, context=context, timeout=30)
    else:
        server = smtplib.SMTP(account.smtp_host, account.smtp_port, timeout=30)

    with server:
        if account.smtp_port != 465:
            server.starttls(context=context)  # upgrade to encrypted BEFORE logging in
        server.login(account.username, password)
        server.send_message(message, to_addrs=recipients)


def saves_sent_automatically(account) -> bool:
    """Gmail / Google Workspace put SMTP-sent mail into Sent by themselves."""
    return "gmail.com" in (account.smtp_host or "").lower()
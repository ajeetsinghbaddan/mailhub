import email
import html as htmllib
from datetime import timezone
from email import policy
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime

import nh3

# ── HTML sanitizing rules ──────────────────────────────
ALLOWED_ATTRIBUTES = {tag: set(attrs) for tag, attrs in nh3.ALLOWED_ATTRIBUTES.items()}
ALLOWED_ATTRIBUTES["*"] = ALLOWED_ATTRIBUTES.get("*", set()) | {
    "style", "class", "align", "valign", "width", "height", "bgcolor",
}
ALLOWED_ATTRIBUTES.setdefault("img", set()).update({"src", "alt", "width", "height"})
ALLOWED_SCHEMES = nh3.ALLOWED_URL_SCHEMES | {"cid"}


def sanitize_html(raw_html: str) -> str:
    return nh3.clean(
        raw_html,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_SCHEMES,
        link_rel="noopener noreferrer nofollow",
    )


# ── Small helpers ──────────────────────────────────────
def _cut(value, length: int):
    if value is None:
        return None
    text = str(value).strip()
    return text[:length] or None


def _addresses(msg: EmailMessage, header: str) -> list[dict]:
    values = [str(v) for v in msg.get_all(header, [])]
    return [
        {"name": name or None, "email": addr}
        for name, addr in getaddresses(values)
        if addr
    ]


def _date(msg: EmailMessage):
    raw = msg.get("Date")
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(str(raw))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _body(msg: EmailMessage, subtype: str):
    part = msg.get_body(preferencelist=(subtype,))
    if part is None:
        return None
    try:
        return part.get_content()
    except (LookupError, UnicodeError):
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def _attachments(msg: EmailMessage) -> list[dict]:
    found = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not filename and part.get_content_disposition() != "attachment":
            continue
        found.append({
            "filename": filename or "unnamed",
            "content_type": part.get_content_type(),
            "content_id": (part.get("Content-ID") or "").strip("<> ") or None,
            "data": part.get_payload(decode=True) or b"",
        })
    return found


def _snippet(text, html):
    if text:
        source = text
    elif html:
        source = htmllib.unescape(nh3.clean(html, tags=set()))
    else:
        return None
    return " ".join(source.split())[:300] or None


# ── Main function ──────────────────────────────────────
def parse_email(raw: bytes) -> dict:
    msg = email.message_from_bytes(raw, policy=policy.default)

    text = _body(msg, "plain")
    html = _body(msg, "html")
    senders = _addresses(msg, "From")
    sender = senders[0] if senders else {"name": None, "email": None}
    attachments = _attachments(msg)

    return {
        "message_id_header": _cut(msg.get("Message-ID"), 512),
        "in_reply_to": _cut(msg.get("In-Reply-To"), 512),
        "references_header": _cut(msg.get("References"), 60000),
        "subject": _cut(msg.get("Subject"), 998),
        "from_name": _cut(sender["name"], 255),
        "from_email": _cut(sender["email"], 320),
        "to_addrs": _addresses(msg, "To"),
        "cc_addrs": _addresses(msg, "Cc"),
        "sent_at": _date(msg),
        "snippet": _snippet(text, html),
        "body_text": text,
        "body_html": sanitize_html(html) if html else None,
        "has_attachments": bool(attachments),
        "attachments": attachments,
    }
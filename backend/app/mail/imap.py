from imapclient import IMAPClient

# Servers mark special folders with flags (RFC 6154). We map them to our roles.
ROLE_FLAGS = {
    b"\\Sent": "sent",
    b"\\Drafts": "drafts",
    b"\\Trash": "trash",
    b"\\Junk": "spam",
    b"\\Archive": "archive",
    b"\\All": "archive",
}

FETCH_BATCH = 50


def connect(host: str, port: int, username: str, password: str) -> IMAPClient:
    client = IMAPClient(host, port=port, ssl=True, timeout=30)
    client.login(username, password)
    return client


def list_folders(client: IMAPClient) -> list[tuple[str, str | None]]:
    folders = []
    for flags, _delimiter, name in client.list_folders():
        if b"\\Noselect" in flags:
            continue  # a container folder, not a real mailbox
        if name.upper() == "INBOX":
            role = "inbox"
        else:
            role = next((ROLE_FLAGS[f] for f in flags if f in ROLE_FLAGS), None)
        folders.append((name, role))
    return folders


def open_folder(client: IMAPClient, name: str) -> int:
    """Open a folder read-only and return its UIDVALIDITY."""
    info = client.select_folder(name, readonly=True)
    return info[b"UIDVALIDITY"]


def fetch_new(client: IMAPClient, after_uid: int, limit: int) -> list[dict]:
    """Download emails with UID greater than after_uid (newest `limit` only)."""
    uids = sorted(u for u in client.search("ALL") if u > after_uid)
    uids = uids[-limit:]

    messages = []
    for i in range(0, len(uids), FETCH_BATCH):
        batch = uids[i : i + FETCH_BATCH]
        response = client.fetch(batch, [b"BODY.PEEK[]", b"FLAGS", b"RFC822.SIZE"])
        for uid, data in response.items():
            messages.append({
                "uid": uid,
                "raw": data[b"BODY[]"],
                "flags": data[b"FLAGS"],
                "size": data[b"RFC822.SIZE"],
            })
    return messages

def idle_wait(client: IMAPClient, stop_event, wake_event=None, max_seconds: int = 300) -> bool:
    """
    Wait in IMAP IDLE until the server reports a change, max_seconds pass,
    stop_event is set, or wake_event is set. Returns True if something happened.
    """
    client.idle()
    try:
        waited = 0
        while waited < max_seconds and not stop_event.is_set():
            if wake_event is not None and wake_event.is_set():
                return True
            responses = client.idle_check(timeout=5)
            if responses:
                return True
            waited += 5
        return False
    finally:
        client.idle_done()
import logging
from collections import defaultdict

from app.crypto import decrypt
from app.mail import imap

log = logging.getLogger("mailhub.actions")


def _group_by_folder(items: list[tuple[str, int]]) -> dict[str, list[int]]:
    """[("INBOX", 5), ("INBOX", 6), ("Sent", 9)] → {"INBOX": [5, 6], "Sent": [9]}"""
    grouped = defaultdict(list)
    for folder_name, uid in items:
        grouped[folder_name].append(uid)
    return grouped


def _connect(account):
    return imap.connect(
        account.imap_host, account.imap_port, account.username,
        decrypt(account.encrypted_secret),
    )


def set_flag(account, items: list[tuple[str, int]], flag: bytes, value: bool) -> None:
    """Add or remove a flag (\\Seen = read, \\Flagged = starred) on the server."""
    client = None
    try:
        client = _connect(account)
        for folder_name, uids in _group_by_folder(items).items():
            client.select_folder(folder_name)  # read-write this time
            if value:
                client.add_flags(uids, [flag])
            else:
                client.remove_flags(uids, [flag])
    except Exception:
        log.exception("Flag update failed for %s", account.email)
    finally:
        if client:
            try:
                client.logout()
            except Exception:
                pass


def move(account, items: list[tuple[str, int]], destination: str) -> None:
    """Move messages to another folder (archive / trash) on the server."""
    client = None
    try:
        client = _connect(account)
        for folder_name, uids in _group_by_folder(items).items():
            client.select_folder(folder_name)
            if client.has_capability("MOVE"):
                client.move(uids, destination)
            else:
                # Old servers: copy, mark the originals deleted, then purge them
                client.copy(uids, destination)
                client.delete_messages(uids)
                if client.has_capability("UIDPLUS"):
                    client.expunge(uids)
                else:
                    client.expunge()
    except Exception:
        log.exception("Move failed for %s", account.email)
    finally:
        if client:
            try:
                client.logout()
            except Exception:
                pass

def save_to_sent(account, folder_name: str, raw: bytes) -> None:
    """Put a copy of a sent email into the server's Sent folder (IMAP APPEND)."""
    client = None
    try:
        client = _connect(account)
        client.append(folder_name, raw, flags=[b"\\Seen"])
    except Exception:
        log.exception("Saving to Sent failed for %s", account.email)
    finally:
        if client:
            try:
                client.logout()
            except Exception:
                pass                
import hashlib

from app.config import settings


def _save(account_id: int, kind: str, data: bytes, suffix: str) -> str:
    digest = hashlib.sha256(data).hexdigest()
    folder = settings.mail_storage_dir / str(account_id) / kind / digest[:2]
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"{digest}{suffix}"
    if not path.exists():
        path.write_bytes(data)

    return str(path.relative_to(settings.mail_storage_dir))


def save_raw_email(account_id: int, raw: bytes) -> str:
    return _save(account_id, "raw", raw, ".eml")


def save_attachment(account_id: int, data: bytes) -> str:
    return _save(account_id, "attachments", data, ".bin")
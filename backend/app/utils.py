from datetime import datetime, timezone


def utc_now() -> datetime:
    """Current time in UTC, without timezone info (matches how MySQL stores it)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
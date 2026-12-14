from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Parent class for all models. Alembic reads Base.metadata to see every table."""
    pass


class TimestampMixin:
    """Adds created_at / updated_at to any model that includes it."""
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


# ──────────────────────────────────────────────
# ACCOUNTS: one row per connected mailbox
# ──────────────────────────────────────────────
class Account(TimestampMixin, Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    provider: Mapped[str] = mapped_column(String(20))  # "imap" | "gmail" | "outlook"

    # Server settings (used by IMAP accounts)
    imap_host: Mapped[str | None] = mapped_column(String(255))
    imap_port: Mapped[int | None]
    smtp_host: Mapped[str | None] = mapped_column(String(255))
    smtp_port: Mapped[int | None]
    username: Mapped[str | None] = mapped_column(String(320))

    # Password or OAuth tokens, ENCRYPTED (we fill this in Phase 2)
    encrypted_secret: Mapped[str | None] = mapped_column(Text)

    color: Mapped[str] = mapped_column(String(7), default="#3B82F6")
    is_active: Mapped[bool] = mapped_column(default=True)

    folders: Mapped[list["Folder"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


# ──────────────────────────────────────────────
# FOLDERS: INBOX, Sent, Trash… per account
# ──────────────────────────────────────────────
class Folder(Base):
    __tablename__ = "folders"
    __table_args__ = (UniqueConstraint("account_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))       # name on the server, e.g. "[Gmail]/Sent Mail"
    role: Mapped[str | None] = mapped_column(String(20))  # "inbox" | "sent" | "drafts" | "trash" | "spam" | "archive"

    # IMAP sync bookkeeping (explained below)
    uidvalidity: Mapped[int | None] = mapped_column(BigInteger)
    last_seen_uid: Mapped[int] = mapped_column(BigInteger, default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)

    account: Mapped["Account"] = relationship(back_populates="folders")


# ──────────────────────────────────────────────
# THREADS: groups messages into conversations
# ──────────────────────────────────────────────
class Thread(Base):
    __tablename__ = "threads"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    subject: Mapped[str | None] = mapped_column(String(998))
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    message_count: Mapped[int] = mapped_column(default=0)
    unread_count: Mapped[int] = mapped_column(default=0)


# ──────────────────────────────────────────────
# MESSAGES: one row per email in a folder
# ──────────────────────────────────────────────
class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("folder_id", "uid", name="uq_messages_folder_uid"),
        Index("ix_messages_folder_sent", "folder_id", "sent_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"))
    thread_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("threads.id", ondelete="SET NULL")
    )

    uid: Mapped[int] = mapped_column(BigInteger)  # IMAP UID inside its folder

    # Threading headers
    message_id_header: Mapped[str | None] = mapped_column(String(512), index=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(512), index=True)
    references_header: Mapped[str | None] = mapped_column(Text)

    # What the inbox list shows
    subject: Mapped[str | None] = mapped_column(String(998))
    from_name: Mapped[str | None] = mapped_column(String(255))
    from_email: Mapped[str | None] = mapped_column(String(320))
    to_addrs: Mapped[list | None] = mapped_column(JSON)  # [{"name": "...", "email": "..."}]
    cc_addrs: Mapped[list | None] = mapped_column(JSON)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    snippet: Mapped[str | None] = mapped_column(String(300))

    # Full content (loaded only when you open an email)
    body_text: Mapped[str | None] = mapped_column(MEDIUMTEXT)
    body_html: Mapped[str | None] = mapped_column(MEDIUMTEXT)  # stored already sanitized

    # Flags
    is_read: Mapped[bool] = mapped_column(default=False)
    is_starred: Mapped[bool] = mapped_column(default=False)
    has_attachments: Mapped[bool] = mapped_column(default=False)

    size: Mapped[int | None]
    raw_path: Mapped[str | None] = mapped_column(String(500))  # .eml file on disk
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


# ──────────────────────────────────────────────
# ATTACHMENTS: files belonging to a message
# ──────────────────────────────────────────────
class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    message_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("messages.id", ondelete="CASCADE")
    )
    filename: Mapped[str | None] = mapped_column(String(500))
    content_type: Mapped[str | None] = mapped_column(String(255))
    content_id: Mapped[str | None] = mapped_column(String(255))  # for inline images in HTML
    size: Mapped[int | None]
    path: Mapped[str] = mapped_column(String(500))  # where the file is saved on disk

    message: Mapped["Message"] = relationship(back_populates="attachments")

# ──────────────────────────────────────────────
# USERS: who can log in to MailHub (just you)
# ──────────────────────────────────────────────
class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    totp_secret_encrypted: Mapped[str | None] = mapped_column(Text)


# ──────────────────────────────────────────────
# USER SESSIONS: one row per logged-in browser
# ──────────────────────────────────────────────
class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(45))
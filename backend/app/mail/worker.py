import asyncio
import logging
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.crypto import decrypt
from app.db import SessionLocal
from app.events import bus
from app.mail import imap
from app.mail.sync import SYNC_ROLES, ensure_folders, sync_folder
from app.models import Account

log = logging.getLogger("mailhub.sync")

FULL_SYNC_INTERVAL = 300  # sync non-inbox folders (Sent etc.) every 5 min
FIRST_BACKOFF = 5
MAX_BACKOFF = 300


class AccountWorker:
    """Keeps ONE account in sync, forever, until told to stop."""

    def __init__(self, account: Account, stop_event: threading.Event):
        self.account = account
        self.stop_event = stop_event
        self.wake_event = threading.Event()
        self.status = "starting"
        self.last_sync = None

    async def run(self):
        backoff = FIRST_BACKOFF
        while not self.stop_event.is_set():
            try:
                await self._connected_loop()
                backoff = FIRST_BACKOFF
            except Exception as exc:
                self.status = f"error: {exc}"
                log.warning("%s: %s (retry in %ss)", self.account.email, exc, backoff)
                await asyncio.to_thread(self.stop_event.wait, backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)

    async def _connected_loop(self):
        acc = self.account
        password = decrypt(acc.encrypted_secret)
        client = await asyncio.to_thread(
            imap.connect, acc.imap_host, acc.imap_port, acc.username, password
        )
        try:
            server_folders = await asyncio.to_thread(imap.list_folders, client)
            inbox = next((name for name, role in server_folders if role == "inbox"), None)
            if inbox is None:
                raise RuntimeError("No INBOX found on server")

            await self._sync(client, server_folders, SYNC_ROLES)
            last_full_sync = time.monotonic()

            while not self.stop_event.is_set():
                self.status = "idle (listening)"
                await asyncio.to_thread(imap.open_folder, client, inbox)
                changed = await asyncio.to_thread(
                    imap.idle_wait, client, self.stop_event, self.wake_event
                )
                if self.stop_event.is_set():
                    break

                woken = self.wake_event.is_set()
                self.wake_event.clear()

                if woken or time.monotonic() - last_full_sync > FULL_SYNC_INTERVAL:
                    await self._sync(client, server_folders, SYNC_ROLES)
                    last_full_sync = time.monotonic()
                elif changed:
                    await self._sync(client, server_folders, {"inbox"})
        finally:
            try:
                await asyncio.to_thread(client.logout)
            except Exception:
                pass  # connection may already be dead, that's fine

    async def _sync(self, client, server_folders, roles):
        self.status = "syncing"
        async with SessionLocal() as session:
            folders = await ensure_folders(session, self.account, server_folders)
            for folder in folders:
                if folder.role in roles:
                    count = await sync_folder(session, self.account, client, folder)
                    if count:
                        log.info("%s / %s: %d new", self.account.email, folder.name, count)
                        bus.publish({
                            "type": "new_mail",
                            "account_id": self.account.id,
                            "folder": folder.role,
                        })
        self.last_sync = datetime.now(timezone.utc)


class SyncManager:
    """Starts, stops, adds, removes and wakes one AccountWorker per account."""

    def __init__(self):
        self.workers: dict[int, AccountWorker] = {}
        self.tasks: dict[int, asyncio.Task] = {}

    async def start(self):
        async with SessionLocal() as session:
            result = await session.scalars(
                select(Account).where(Account.is_active.is_(True), Account.provider == "imap")
            )
            accounts = result.all()
        for account in accounts:
            self.add_account(account)
        log.info("Live sync started for %d account(s)", len(accounts))

    def add_account(self, account: Account):
        if account.id in self.workers:
            return
        worker = AccountWorker(account, threading.Event())
        self.workers[account.id] = worker
        self.tasks[account.id] = asyncio.create_task(worker.run(), name=f"sync:{account.email}")

    async def remove_account(self, account_id: int):
        worker = self.workers.pop(account_id, None)
        task = self.tasks.pop(account_id, None)
        if worker:
            worker.stop_event.set()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    async def restart_account(self, account: Account):
        """Reconnect with fresh settings (e.g. after a password change)."""
        await self.remove_account(account.id)
        self.add_account(account)

    def wake(self, account_id: int):
        """Ask one account's worker to sync all folders now."""
        worker = self.workers.get(account_id)
        if worker:
            worker.wake_event.set()

    async def stop(self):
        log.info("Stopping sync...")
        for worker in self.workers.values():
            worker.stop_event.set()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    def status(self) -> list[dict]:
        return [
            {"account_id": account_id, "email": w.account.email,
             "status": w.status, "last_sync": w.last_sync}
            for account_id, w in self.workers.items()
        ]
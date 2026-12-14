import asyncio
from getpass import getpass

from sqlalchemy import select

from app.crypto import encrypt
from app.db import SessionLocal, engine
from app.mail.imap import connect
from app.models import Account


async def main():
    email_addr = input("Email address: ").strip()
    imap_host = input("IMAP host (e.g. imap.gmail.com): ").strip()
    imap_port = int(input("IMAP port [993]: ").strip() or 993)
    smtp_host = input("SMTP host (e.g. smtp.gmail.com): ").strip()
    smtp_port = int(input("SMTP port [465]: ").strip() or 465)
    username = input(f"Username [{email_addr}]: ").strip() or email_addr
    password = getpass("Password / App Password (hidden): ")

    print("Testing login...")
    client = await asyncio.to_thread(connect, imap_host, imap_port, username, password)
    await asyncio.to_thread(client.logout)
    print("✓ Login works")

    async with SessionLocal() as session:
        exists = await session.scalar(select(Account).where(Account.email == email_addr))
        if exists:
            print("This account already exists.")
            return

        session.add(Account(
            email=email_addr,
            provider="imap",
            imap_host=imap_host,
            imap_port=imap_port,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            username=username,
            encrypted_secret=encrypt(password),
        ))
        await session.commit()
    print("✓ Account saved (password encrypted)")


async def run():
    try:
        await main()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
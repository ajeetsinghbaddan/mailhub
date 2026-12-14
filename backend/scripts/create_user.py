import asyncio
from getpass import getpass

import pyotp
import qrcode
from sqlalchemy import delete, func, select

from app.crypto import encrypt
from app.db import SessionLocal, engine
from app.models import User
from app.security import hash_password, verify_totp


def setup_2fa(username: str) -> str | None:
    """Walk through authenticator setup. Returns the secret, or None if it failed."""
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="MailHub")

    print("\nScan this QR code with Google Authenticator / Microsoft Authenticator / Authy:\n")
    try:
        qr = qrcode.QRCode(border=1)
        qr.add_data(uri)
        qr.print_ascii(invert=True)
    except UnicodeEncodeError:
        print("(Your terminal can't draw the QR code, so use the key below.)")
    print(f"\nOr add it manually with this key: {secret}\n")

    code = input("Enter the 6-digit code shown in your app: ")
    if not verify_totp(secret, code):
        print("Wrong code. Nothing saved, run the script again.")
        return None
    return secret


async def main():
    async with SessionLocal() as session:
        if await session.scalar(select(func.count()).select_from(User)):
            answer = input("A user already exists. Replace it? [y/N]: ").strip().lower()
            if answer != "y":
                return
            await session.execute(delete(User))
            await session.commit()

    username = input("Username: ").strip()
    password = getpass("Password (min 12 characters): ")
    if len(password) < 12:
        print("Too short.")
        return
    if password != getpass("Repeat password: "):
        print("Passwords don't match.")
        return

    secret = None
    if input("Enable authenticator code (2FA)? [y/N]: ").strip().lower() == "y":
        secret = setup_2fa(username)
        if secret is None:
            return

    async with SessionLocal() as session:
        session.add(User(
            username=username,
            password_hash=hash_password(password),
            totp_secret_encrypted=encrypt(secret) if secret else None,
        ))
        await session.commit()

    print(f"✓ User created ({'with' if secret else 'without'} 2FA). You can now log in.")


async def run():
    try:
        await main()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
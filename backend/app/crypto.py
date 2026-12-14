from cryptography.fernet import Fernet

from app.config import settings

_fernet = Fernet(settings.secret_key.encode())


def encrypt(plaintext: str) -> str:
    """Turn a password into unreadable encrypted text for the database."""
    return _fernet.encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    """Turn encrypted text from the database back into the password."""
    return _fernet.decrypt(token.encode()).decode()
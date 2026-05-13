import os

from cryptography.fernet import Fernet


def get_fernet() -> Fernet:
    key = os.environ["APP_FERNET_KEY"].encode()
    return Fernet(key)


def encrypt_token(token: str) -> str:
    return get_fernet().encrypt(token.encode()).decode()


def decrypt_token(encrypted_token: str) -> str:
    return get_fernet().decrypt(encrypted_token.encode()).decode()
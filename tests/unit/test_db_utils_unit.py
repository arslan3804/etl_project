import os

import pytest
from cryptography.fernet import Fernet

from src import db_utils


def test_decrypt_token_roundtrip(monkeypatch):
    key = Fernet.generate_key()
    token = "vk_test_token"
    encrypted = Fernet(key).encrypt(token.encode()).decode()
    monkeypatch.setenv("APP_FERNET_KEY", key.decode())

    assert db_utils.decrypt_token(encrypted) == token


def test_decrypt_token_requires_key(monkeypatch):
    monkeypatch.delenv("APP_FERNET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="APP_FERNET_KEY"):
        db_utils.decrypt_token("encrypted")


def test_get_db_config_reads_environment(monkeypatch):
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("DB_NAME", "vk_warehouse")
    monkeypatch.setenv("DB_USER", "etl")
    monkeypatch.setenv("DB_PASSWORD", "secret")

    config = db_utils.get_db_config()

    assert config == {
        "host": "localhost",
        "port": 5433,
        "dbname": "vk_warehouse",
        "user": "etl",
        "password": "secret",
    }

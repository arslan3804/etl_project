"""
Регрессионный smoke-тест для запущенного backend.
Запускать после docker compose up и migrate:

    python -m pytest tests/regression -q

Тест не запускает ETL и не требует реального VK-токена.
"""

import os
import uuid

import pytest
import requests

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000/api")


pytestmark = pytest.mark.regression


def test_auth_and_basic_validation_flow_on_live_backend():
    username = f"reg_{uuid.uuid4().hex[:10]}"
    password = "password123"

    register = requests.post(
        f"{BASE_URL}/auth/register/",
        json={"username": username, "email": f"{username}@example.com", "password": password},
        timeout=10,
    )
    assert register.status_code == 201, register.text

    token = requests.post(
        f"{BASE_URL}/token/",
        json={"username": username, "password": password},
        timeout=10,
    )
    assert token.status_code == 200, token.text
    access = token.json()["access"]
    headers = {"Authorization": f"Bearer {access}"}

    token_status = requests.get(f"{BASE_URL}/vk/token/", headers=headers, timeout=10)
    assert token_status.status_code == 200
    assert token_status.json()["has_token"] is False

    invalid_community = requests.post(
        f"{BASE_URL}/vk/communities/",
        headers=headers,
        json={"owner_id": 0, "name": "invalid", "is_active": True},
        timeout=10,
    )
    assert invalid_community.status_code == 400

    unauthorized_posts = requests.get(f"{BASE_URL}/posts/", timeout=10)
    assert unauthorized_posts.status_code == 401
